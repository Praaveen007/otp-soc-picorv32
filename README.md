# 🔐 RISCV_OTP — FPGA-Based One-Time Password System-on-Chip
### Hardware-Accelerated Authentication on FPGA

<p align="center">
  <strong>Secure. Hardware-Accelerated. RISC-V Powered.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Architecture-RISC--V-blue?style=for-the-badge&logo=riscv" alt="RISC-V">
  <img src="https://img.shields.io/badge/Processor-PicoRV32-purple?style=for-the-badge" alt="PicoRV32">
  <img src="https://img.shields.io/badge/Platform-Spartan--7-orange?style=for-the-badge" alt="Spartan-7">
  <img src="https://img.shields.io/badge/Design-Verilog%20%7C%20Embedded%20C-green?style=for-the-badge" alt="Verilog and Embedded C">
  <img src="https://img.shields.io/badge/Application-OTP%20Authentication-red?style=for-the-badge" alt="OTP Authentication">
  <img src="https://img.shields.io/badge/Make--a--thon-2nd%20Place-silver?style=for-the-badge" alt="Make-a-thon 2nd place">
</p>

<p align="center">
  <em>Make-a-thon · Theme 1 — RISC-V SoC & Embedded Integration</em><br>
  <strong>RealDigital Boolean Board · AMD/Xilinx Spartan-7 XC7S50</strong>
</p>

---

## 🚀 Bringing Hardware Security to RISC-V

What if an FPGA could generate its own cryptographic key, protect it inside hardware, and produce time-based one-time passwords without exposing the secret to firmware?

**RISC-V OTP Security Token** is an FPGA-based authentication system built around an unmodified **PicoRV32 RISC-V processor**, combining custom RTL accelerators, on-chip entropy generation, and hardware-oriented key protection in a compact system-on-chip.

The processor runs embedded C firmware and controls custom hardware peripherals through memory-mapped I/O. A dedicated SHA-1/HMAC accelerator handles cryptographic computation, a ring-oscillator TRNG supplies key-generation entropy, and an I²C-connected DS3231 RTC provides time for six-digit TOTP generation.

Beyond OTP generation, the system introduces a security-alert workflow and a demonstration banking website, connecting the FPGA token to a broader authentication scenario.

### ⚡ What makes it stand out?.

- **Hardware cryptography:** A custom SHA-1/HMAC accelerator with a write-only key interface and internal HMAC midstate derivation.
- **On-chip key generation:** A ring-oscillator TRNG with health tests.
- **Protected key lifecycle:** PIN-based access control, wrong-attempt handling, and a hardware-triggered key-wipe mechanism.
- **Real-time authentication:** Six-digit TOTP using a battery-backed DS3231 RTC.
- **Security awareness:** Failed PIN attempts generate timestamped alerts on an SSD1306 OLED and over UART.
- **End-to-end demonstration:** A demo bank server combines password authentication with the token's OTP and supports owner confirmation after a key wipe.

> **Core idea:** Combine the flexibility of a RISC-V processor with dedicated cryptographic hardware and an observable authentication workflow.

## 🏗️ At a Glance

| Component | Role |
|---|---|
| PicoRV32 | Executes firmware and coordinates the SoC |
| SHA-1/HMAC accelerator | Performs hardware-accelerated cryptographic computation |
| Key vault | Restricts key readback and retains HMAC midstates internally |
| Ring-oscillator TRNG | Supplies entropy for on-chip key generation |
| DS3231 RTC | Provides time for TOTP generation |
| UART | Firmware transfer and serial communication |
| SSD1306 OLED | Displays security alerts |
| Seven-segment display | Presents the six-digit OTP |
| BIT Demo Bank | Demonstrates password-plus-OTP login and post-wipe key enrollment |

## 🔐 From Entropy to Authentication

**Generate → Protect → Compute → Authenticate → Alert**

The design aims to keep key-dependent operations inside dedicated hardware while the RISC-V firmware coordinates OTP generation, user interaction, and communication with the demo bank.
## 🏗️ System Architecture

