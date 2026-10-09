> **v4: read `README_v4.md` first.** This version uses the mentor's UART bootloader: the app is `otp.bin` uploaded over USB, and the addresses below 0x6000_0000 changed (SHA 0x4000_0000, I2C 0x5000_0000, UART 0x2000_0000, GPIO 0x3000_0000). The rest of this file describes v3 and is kept for the background.

# OTP token SoC — PicoRV32 + SHA-1/HMAC accelerator

Make-a-thon Theme 1 (RISC-V SoC + embedded integration) on the RealDigital Boolean board.
The fixed PicoRV32 runs C firmware; our SHA-1/HMAC core does the hashing; time comes
from a DS3231 over our I2C master; the 6-digit one-time password appears on the
7-segment display and matches a phone authenticator app (RFC 4226 HOTP / RFC 6238 TOTP).

Two security features sit on top:

- **Key vault (hardware).** The key goes into write-only registers inside the SHA block, which
  derives the HMAC midstates itself. The key, the midstates and any key-derived hash state can
  never be read back over the bus, and the firmware erases its own copy. BTN3+BTN2 pressed
  together wipe everything in hardware, even if the firmware is stuck.
- **PIN unlock (firmware).** The token starts locked with the display off. Set the 4-digit PIN on
  SW15..SW0 (one digit per group of 4 switches, default 1234) and press BTN0: the code appears
  for 90 s. Three wrong PINs wipe the key; the display then shows `dEAd`.

## Results of the included simulation run

