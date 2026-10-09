# wave_i2c.tcl -- I2C master talking to the DS3231 RTC model. Simulation top: tb_i2c.
#   source D:/Codex/v3/otp_soc_v4/scripts/vivado_waves/wave_i2c.tcl
# then Zoom Fit (about 91 us): time read, temperature read, write + read back, NACK test.
# Zoom into any byte to see START, 8 data bits, ACK and STOP on scl/sda.
create_wave_config I2C_RTC
add_wave_divider "I2C wires (open drain, pulled up)"
add_wave /tb_i2c/scl
add_wave /tb_i2c/sda
add_wave_divider "i2c_master"
add_wave -radix unsigned /tb_i2c/dut/state
add_wave -radix unsigned /tb_i2c/dut/bitn
add_wave -radix hex /tb_i2c/dut/shreg
add_wave -radix hex /tb_i2c/dut/rxdata
add_wave /tb_i2c/dut/rx_nack
restart
run all