```text
                   Host PC
             ┌─────────────────┐
             │ Firmware: otp.bin│
             │ UART Console     │
             └────────┬────────┘
                      │ USB / UART
                      ▼
             ┌─────────────────┐
             │ Mentor Bootloader│
             └────────┬────────┘
                      │
                      ▼
┌───────────────────────────────────────────────────┐
│          RealDigital Boolean — Spartan-7           │
│                                                   │
│  ┌─────────────────────────────────────────────┐  │
│  │             PicoRV32 RISC-V CPU             │  │
│  │          Embedded C Application             │  │
│  └──────────────────────┬──────────────────────┘  │
│                         │ Memory-Mapped Bus        │
│        ┌────────────────┼───────────────┐          │
│        ▼                ▼               ▼          │
│  ┌────────────┐  ┌─────────────┐  ┌─────────────┐  │
│  │ SHA-1/HMAC │  │ UART / TRNG │  │ GPIO /      │  │
│  │ Accelerator│  │             │  │ 7-Segment   │  │
│  │ + Key Vault│  └─────────────┘  └─────────────┘  │
│  └────────────┘                                    │
│        │                                           │
│        └──────────┐                                │
│                   ▼                                │
│             ┌────────────┐     ┌───────────────┐   │
│             │ OTP Logic  │◄────│ I²C Master    │   │
│             └────────────┘     └───────┬───────┘   │
│                                        │           │
└────────────────────────────────────────┼───────────┘
                                         ▼
                                  ┌─────────────┐
                                  │ DS3231 RTC  │
                                  └─────────────┘
```