| What | Result |
| --- | --- |
| Independent checks vs Python `hashlib`/`hmac` | 33 / 33 pass (24 algorithm + 9 PIN/vault) |
| Code refreshes by itself at the 30 s boundary | yes (unlocked at 23:32:00 with 590587, rolled over to 240500 at 23:32:30) |
| PIN and vault scenarios | wrong PIN rejected; code only after the right PIN; wipe button erases the key; 3 wrong PINs erase the key; key never echoed |
| SHA-1 block, core only | 82 cycles (80 rounds + load + add) |
| SHA-1 block, end to end over MMIO | 894 cycles (software: 20,953) |
| One OTP code (HMAC-SHA-1) | hardware 2,729 cycles; software 43,278 (cached key) / 93,455 (textbook) |
| Speedup per code | 15.9x vs cached software, 34.2x vs textbook software (xPack GCC 15.2.0-1) |
| Firmware size | 11,188 bytes (fits the kit's 16 KB RAM) |
| Whole SoC, Yosys estimate | ~3,330 LUTs (10.2%), ~2,800 FFs (4.3%), 4 BRAM36 of the XC7S50 |

Yosys numbers are estimates. Take real utilization and timing (WNS, Fmax) from Vivado.

## Layout

```
rtl/   sha1_core.v      SHA-1 engine, one round per clock, HMAC midstate registers, wipe
       sha1_mmio.v      register wrapper (base 0x3000_0000) + key vault (write-only key, DERIVE)
       i2c_master.v     byte-level I2C master, open drain, clock stretching
       uart.v           UART TX (same layout as the kit's uart_tx) + RX
       gpio7seg.v       LEDs, switches, debounced buttons, 8-digit 7-segment scan
       otp_soc.v        PicoRV32 (fixed config) + 16 KB RAM + address decoder
       picorv32.v       unmodified, from github.com/YosysHQ/picorv32 (ISC licence)
fw/    start.S link.ld  reset entry, stack, .bss clear; memory layout
       soc.h            register map
       drivers.c        UART, 7-segment, I2C/DS3231
       otp.c otp.h      SHA-1 in software and hardware, HMAC with midstates, HOTP truncation
       main.c           self-tests, benchmark, vault, RTC -> TOTP, PIN unlock, UART commands
       libgcc_min.c     the *, /, % helpers RV32I needs (use -lgcc with the GNU toolchain)
tb/    tb_sha1_mmio.v   unit test: FIPS 180 + RFC 2202 vectors
       tb_i2c.v         unit test: I2C master against the DS3231 model
       ds3231_model.v   behavioural DS3231 (time = Unix 1234567890, 25.25 C)
       tb_otp_soc.v     full system: decodes UART TX + 7-segment pins, types commands on RX
scripts/               makehex, golden check, waveform extract, results page
build/firmware.hex     prebuilt firmware, so the simulation runs with only iverilog
```

## Run it

Windows (oss-cad-suite, as in the lecture):

```
powershell -ExecutionPolicy Bypass -File .\run_sim.ps1
```

Linux / macOS / WSL:

```
make unit          # SHA-1 core and I2C unit tests
make sim           # rebuild firmware with xPack GCC 15.2.0-1 (riscv-none-elf-gcc on PATH) and run the full system
make TOOLCHAIN=clang sim   # optional: clang + lld instead
make check         # independent comparison with Python hashlib/hmac
```

Expected end of the full-system run:

```
[PIN] 3 wrong PINs: key wiped from the hardware vault
UART> Q
[DONE] 0 failures, all self-tests passed
```

The testbench plays the person holding the token: a wrong PIN (1111), the right PIN (1234), the
UART commands, the wipe button, a re-provision with `K<hex>`, and three wrong PINs.

UART commands: `T<unix>` (TOTP), `H<n>` (HOTP), `K<hex>` (new key into the vault; allowed when
unlocked or after a wipe), `P<4 digits>` (new PIN, unlocked only), `Q` (end the simulation).
`T`, `H` and `P` are refused while the token is locked.

Simulated time is compressed: UART at 1 Mbaud, fast 7-segment scan, and the RTC
model ticks one second per 1 ms, matching firmware built with `TICK_CYCLES=100000`
(the default here, and the prebuilt `build/firmware.hex`). For the board, rebuild
with `make TICK_CYCLES=100000000 build/firmware.hex` so the RTC is re-read once a second.

## Building the firmware with the xPack GCC toolchain

Tested with xPack `riscv-none-elf-gcc` 14.2.0-2 and 15.2.0-1 (both pass 24/24 checks). Download the
`xpack-riscv-none-elf-gcc-<version>-<os>-x64` archive (`.tar.gz` on Linux, `.zip` on Windows) from
github.com/xpack-dev-tools/riscv-none-elf-gcc-xpack/releases, unpack it, then:

```
export PATH=/path/to/xpack-riscv-none-elf-gcc-15.2.0-1/bin:$PATH
make sim check
```

The architecture flag is `-march=rv32i_zicsr` (GCC 12+ needs `_zicsr` for `rdcycle`). Cycle counts depend a
little on the compiler, so quote the toolchain with the numbers:

| Toolchain | Firmware | Code, HW | vs cached SW | vs textbook SW |
| --- | --- | --- | --- | --- |
| clang + lld (optional) | 10,652 B | 2,364 cycles | 18.4x | 39.7x |
| xPack GCC 14.2.0-2 | 8,801 B | 2,545 cycles | 17.0x | 36.7x |
| xPack GCC 15.2.0-1 (default, organizers' package) | 8,733 B | 2,729 cycles | 15.9x | 34.2x |

### Windows

The email's `linux-x64.gz` package is for Linux. On Windows download
`xpack-riscv-none-elf-gcc-15.2.0-1-win32-x64.zip` from the same release page and unzip it, then:

```
powershell -ExecutionPolicy Bypass -File .\build_fw.ps1 -XPack "C:\path\to\xpack-riscv-none-elf-gcc-15.2.0-1"
powershell -ExecutionPolicy Bypass -File .\run_sim.ps1
```

`build_fw.ps1` needs no `make`. `run_sim.ps1` only needs oss-cad-suite and Python; the prebuilt
`build\firmware.hex` is already the GCC 15.2.0-1 build, so the xPack step is only needed after editing the C code.

## Memory map

| Base | Block | Notes |
| --- | --- | --- |
| 0x0000_0000 | RAM 16 KB | firmware preloaded with `$readmemh`, stack at the top |
| 0x1000_0000 | UART | +0x00 TX data, +0x04 status (bit0 TX busy, bit1 RX valid), +0x08 RX data |
| 0x1000_1000 | GPIO + 7-seg | +0x00 LEDs, +0x04 switches, +0x08 buttons, +0x18 digits, +0x1C blank mask |
| 0x1000_2000 | I2C master | +0x00 prescale, +0x08 TX, +0x0C RX, +0x10 command, +0x14 status |
| 0x2000_0000 | sim done | firmware writes here to end the simulation (as in the kit) |
| 0x3000_0000 | SHA-1/HMAC + key vault | +0x00 CTRL (bit6 DERIVE, bit7 WIPE), +0x04 STATUS (bit2 KEY_LOADED, bit3 SECRET), +0x08 CYCLES, +0x10..0x4C MSG[16], +0x50..0x60 DIGEST[5] (0 while SECRET), +0x80..0xBC KEY[16] write-only |

## Moving to the board

1. Replace the simple decoder in `otp_soc.v` with the organizers' platform (kit `soc_syn.v`,
   or AXI -> AHB -> APB). The peripherals only need a bus wrapper; the firmware stays the same.
2. Set `UART_DIV = 868` (115200 baud), `SCAN_DIV = 100_000`, `DEBOUNCE_DIV = 1_000_000` (the defaults).
3. Write the XDC from the Boolean master file: clock, reset button, UART TX/RX, LEDs, 7-segment
   anodes/segments (check their polarity), and two Pmod pins for SCL/SDA with pull-ups.
4. Wire BTN0 (PIN enter), BTN2 and BTN3 (wipe, pressed together) and the 16 slide switches (PIN).
5. Set the DS3231 to UTC. Load the same key into the phone app as Base32
   (`12345678901234567890` = `GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ`).
