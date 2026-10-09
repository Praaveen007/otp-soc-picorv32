# wave_vault.tcl -- SHA-1/HMAC key vault, one code. Simulation top: tb_wave_vault.
#   source D:/Codex/v3/otp_soc_v4/scripts/vivado_waves/wave_vault.tcl
# then Zoom Fit (about 6.5 us). step: 1 key writes, 2 DERIVE, 3 HMAC, 4 code, 5 wipe.
# dstate: 1 FILL, 2 INIT, 3 START, 4-5 WAIT, 6 SAVE, 7 CLEAR. code ends as 287082.
create_wave_config SHA1_vault
add_wave_divider "test step"
add_wave -radix unsigned /tb_wave_vault/step
add_wave_divider "CPU bus (writes from the testbench)"
add_wave /tb_wave_vault/sel
add_wave -radix hex /tb_wave_vault/addr
add_wave -radix hex /tb_wave_vault/wdata
add_wave_divider "key vault"
add_wave -radix unsigned /tb_wave_vault/dut/dstate
add_wave /tb_wave_vault/dut/msg_we
add_wave /tb_wave_vault/dut/cmd_save_i
add_wave /tb_wave_vault/dut/cmd_save_o
add_wave /tb_wave_vault/dut/key_loaded
add_wave /tb_wave_vault/dut/secret
add_wave_divider "SHA-1 core"
add_wave /tb_wave_vault/dut/cmd_load_i
add_wave /tb_wave_vault/dut/cmd_load_o
add_wave /tb_wave_vault/dut/cmd_start
add_wave /tb_wave_vault/dut/core/busy
add_wave -radix unsigned /tb_wave_vault/dut/core/t
add_wave_divider "result"
add_wave -radix hex /tb_wave_vault/hs
add_wave -radix unsigned /tb_wave_vault/code
add_wave /tb_wave_vault/wipe_in
restart
run all
