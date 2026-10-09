# OTP token SoC v4: the mentor's UART-bootloader flow

v4 = v3 (SHA-1/HMAC accelerator + key vault + PIN + I2C RTC + 7-segment), rebuilt on the
architecture of the mentor's `picorv32_bootloader`:

* only the mentor's bootloader is baked into the bitstream (2 KB boot ROM at 0x0);
* the OTP app is compiled to **`otp.bin`** and sent over USB; no Vivado run for firmware changes;
* the bootloader writes it to the **32 KB app RAM at 0x1000_0000** and jumps there.

`picorv32.v` is still the unmodified YosysHQ file. The bootloader source is the mentor's,
unchanged (our build of it is byte-identical to his `bootloader.hex`).

## Memory map (must match `fw/soc.h`)

| Address | Block | Note |
|---|---|---|
| 0x0000_0000 | boot ROM 2 KB | mentor's bootloader (`bootloader.hex`) |
| 0x1000_0000 | app RAM 32 KB | `otp.bin` goes here (mentor's was 8 KB; our app is 11,188 B) |
| 0x2000_0000 | UART | +0 TX write / RX read, +4 status (bit0 TX busy, bit1 RX valid), +8 RX |
| 0x3000_0000 | GPIO + 7-seg | +0 LEDs (the bootloader's LED patterns land here) |
| 0x4000_0000 | SHA-1/HMAC + key vault | custom block 1 (was 0x3000_0000 in v3) |
| 0x5000_0000 | I2C master (DS3231) | custom block 2 |
| 0x6000_0000 | TRNG (ring oscillators) | custom block 3: +0 CTRL, +4 STATUS, +8 DATA, +0xC ONES, +0x10 ID |
| 0x7000_0000 | simulation "done" | |

## What changed from v3

| File | Change |
|---|---|
| `rtl/otp_soc.v` | boot ROM + app RAM, new decoder; parameters `ROM_WORDS`, `BOOTROM`, `APP_WORDS` replace `MEM_WORDS`, `FIRMWARE` |
| `rtl/uart.v` | RX byte also readable at +0x0 (the bootloader reads it there) |
| `fw/soc.h` | new addresses |
| `fw/link.ld`, `fw/start.S` | app linked at 0x1000_0000, stack at 0x1000_8000 |
| `bootloader/` | the mentor's bootloader, unchanged (Makefile points at the local makehex.py) |
| `host/upload.py` | the mentor's uploader, unchanged |
| `host/otp_console.py` | new: upload + console in one window (type T59, H0 ... after the upload) |
| `tb/tb_otp_soc.v` | uploads `otp.bin` through the bootloader exactly like upload.py, then runs the scripted user |
| `constraints/boolean_otp_v4.xdc` | your XDC; comments updated (reset = BTN1, I2C pins still to verify) |

## Board steps (Windows)

1. **Vivado sources:** `rtl/*.v` + your `otp_soc_board.v` wrapper + `constraints/boolean_otp_v4.xdc`
   + `board_build/bootloader.hex` (add it to the project; `$readmemh("bootloader.hex")`).
   Remove the old `firmware.hex`: it is no longer used.
2. **Edit your wrapper `otp_soc_board.v`:**
   * reset from `btn[1]` instead of `btn[0]` (BTN0 submits the PIN);
   * if it overrides `.MEM_WORDS(...)` or `.FIRMWARE(...)`, delete those lines (the defaults are right).
3. Generate bitstream, check timing (WNS, WHS >= 0) and utilization, program the board.
   LEDs = `0000000000000001`: the bootloader is waiting.
4. Upload the app (needs `py -m pip install pyserial`):
   * `py host\otp_console.py COM14 board_build\otp.bin`  (upload + console), or
   * `py host\upload.py COM14 board_build\otp.bin`, then open PuTTY at 115200.
5. **After every reset or power-up, upload again** (app RAM is volatile, as in the mentor's design).

LEDs during upload: `0x0001` waiting, `0x0003` receiving, `0xFFFF` jumping, then the app's status LEDs.

`board_build/otp.bin` is built with `TICK_CYCLES=100000000` (RTC read once a second).
`build/otp.bin` is the simulation build (`TICK_CYCLES=100000`); do not upload that one.

## Rebuild the firmware

* Windows: `powershell -ExecutionPolicy Bypass -File .\build_fw.ps1 -XPack <xpack folder>` (board build by default)
* Linux/WSL: `make fw TICK_CYCLES=100000000`

## Simulation results (Icarus Verilog, xPack GCC 15.2.0-1)

* Bootloader waits (LEDs 0x0001) -> testbench uploads 11,188 bytes -> `K` -> app starts.
* All self-tests pass; HMAC per code: 2,729 cycles hw vs 43,282 sw-cached (15.9x) and 93,451 sw-naive (34.2x).
* `golden_check.py`: **46/46** (v4.2 with the TRNG; was 33/33) against Python hashlib/hmac (RFC 4226/6238 codes, PIN, vault, wipe, `dEAd`).
* Yosys estimate for the whole SoC: about 3,400 LUTs, 2,900 FFs, 8 RAMB36 + 1 RAMB18 (Vivado gave 2,193 LUTs for v2).

## Open points

* `ENABLE_COUNTERS`: the mentor's `top.v` has it 0; we use 1 because the benchmark uses `rdcycle`.
  It is a parameter, not a change to `picorv32.v`. Ask the mentor if 1 is allowed; if not, the
  benchmark must time itself with the SHA block's CYCLES register instead.
* I2C pins: verified on the board. SCL = Pmod D pin 1 (R4), SDA = Pmod D pin 3 (N5), upper row.

## RTC time

A new DS3231 starts at 2000-01-01. In `otp_console.py` type `sync`: it sends `D<unix>` with the
PC's UTC time and the firmware writes it into the DS3231 (24-hour mode, OSF cleared). The coin
cell keeps it afterwards. `R` dumps the raw RTC registers. The `[RTC]` line shows UTC and IST.


## TRNG: keys generated on-chip (v4.2)

`rtl/trng.v` (custom block 3, 0x6000_0000) is a true random number generator:

* **Source:** 8 ring oscillators (3, 5, ... 17 LUT stages; 80 LUTs), XORed and sampled by the
  100 MHz clock through a 2-flop synchroniser, one raw bit every 16 clocks.
* **Health tests** (after NIST SP 800-90B): repetition count (64 equal bits in a row) and
  adaptive proportion (1s in each 1024 raw bits must be 256..768). Failures are sticky; the
  firmware refuses to make a key while a test has failed.
* **Von Neumann corrector** removes bias; the firmware then conditions 768 random bits with
  SHA-1 into the 160-bit key.
* About 210 LUTs and 160 FFs in total (Yosys estimate).

Firmware commands:

| Command | What it does |
|---|---|
| `G` | new key from the TRNG -> hardware vault; prints it **once** as Base32 and as an `otpauth://` line, then erases every copy. Needs the token unlocked if a key is already loaded. |
| `N` | 4 random words + health (1s per 1024 raw bits, ideal 512) |

`otp_console.py` turns the `otpauth://` line into a QR code window
(`py -m pip install qrcode`). Scan it in Google Authenticator (+ -> Scan a QR code); board and phone
then show the same codes. The QR is never saved to disk. Typing `G` again makes a new key, so
delete the old entry in the app and scan again.

**Vivado:** add `rtl/trng.v` to Design Sources. The XDC sets `ALLOW_COMBINATORIAL_LOOPS` on the ring
nets (otherwise `write_bitstream` stops with DRC LUTLP-1). Warnings about combinational/timing
loops in `trng_u/g_ro*` are expected. The rings are real only in synthesis (`ifdef SYNTHESIS`);
in simulation a stand-in generator is used and the boot line says `source: simulation stand-in`.
On the board it must say `source: 8 ring oscillators`.

Unit test: `tb/tb_trng.v` (ID, words, READY handshake, bias, RAW mode, stuck source caught by
both health tests, CLEAR, EN).

## SHA-1 design-space study (area against speed)

`rtl/study/sha1_core_unrolled.v` is a drop-in copy of the SHA-1 core with `ROUNDS_PER_CLK` = 1, 2 or 4
(rounds chained per clock). The board keeps `sha1_core.v` (1 round per clock).

| Rounds per clock | Core cycles per block | CPU cycles per block | CPU cycles per code | LUTs (Yosys, core) | FFs |
|---|---|---|---|---|---|
| 1 (board) | 82 | 894 | 2,729 | 1,404 | 1,194 |
| 2 | 42 | 858 | 2,657 | 1,751 | 1,194 |
| 4 | 22 | 840 | 2,621 | 2,455 | 1,193 |

Every variant passes the unit test and 46/46 golden checks in full-system simulation
(`sh scripts/sha1_dse.sh`). The core gets 3.7x faster but a code only 4% faster (Amdahl's law:
the core is 164 of 2,729 cycles; the rest is bus traffic), for 75% more LUTs, so 1 round per clock
stays. Real LUTs and maximum clock per variant: `vivado -mode batch -source scripts/sha1_dse_vivado.tcl`
(results in `build/dse_vivado/results.txt`).

## Simulation of the cryptographic path (TRNG + HMAC-SHA-1)

| Testbench | What it shows |
|---|---|
| `tb/tb_sha1_mmio.v` | FIPS 180 SHA-1 vectors, 82 cycles per block, RFC 2202 HMAC, vault isolation, wipe by command and by pin |
| `tb/tb_trng.v` | TRNG words, READY handshake, bias, RAW mode, stuck source caught by both health tests, CLEAR, EN |
| `tb/tb_crypto_path.v` | TRNG -> SHA-1 conditioning of 768 bits -> vault DERIVE -> HMAC-SHA-1 -> HOTP code -> wipe; `scripts/check_crypto_path.py` recomputes the key, HMAC and code with Python |

`make unit` runs all three; `make waves` also draws `docs/figures/sim_*.png/.pdf` (IEEE column width).
All results are collected in `build/simulation_results.txt`.

**In Vivado:** add `rtl/trng.v`, `rtl/sha1_mmio.v`, `rtl/sha1_core.v` and one testbench as simulation
sources, set the testbench as top, Run Behavioral Simulation, then `run all` in the Tcl console. The
testbenches skip the VCD and text files under xsim (`XILINX_SIMULATOR`) and print everything to the console.
