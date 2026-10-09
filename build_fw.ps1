# build_fw.ps1 (v4) -- build the app on Windows with the organizers' xPack GCC 15.2.0-1.
# Output: build\otp.bin = the file you send to the board with host\upload.py (or host\otp_console.py).
#
#   powershell -ExecutionPolicy Bypass -File .\build_fw.ps1
#   powershell -ExecutionPolicy Bypass -File .\build_fw.ps1 -XPack "D:\tools\xpack-riscv-none-elf-gcc-15.2.0-1" -TickCycles 100000000
#
# Get the toolchain: github.com/xpack-dev-tools/riscv-none-elf-gcc-xpack/releases  (v15.2.0-1)
#   -> xpack-riscv-none-elf-gcc-15.2.0-1-win32-x64.zip   (the email's linux-x64 file is for Linux)
# Unzip it anywhere and point -XPack at the unzipped folder.
#
# -TickCycles: 100000000 = the real board (RTC re-read once a second at 100 MHz, default);
#              100000 = the fast RTC of the simulation (run_sim.ps1 needs this one).
param(
    [string]$XPack = "C:\digital-design-tools\xpack-riscv-none-elf-gcc-15.2.0-1",
    [long]$TickCycles = 100000000
)
$ErrorActionPreference = "Stop"
$bin = Join-Path $XPack "bin"
if (-not (Test-Path (Join-Path $bin "riscv-none-elf-gcc.exe"))) {
    throw "riscv-none-elf-gcc.exe not found in $bin - unzip the win32-x64 xPack package and pass -XPack <folder>"
}
$env:Path = "$bin;" + $env:Path
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force -Path build | Out-Null

riscv-none-elf-gcc --version | Select-Object -First 1
$flags = @("-march=rv32i_zicsr", "-mabi=ilp32", "-ffreestanding", "-fno-builtin", "-nostdlib",
           "-Wall", "-Wextra", "-DTICK_CYCLES=${TickCycles}u", "-Os", "-T", "fw/link.ld", "-Wl,--gc-sections")
riscv-none-elf-gcc @flags -o build/firmware.elf fw/start.S fw/main.c fw/otp.c fw/drivers.c fw/libgcc_min.c -lgcc
if ($LASTEXITCODE -ne 0) { throw "compile failed" }
riscv-none-elf-size build/firmware.elf
riscv-none-elf-objcopy -O binary build/firmware.elf build/firmware.bin
Copy-Item build\firmware.bin build\otp.bin -Force
Write-Host ("wrote build\otp.bin, " + (Get-Item build\otp.bin).Length + " bytes (app RAM holds 32768)")
Write-Host "board:      py host\otp_console.py COM14 build\otp.bin   (press BTN1 = reset first)"
Write-Host "simulation: build with -TickCycles 100000, then run_sim.ps1"
