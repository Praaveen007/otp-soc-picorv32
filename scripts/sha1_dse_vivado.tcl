# sha1_dse_vivado.tcl -- real Vivado numbers for the SHA-1 design-space study.
#
# Synthesises and fully places + routes the SHA-1 core alone (out of context) for
# 1, 2 and 4 rounds per clock, on our part, and writes LUT, FF, CARRY4, logic levels,
# worst slack and the maximum clock frequency for each to build/dse_vivado/results.txt.
#
# Run it in batch mode from the project folder (about 3-6 minutes in total):
#   Windows: open "Vivado 20xx Tcl Shell" from the Start menu, then
#            cd D:/Codex/v3/otp_soc_v4
#            vivado -mode batch -source scripts/sha1_dse_vivado.tcl
# (Do not source it inside the open GUI project: it builds its own in-memory designs.)

set root [file normalize [file join [file dirname [info script]] ..]]
set part xc7s50csga324-1
set target_ns 5.000                     ;# ask for 200 MHz so the real limit shows up
set out [file join $root build dse_vivado]
file mkdir $out

read_verilog [file join $root rtl study sha1_core_unrolled.v]

set fh [open [file join $out results.txt] w]
puts $fh [format "%-3s %6s %6s %7s %7s %10s %9s" R LUT FF CARRY4 levels WNS_ns Fmax_MHz]

foreach R {1 2 4} {
    synth_design -top sha1_core_unrolled -part $part -mode out_of_context \
                 -generic ROUNDS_PER_CLK=$R -flatten_hierarchy rebuilt
    create_clock -period $target_ns -name clk [get_ports clk]
    opt_design
    place_design
    route_design

    set path   [lindex [get_timing_paths -setup -max_paths 1 -nworst 1] 0]
    set wns    [get_property SLACK $path]
    set levels [get_property LOGIC_LEVELS $path]
    set fmax   [expr {1000.0 / ($target_ns - $wns)}]
    set luts   [llength [get_cells -hierarchical -filter {PRIMITIVE_GROUP == LUT}]]
    set ffs    [llength [get_cells -hierarchical -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]
    set carry  [llength [get_cells -hierarchical -filter {REF_NAME == CARRY4}]]

    puts $fh [format "%-3d %6d %6d %7d %7d %10.3f %9.1f" $R $luts $ffs $carry $levels $wns $fmax]
    flush $fh
    report_utilization    -file [file join $out util_r$R.txt]
    report_timing_summary -file [file join $out timing_r$R.txt]
    close_design
}
close $fh
puts "Results written to [file join $out results.txt]"
