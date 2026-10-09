# wave_health.tcl -- TRNG health tests catching a stuck source. Simulation top: tb_wave_health.
#   source D:/Codex/v3/otp_soc_v4/scripts/vivado_waves/wave_health.tcl
# then Zoom Fit (about 166 us). stuck=1 at 4 us; RCT_FAIL at 14.3 us; APT_FAIL at 163.9 us.
create_wave_config TRNG_health
add_wave_divider "fault injected"
add_wave /tb_wave_health/stuck
add_wave /tb_wave_health/dut/raw_valid
add_wave /tb_wave_health/dut/raw_bit
add_wave_divider "repetition-count test (64 equal bits)"
add_wave -radix unsigned /tb_wave_health/dut/rct_cnt
add_wave /tb_wave_health/dut/rct_fail
add_wave_divider "adaptive-proportion test (1,024-bit window)"
add_wave -radix unsigned /tb_wave_health/dut/apt_n
add_wave -radix unsigned /tb_wave_health/dut/apt_ones
add_wave /tb_wave_health/dut/apt_fail
restart
run all
