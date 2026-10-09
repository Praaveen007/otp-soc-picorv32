# wave_trng.tcl -- TRNG bit generation. Simulation top: tb_wave_trng.
# In Vivado: Run Behavioral Simulation, then in the Tcl Console:
#   source D:/Codex/v3/otp_soc_v4/scripts/vivado_waves/wave_trng.tcl
# then click Zoom Fit. The whole run (about 17 us) is the picture.
create_wave_config TRNG_bits
add_wave_divider "TRNG: raw sampling and von Neumann corrector"
add_wave /tb_wave_trng/dut/en
add_wave /tb_wave_trng/dut/raw_valid
add_wave /tb_wave_trng/dut/raw_bit
add_wave /tb_wave_trng/dut/out_valid
add_wave /tb_wave_trng/dut/out_bit
add_wave -radix unsigned /tb_wave_trng/dut/nbits
add_wave_divider "word handed to the CPU"
add_wave /tb_wave_trng/dut/rdy
add_wave -radix hex /tb_wave_trng/dut/data_out
add_wave /tb_wave_trng/sel
add_wave -radix hex /tb_wave_trng/addr
restart
run all