*Conceptual architecture; consult the RTL and the v4 implementation for the exact interconnect and peripheral integration.*
---
**On this page:** [Block diagram](#architecture-block-diagram) · [Hardware photos](#hardware-photos) · [Results](#results-at-a-glance) · [Architecture](#architecture) · [Diagrams](#diagrams) · [Register map](#mmio-register-map) · [Build and run](#build-and-run) · [Bank website](#bank-website) · [Simulation](#simulation-results) · [Vivado screenshots](#vivado-behavioral-simulation-xsim-screenshots) · [FPGA results](#fpga-implementation-results) · [Demo](#demonstration)

## Architecture block diagram

![Architectural block diagram](docs/figures/architecture_block_diagram.png)

Bus-level view (request/response buses, addresses, pins):

![Bus-level architecture](docs/figures/I_architecture.png)

![End to end: token, laptop, bank website](docs/figures/H_system_flow.png)

## Hardware photos

| Boolean board running the token: OLED status and the code on the 7-segment display | DS3231 RTC module (ZS-042) |
|---|---|
| ![Boolean board](docs/photos/board_live.jpg) | ![DS3231](docs/photos/ds3231.jpg) ![DS3231 coin cell](docs/photos/ds3231_cell.jpg) |
| **SSD1306 0.96" OLED (I²C 0x3C)** | **Buttons BTN0 to BTN3** |
| ![OLED](docs/photos/oled.jpg) | ![Buttons](docs/photos/buttons.jpg) |

## Results at a glance

**Resource utilisation** (Vivado 2023.2, XC7S50-1CSGA324C, post-implementation)

| Resource | Used | Available | Utilisation |
|---|---|---|---|
| LUT | 2,888 | 32,600 | 8.86% |
| Flip-flop | 2,963 | 65,200 | 4.54% |
| Block RAM (36 Kb) | 8.5 | 75 | 11.33% |
| LUTRAM | 56 | 9,600 | 0.58% |
| I/O | 65 | 210 | 30.95% |
| DSP | 0 | 120 | 0% |

![Vivado utilisation summary](docs/vivado/utilization_summary.png)

**Timing summary** (100 MHz system clock, 10 ns period)

| Check | Result |
|---|---|
| Worst negative slack (setup, WNS) | **+1.327 ns** |
| Worst hold slack (WHS) | **+0.039 ns** |
| Failing endpoints | 0, all user timing constraints met |
| Estimated Fmax | about 115 MHz (1 / (10 ns − 1.327 ns)) |

**Power** (Vivado Report Power, implemented netlist, vectorless, typical process, 25 °C ambient)

| Component | Power | Share |
|---|---|---|
| **Total on-chip** | **0.092 W** | |
| Device static | 0.072 W | 79% |
| Dynamic | 0.020 W | 21% |
| &nbsp;&nbsp;Clocks | 0.008 W | 40% of dynamic |
| &nbsp;&nbsp;Signals | 0.006 W | 29% of dynamic |
| &nbsp;&nbsp;Logic | 0.006 W | 30% of dynamic |
| &nbsp;&nbsp;BRAM | < 0.001 W | < 1% |
| &nbsp;&nbsp;I/O | < 0.001 W | 0% |
| Junction temperature | 25.5 °C (thermal margin 59.5 °C) | |

Most of the power is the device's static (leakage) power. The design itself adds only 20 mW. Vivado rates this estimate's confidence as low because it uses vectorless switching activity, not simulation activity.

| Power summary | Placed design on the XC7S50 |
|---|---|
| ![Power summary](docs/vivado/power_summary.png) | ![Implemented device view](docs/vivado/implemented_device_view.png) |

**Performance**

| Measurement | Result |
|---|---|
| SHA-1 block | 82 cycles in hardware vs 20,953 in software (**255×**, core only) |
| One 6-digit code | 2,729 CPU cycles vs 43,282 optimised software (**15.9×**) and 93,451 textbook (34.2×) |
| TRNG | 768 random bits in 64,272 cycles (0.64 ms); 440 to 462 ones per 1,024 raw bits; health tests pass |
| Correctness | codes match Google Authenticator and the RFC 6238 / RFC 4226 test vectors |

---

## Contents

| Folder | What is in it |
|---|---|
| `rtl/` | The SoC: `otp_soc.v` (top: CPU, address decoder, ROM/RAM, peripherals), `otp_soc_board.v` (board pin wrapper), `picorv32.v` (unmodified YosysHQ core), `sha1_core.v`, `sha1_mmio.v`, `i2c_master.v`, `trng.v`, `uart.v`, `gpio7seg.v`. `rtl/study/` holds the unrolled SHA-1 core used only for the design-space study. |
| `tb/` | Testbenches: one per custom block, a cryptographic-path testbench, a full-system testbench, short waveform testbenches, and a DS3231 model |
| `fw/` | C firmware for PicoRV32 (`main.c`, `otp.c`, `drivers.c`, `start.S`, `link.ld`, `soc.h`) |
| `bootloader/` | UART bootloader (the mentor's, unchanged), baked into the boot ROM |
| `board_build/` | Ready-to-use `bootloader.hex` and `otp.bin` (board build, 1 s RTC tick) |
| `host/` | `otp_console.py`: uploads `otp.bin`, serial console (clock sync, QR enrollment), forwards the token's alerts to the bank; `upload.py` |
| `website/` | The bank website (`bank_server.py`), one-click start scripts (`start_demo.bat`, `start_bank.bat`) and its own README |
| `constraints/` | `boolean_otp_v4.xdc`: pins, 100 MHz clock, TRNG loop properties |
| `scripts/` | Python checkers, waveform plotting, design-space study, Vivado wave scripts (`scripts/vivado_waves/`) |
| `docs/` | Figures (including OLED wiring), simulation logs and results, build notes |

---

## Architecture

| Address | Block | Pins | Origin |
|---|---|---|---|
| `0x0000_0000` | Boot ROM, 2 KB (bootloader) | – | mentor's bootloader |
| `0x1000_0000` | App RAM, 32 KB (firmware runs here) | – | |
| `0x2000_0000` | UART, 115,200 baud, 64-byte RX FIFO | 2 | ours, mentor's register layout |
| `0x3000_0000` | GPIO: LEDs, switches, buttons, 8-digit 7-segment | 60 | ours |
| `0x4000_0000` | **SHA-1/HMAC accelerator + key vault** | 0 | custom block 1 |
| `0x5000_0000` | **I2C master** (DS3231 RTC) | 2 | custom block 2 |
| `0x6000_0000` | **TRNG** | 0 | custom block 3 |

- **Bus:** PicoRV32's native valid/ready memory interface (single master, 32-bit, one transfer at a time). Every block answers `ready` one clock after it is selected; unmapped addresses read 0, so the CPU never hangs. No AXI.
- **Hardware / software split:** SHA-1 rounds, HMAC key derivation, key storage, wipe, entropy, I2C bit timing, UART shifting and display scanning are in RTL. Control, time conversion, message padding, truncation to 6 digits, PIN logic, the console and TRNG conditioning are in C.
- **Wipe path:** the debounced BTN2 + BTN3 signal goes straight from the GPIO block to the vault, bypassing the CPU.

### Diagrams

**Detailed connections:** every RTL block, its bus signals and the board pins.
![SoC structure, detailed](docs/figures/A2_soc_structure_trng.png)

**How a code is made:** time from the RTC, HMAC-SHA-1 in the accelerator, truncation to 6 digits.
![OTP generation](docs/figures/D_otp_generation.png)

**HMAC-SHA-1 with the key vault and the TRNG:** key derivation, midstates, conditioning of the random bits.
![HMAC-SHA-1 and TRNG](docs/figures/F_hmac_sha1_trng.png)

**Inside PicoRV32 and its datapath to the SoC:**
![PicoRV32 inside](docs/figures/B_picorv32_inside.png)
![PicoRV32 datapath in the SoC](docs/figures/E_picorv32_datapath_soc.png)

**One bus cycle, from a C pointer write to the pins:**
![Bus cycle to pins](docs/figures/C_bus_cycle_to_pins.png)

More figures: `docs/figures/B_picorv32_inside.png` (PicoRV32 internals), `C_bus_cycle_to_pins.png` (bus cycles), `F_hmac_sha1_trng.png` (TRNG → key → HMAC → code).

---

## MMIO register map

### SHA-1/HMAC accelerator and key vault (`0x4000_0000`)

| Offset | Name | Access | Description |
|---|---|---|---|
| `0x00` | CTRL | W | bit0 START, bit1 INIT, bit2 SAVE_I, bit3 SAVE_O, bit4 LOAD_I, bit5 LOAD_O, bit6 DERIVE, bit7 WIPE |
| `0x04` | STATUS | R | bit0 BUSY, bit1 DONE, bit2 KEY_LOADED, bit3 SECRET |
| `0x08` | CYCLES | R | cycles taken by the last block (82) |
| `0x10–0x4C` | MSG[0..15] | W | 16 message words |
| `0x50–0x60` | DIGEST[0..4] | R | H0..H4; reads 0 while SECRET is set |
| `0x80–0xBC` | KEY[0..15] | **W only** | key words; always read 0 |

`DERIVE` hashes key ⊕ 0x36 and key ⊕ 0x5C inside the block, saves the two midstates, then clears the key words. Each code then needs two blocks: `LOAD_I` + inner block, `LOAD_O` + outer block.

### TRNG (`0x6000_0000`)

| Offset | Name | Access | Description |
|---|---|---|---|
| `0x00` | CTRL | RW | bit0 EN (rings run), bit1 RAW (bypass von Neumann), write bit2 = CLEAR |
| `0x04` | STATUS | R | bit0 READY, bit1 RCT_FAIL, bit2 APT_FAIL, bit3 EN, bit4 WIN_VALID, bit5 RINGS (1 = real ring oscillators) |
| `0x08` | DATA | R | 32 random bits; reading clears READY |
| `0x0C` | ONES | R | number of 1s in the last 1,024 raw bits (ideal 512) |
| `0x10` | ID | R | `0x54524E47` ("TRNG") |

8 ring oscillators (3 to 17 stages) are sampled every 16 clocks through a 2-flip-flop synchroniser. Health tests after NIST SP 800-90B: repetition count (fail at 64 equal bits) and adaptive proportion (1s per 1,024 raw bits must be 256–768). A von Neumann corrector removes bias; the firmware conditions 768 bits with SHA-1 into a 160-bit key.

### I2C master (`0x5000_0000`)

| Offset | Name | Access | Description |
|---|---|---|---|
| `0x00` | PRESCALE | RW | SCL = 100 MHz / (4 × (PRESCALE + 1)); 61 gives about 400 kHz |
| `0x08` | TXDATA | W | byte to send |
| `0x0C` | RXDATA | R | last byte received |
| `0x10` | CMD | W | bit0 START, bit1 STOP, bit2 WRITE, bit3 READ, bit4 NACK |
| `0x14` | STATUS | R | bit0 BUSY, bit2 RX_NACK |

### UART (`0x2000_0000`) and GPIO (`0x3000_0000`)

| Block | Offset | Description |
|---|---|---|
| UART | `0x00` | write: transmit byte · read: received byte |
| UART | `0x04` | bit0 TX_BUSY, bit1 RX_VALID, bit2 RX_OVERRUN |
| UART | `0x08` | received byte (pops the FIFO) |
| GPIO | `0x00` | LEDs [15:0] |
| GPIO | `0x04` | switches [15:0] |
| GPIO | `0x08` | buttons [3:0], debounced |
| GPIO | `0x18` | 8 display digits, 4 bits each |
| GPIO | `0x1C` | blank mask, 1 = digit off |

---

## Build and run

### Hardware (Vivado 2023.2)
1. Add `rtl/*.v` (not `rtl/study/`) as design sources, `constraints/boolean_otp_v4.xdc` as constraints, and `board_build/bootloader.hex`.
2. In `rtl/otp_soc_board.v`, set `BOOTROM` to the full path of `bootloader.hex` on your machine (Vivado synthesis does not search the project for `$readmemh` files).
3. Top: `otp_soc_board`. Run synthesis, implementation and bitstream (`-jobs 1` if Windows reports "Spawn failed"), then program the board over JTAG.

### Firmware
- Ready to use: `board_build/otp.bin`.
- Rebuild (xPack RISC-V GCC 15.2.0-1): `make fw TICK_CYCLES=100000000` on Linux, or `build_fw.ps1` on Windows.

### Upload and use
```
py -m pip install pyserial qrcode
py host/otp_console.py COM<n> board_build/otp.bin
```
Press BTN1 (reset) first. After the self-tests, type `sync` to set the RTC to UTC. Set the PIN (1234: SW12, SW9, SW5, SW4, SW2 up) and press BTN0.

| Command | Action |
|---|---|
| `T<unix>` / `H<n>` | TOTP for a Unix time / HOTP for a counter |
| `K<hex>` | load a key into the vault |
| `G` | new key from the TRNG, shown once (QR code window on the PC) |
| `N` | TRNG random words and health count |
| `Z` | after a wipe: the owner enters the PIN, then a new TRNG key is made (the wiped key never comes back) |
| `L` | lock now |
| `sync`, `D<unix>` | set the RTC to UTC |
| `R` | RTC registers |

### PIN and alerts
- **Entered only on the switches.** The PIN is never typed on the PC and never printed. It is fixed in the firmware, so nobody can change it at the token, and only `SHA-1(salt‖PIN)` is kept (salt from the TRNG).
- **Each wrong PIN costs a wait:** the try counts before the check, then there is a 5 s wait, then 10 s, and the third wrong PIN wipes the key.
- **Every wrong PIN raises an alert** on the OLED and the UART, with the time in IST.
- **After a wipe, `Z` needs the owner's PIN** before it makes a new key. Three more wrong PINs block the token until it is re-flashed.

### OLED (optional)
An SSD1306 0.96" I2C OLED shares SCL/SDA, 3V3 and GND with the DS3231; no RTL or XDC change is needed. Without it the alerts go to the UART only.

| Through the DS3231's 4-pin end | On a breadboard |
|---|---|
| ![OLED wiring via the RTC](docs/figures/G_oled_wiring.png) | ![OLED wiring on a breadboard](docs/figures/G2_oled_breadboard.png) |

What the OLED shows (drawn with the firmware's own 5×7 font): a wrong PIN, the owner's next unlock, a wipe.
![OLED alert screens](docs/figures/oled_alerts_preview.png)

### Bank website
```
py website/bank_server.py --reset   # http://localhost:8000   login: demo / Demo@2026
# or, on Windows, one click:  website\start_demo.bat COM24
py host/otp_console.py COM<n> board_build/otp.bin
```
- **Login:** username, password (stored as PBKDF2-SHA256) and the 6-digit code. The server recomputes HOTP(key, ⌊unix/30⌋) with a ±1 step window.
- **One-time codes:** each code works once (replay protection), and 5 failed logins lock the account for 5 minutes.
- **Alerts:** the console forwards the token's alerts (wrong PIN, key wiped, new key) to the account page.
- **New key after a wipe:** it is accepted only after the owner confirms it with the password and a code from the new key.
- **Server view:** `/monitor` shows the server time, the step T and every login attempt. The expected code itself is never shown.

| Log in: password + the code on the token | Account page with the token's alerts |
|---|---|
| ![Login](docs/figures/bank_login.png) | ![Account](docs/figures/bank_account.png) |
| **After a wipe: the token's codes are refused** | **Owner activates the new key** |
| ![Wiped](docs/figures/bank_wiped.png) | ![Activate](docs/figures/bank_activate.png) |

Bank server view:
![Server view](docs/figures/bank_monitor.png)

---

## Simulation results

Run with Icarus Verilog (`make unit`, `make sim`, `make check`) or in Vivado (see below). Logs are in `docs/results/`.

| Testbench | Covers | Result |
|---|---|---|
| `tb_sha1_mmio` | FIPS 180 SHA-1, 82 cycles/block, RFC 2202 HMAC, vault isolation, wipe | 13/13 PASS |
| `tb_trng` | words, READY, bias, RAW mode, stuck source caught by both health tests | 12/12 PASS |
| `tb_i2c` + `ds3231_model` | time read, temperature read, write and read back, NACK | 4/4 PASS |
| `tb_crypto_path` | TRNG → SHA-1 conditioning → vault DERIVE → HMAC → HOTP → wipe | 6/6 PASS; key, HMAC and code match Python |
| `tb_otp_soc` | whole SoC: PicoRV32 running the real firmware, bootloader upload, RTC, PIN, wipe, TRNG enrollment | 46/46 checks match Python `hashlib`/`hmac` |
| `tb_wave_vault` | one code from the RFC test key at time 59 s | code **287082** (RFC 6238 test vector) |

The crypto-path testbench gives bit-identical results in Icarus Verilog and Vivado xsim.

**In Vivado:** add a testbench as a simulation source, set it as top, Run Behavioral Simulation, then `source scripts/vivado_waves/wave_<name>.tcl` (`wave_vault`, `wave_trng`, `wave_health`, `wave_i2c`) and click Zoom Fit.

Waveforms (generated by `scripts/plot_waves.py`):

**(a, b) TRNG:** raw samples every 16 clocks, von Neumann pairs, 32 corrected bits per word, READY until the CPU reads DATA.
![TRNG waveforms](docs/figures/sim_trng_word.png)

**(c) Key vault DERIVE:** key ⊕ ipad and key ⊕ opad hashed inside the vault, both midstates saved, key words cleared.
![DERIVE waveform](docs/figures/sim_vault_derive.png)

**(d) One code:** the inner block starts from mid_i and the outer block from mid_o, 82 core cycles each.
![HMAC waveform](docs/figures/sim_hmac_code.png)

**(e) Fault injection:** the noise source is forced to 0; the repetition-count test and the adaptive-proportion test both raise a failure.
![TRNG health tests](docs/figures/sim_trng_health.png)

In simulation the TRNG's ring oscillators are replaced by a stand-in generator, because a zero-delay ring cannot be simulated; everything else in the TRNG is the real RTL. Entropy figures below come from the board.

### Vivado behavioral simulation (xsim) screenshots

Red traces are `X` (unknown). Testbench variables and registers show red until their first assignment or until reset is applied. Once the testbench drives them, they turn green.

**I2C master + DS3231 model (`tb_i2c`)**

| Whole run (about 90 µs) | Same run with the register constants |
|---|---|
| ![I2C full run](docs/vivado/i2c_full_run.jpg) | ![I2C registers](docs/vivado/i2c_full_run_registers.jpg) |

- **Time read** (0 to 40 µs): the bytes received in `rx` are `30 31 23 06 13 02 09`. These are the DS3231 time registers, read as 2009-02-13 23:31:30, a Friday.
- **Temperature read:** next come `19 40`, which is 25.25 °C. After that the testbench writes a register and reads it back. `nack` stays 0 and `errors` stays 0.

| Time read, zoomed: START, address, SCL/SDA bits | Temperature read, zoomed |
|---|---|
| ![I2C time read](docs/vivado/i2c_time_read_zoom.jpg) | ![I2C temperature read](docs/vivado/i2c_temperature_read_zoom.jpg) |

**SHA-1/HMAC accelerator and key vault (`tb_sha1_mmio`)**

![SHA-1 console: all tests passed](docs/vivado/sha1_mmio_console_pass.jpg)

| Whole run (about 25 µs) | HMAC and wipe, zoomed |
|---|---|
| ![SHA-1 full run](docs/vivado/sha1_mmio_full_run.jpg) | ![HMAC and wipe](docs/vivado/sha1_mmio_hmac_wipe.jpg) |

- **SHA-1:** `h` steps through `a9993e36…` (SHA-1 of "abc") and `84983e44…` (the 448-bit message).
- **HMAC:** next comes `b6173186…`, the RFC 2202 HMAC, computed first in software and then from the vault.
- **Cycle count:** `cyc` = `0x52` = **82 cycles per block**.
- **Wipe:** after the `wipe_in` pulse, the same request gives `e5173a07…`. The wiped key no longer produces the HMAC.

![HMAC and wipe with register constants](docs/vivado/sha1_mmio_hmac_wipe_registers.jpg)

**TRNG (`tb_trng`)**

![TRNG console: unit test passed](docs/vivado/trng_console_pass.jpg)

| Whole run (about 250 µs) | End of the run, zoomed |
|---|---|
| ![TRNG full run](docs/vivado/trng_full_run.jpg) | ![TRNG end zoom](docs/vivado/trng_end_zoom.jpg) |

- **Eight words:** `w[0:7]` fills one word at a time (`aab47e07`, `ba16fc40`, …). `ones` counts up to `0x85` = 133 ones in 256 corrected bits (ideal 128). `dup` = 0, so no two words are equal.
- **ID register:** `v` = `54524e47` is the ID register ("TRNG" in ASCII).
- **Health tests:** a stuck source is then forced, and both health tests (RCT and APT) flag it.

**DS3231 RTC model, bit-level I2C read**

| Console | Waveform |
|---|---|
| ![RTC test passed](docs/vivado/rtc_model_console_pass.jpg) | ![RTC I2C waveform](docs/vivado/rtc_model_i2c_wave.jpg) |

The open-drain lines (`scl_drive_low`, `sda_drive_low`) read the seconds register (`0x30`, that is 30 s) and the temperature registers (`0x19`, `0x40`). `errors` stays 0.

---

## FPGA implementation results

Vivado 2023.2, XC7S50-1CSGA324C, with the TRNG:

| Resource | Used | Available | Utilisation |
|---|---|---|---|
| LUT | 2,888 | 32,600 | 8.86% |
| Flip-flop | 2,963 | 65,200 | 4.54% |
| Block RAM | 8.5 | 75 | 11.33% |
| LUTRAM | 56 | 9,600 | 0.58% |
| I/O | 65 | 210 | 30.95% |
| DSP | 0 | 120 | 0% |

Timing at 100 MHz: **WNS +1.327 ns**, **WHS +0.039 ns** (all constraints met).
<img width="496" height="360" alt="image" src="https://github.com/user-attachments/assets/d310321a-6865-47ff-a195-e5ca93ea2684" />

### Measured on the board

| Measurement | Result |
|---|---|
| One SHA-1 block | 82 core cycles (20,953 in software: 255× core only) |
| One OTP code | 2,729 CPU cycles (43,282 optimised software: **15.9×**; 93,451 textbook: 34.2×) |
| Codes | match Google Authenticator; RFC 6238 time 59 s gives 287082 |
| TRNG | source: 8 ring oscillators; 440–462 ones per 1,024 raw bits; health OK; 768 bits in 0.64 ms |
| Firmware size | 20,500 bytes (app RAM 32 KB) |

### Design-space study

`rtl/study/sha1_core_unrolled.v` runs 1, 2 or 4 SHA-1 rounds per clock. All variants pass the full-system simulation.

| Rounds per clock | Core cycles per block | CPU cycles per code | LUTs (Yosys estimate, core) |
|---|---|---|---|
| 1 (on the board) | 82 | 2,729 | 1,404 |
| 2 | 42 | 2,657 | 1,751 |
| 4 | 22 | 2,621 | 2,455 |

The core gets 3.7× faster but a whole code only 4% faster, for 75% more LUTs, because the core is 164 of the 2,729 cycles per code (Amdahl's law). One round per clock stays.

---

## Demonstration

1. Program the bitstream, upload `otp.bin`: every self-test prints PASS.
2. `sync`: the RTC takes UTC from the PC.
3. PIN + BTN0: the code appears and matches Google Authenticator.
4. `G`: the TRNG makes a new key; the phone scans the QR code; the codes match.
5. Bank website: log in with the password and the code on the display; the same code is refused a second time.
6. A wrong PIN: the OLED and the account page both show the alert with the time.
7. Three wrong PINs: the vault is wiped and the display shows `dEAd`; the bank refuses the token's codes. BTN2 + BTN3 wipes instantly.
8. `Z` + owner PIN: a new key and QR code; the bank accepts it only after the owner activates it with the password.

## Credits

- PicoRV32 by YosysHQ (Claire Xenia Wolf), ISC license, used unmodified.
- UART bootloader and reference flow provided by the Make-a-thon mentor.
- Team: [Praaveen Hari G S](https://github.com/Praaveen007) · [Indra Priyadharshani M G](https://github.com/INDRA2006MG) · Jessica, Bannari Amman Institute of Technology.
