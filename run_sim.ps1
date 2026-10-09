# run_sim.ps1 -- run the OTP token SoC simulation on Windows with oss-cad-suite.
# Uses the prebuilt build\otp.bin (simulation build, TICK_CYCLES=100000) and build\bootloader.hex,
# so only Icarus Verilog and Python are needed. The testbench uploads otp.bin through the bootloader.
#
#   powershell -ExecutionPolicy Bypass -File .\run_sim.ps1
#
# Adjust $OssCad if oss-cad-suite lives somewhere else.

$OssCad = "C:\digital-design-tools\oss-cad-suite"
$env:Path = "$OssCad\bin;$OssCad\lib;" + $env:Path
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force -Path build | Out-Null

Write-Host "== unit test: SHA-1 core"
iverilog -g2012 -o build\tb_sha1_mmio.vvp tb\tb_sha1_mmio.v rtl\sha1_mmio.v rtl\sha1_core.v
vvp -N build\tb_sha1_mmio.vvp

Write-Host "== unit test: I2C master + DS3231 model"
iverilog -g2012 -o build\tb_i2c.vvp tb\tb_i2c.v tb\ds3231_model.v rtl\i2c_master.v
vvp -N build\tb_i2c.vvp

Write-Host "== full system: bootloader + upload + app (about 10-15 minutes)"
iverilog -g2012 -o build\tb_otp_soc.vvp tb\tb_otp_soc.v tb\ds3231_model.v `
    rtl\otp_soc.v rtl\picorv32.v rtl\sha1_core.v rtl\sha1_mmio.v rtl\uart.v rtl\gpio7seg.v rtl\i2c_master.v
vvp -N build\tb_otp_soc.vvp | Tee-Object -FilePath build\sim_stdout.txt

Write-Host "== independent check against Python hashlib/hmac"
python scripts\golden_check.py build
