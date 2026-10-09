#!/usr/bin/env python3
"""make_architecture.py -- main architectural block diagram of the OTP token SoC."""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/figures")
OUT.mkdir(parents=True, exist_ok=True)
NAVY, REQ, RSP, PIN, WIPE = "#16324f", "#2b6cb0", "#2c9c8f", "#e07b10", "#c0392b"
C_CPU, C_MEM, C_STD, C_SHA, C_I2C, C_TRNG, C_EXT = "#e3edf8", "#e9f5ea", "#ffffff", "#fff1df", "#e6f4f1", "#f1e9f8", "#f4f6f8"

fig, ax = plt.subplots(figsize=(18, 11), dpi=170)
W, H = 18, 11
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
ax.text(0.3, H - 0.35, "OTP token SoC: architecture", fontsize=19, fontweight="bold", color=NAVY, va="center")
ax.text(0.3, H - 0.8, "PicoRV32 (RV32I, unmodified) on one valid/ready memory bus; three custom accelerators/peripherals "
        "(orange, teal, purple); Spartan-7 XC7S50 at 100 MHz", fontsize=11, color="#4a5a63", va="center")


def box(x, y, w, h, title, sub, fc, ec=NAVY, lw=2, tsize=12):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec=ec, lw=lw, zorder=3))
    ax.text(x + w / 2, y + h - 0.32, title, ha="center", va="center", fontsize=tsize, fontweight="bold", color=NAVY, zorder=4)
    ax.text(x + w / 2, y + h - 0.62, sub, ha="center", va="top", fontsize=9.2, color="#28363d", zorder=4, linespacing=1.4)


def line(pts, color, lw=2.2, z=2):
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, lw=lw, zorder=z, solid_capstyle="round")


def arrow(p, q, color, both=False, lw=2.2):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="<|-|>" if both else "-|>", mutation_scale=15,
                                 color=color, lw=lw, zorder=2))


# FPGA boundary
ax.add_patch(FancyBboxPatch((2.9, 1.05), 11.6, 8.55, boxstyle="round,pad=0.02,rounding_size=0.2",
                            fc="#f7f9fb", ec=NAVY, lw=2, ls="--", zorder=0))
ax.text(8.7, 9.35, "Spartan-7 XC7S50 FPGA  (otp_soc_board.v > otp_soc.v)", ha="center", fontsize=12, fontweight="bold", color=NAVY)

# CPU and decoder
box(6.2, 7.35, 5.0, 1.65, "PicoRV32  (RV32I)", "unmodified YosysHQ core, C firmware\nrdcycle counters, no IRQ, no MUL/DIV", C_CPU)
box(3.2, 7.6, 2.4, 1.15, "Clock / reset", "100 MHz (F14)\nBTN1 = reset", C_STD, tsize=11)
arrow((5.6, 8.17), (6.2, 8.17), "#7a8a93")
box(11.8, 7.6, 2.45, 1.15, "Address decoder", "addr[31:28] -> one sel\nunmapped -> 0", C_STD, tsize=11)
arrow((11.2, 8.17), (11.8, 8.17), REQ)

# buses
ybus_req, ybus_rsp = 6.75, 6.4
line([(3.4, ybus_req), (14.1, ybus_req)], REQ, lw=3.2)
line([(3.4, ybus_rsp), (14.1, ybus_rsp)], RSP, lw=3.2)
line([(8.0, 7.35), (8.0, ybus_req)], REQ, lw=3.2)
line([(9.4, ybus_rsp), (9.4, 7.35)], RSP, lw=3.2)
ax.text(3.45, ybus_req + 0.2, "request: valid, addr[31:0], wdata[31:0], wstrb[3:0]", fontsize=9.5, color=REQ, fontweight="bold",
        zorder=5, bbox=dict(fc="#f7f9fb", ec="none", pad=1))
ax.text(14.05, ybus_rsp - 0.22, "response: ready (OR of all blocks), rdata (mux)", fontsize=9.5, color=RSP, fontweight="bold",
        ha="right", va="center", zorder=5, bbox=dict(fc="#f7f9fb", ec="none", pad=1))

# slaves
slaves = [
    ("Boot ROM", "0x0000_0000\n2 KB BRAM\nUART bootloader", C_MEM, NAVY),
    ("App RAM", "0x1000_0000\n32 KB BRAM\notp.bin runs here", C_MEM, NAVY),
    ("UART", "0x2000_0000\n115200 8N1\n64-byte RX FIFO", C_STD, NAVY),
    ("GPIO / 7-seg", "0x3000_0000\nSW, BTN, LED\n8-digit scan", C_STD, NAVY),
    ("SHA-1/HMAC\n+ key vault", "0x4000_0000\n82 cycles/block\nwrite-only KEY", C_SHA, "#d9822b"),
    ("I2C master", "0x5000_0000\nSTART RD WR STOP\nopen-drain 400 kHz", C_I2C, "#2c9c8f"),
    ("TRNG", "0x6000_0000\n8 ring oscillators\nRCT + APT health", C_TRNG, "#8e5bb5"),
]
x0, w, gap, ys, hs = 3.25, 1.45, 0.105, 3.6, 2.15
centers = []
for i, (t, s, fc, ec) in enumerate(slaves):
    x = x0 + i * (w + gap)
    ax.add_patch(FancyBboxPatch((x, ys), w, hs, boxstyle="round,pad=0.02,rounding_size=0.1",
                                fc=fc, ec=ec, lw=2.3, zorder=3))
    ax.text(x + w / 2, ys + hs - 0.42, t, ha="center", va="center", fontsize=10.5, fontweight="bold", color=NAVY, zorder=4, linespacing=1.15)
    ax.text(x + w / 2, ys + 0.85, s, ha="center", va="center", fontsize=8.6, color="#28363d", zorder=4, linespacing=1.45)
    cx = x + w / 2
    centers.append(cx)
    line([(cx - 0.18, ybus_req), (cx - 0.18, ys + hs)], REQ)
    line([(cx + 0.18, ybus_rsp), (cx + 0.18, ys + hs)], RSP)

# SHA core under the SHA block, wipe path
sx = centers[4]
box(sx - 0.95, 1.95, 1.9, 1.15, "sha1_core", "1 round / clock\nmidstates in vault", C_SHA, ec="#d9822b", tsize=10.5)
arrow((sx, 3.1), (sx, 3.6), "#d9822b", both=True)
gx = centers[3]
line([(gx, ys), (gx, 1.55), (sx - 0.95 - 0.05, 1.55)], WIPE, lw=2.4)
arrow((sx - 0.6, 1.55), (sx - 0.6, 1.95), WIPE)
ax.text(gx + 0.12, 1.32, "wipe_in = BTN3 & BTN2 (hardware, bypasses the CPU)", fontsize=9, color=WIPE, fontweight="bold")

# external: left side
box(0.25, 6.9, 2.35, 1.6, "PC (laptop)", "otp_console.py\nbank_server.py\n(browser login)", C_EXT, tsize=11)
box(0.25, 4.55, 2.35, 1.55, "USB-UART", "FT2232 on the board\nU11 TX / V12 RX", C_EXT, tsize=11)
arrow((1.42, 6.9), (1.42, 6.1), "#7a4fb0", both=True)
ux = centers[2]
line([(ux, ys), (ux, 2.75), (2.75, 2.75), (2.75, 5.3)], PIN, lw=2.4)
arrow((2.75, 5.3), (2.6, 5.3), PIN)
ax.text(2.95, 2.95, "uart_tx / uart_rx", fontsize=9, color=PIN, fontweight="bold")
box(0.25, 1.6, 2.35, 2.25, "Board I/O", "16 switches: PIN\nBTN0 submit\n16 LEDs: status, 30 s bar\n8-digit 7-segment:\nthe 6-digit code", C_EXT, tsize=11)
line([(gx - 0.35, ys), (gx - 0.35, 2.2), (2.6, 2.2)], PIN, lw=2.4)
ax.text(2.95, 2.0, "60 pins", fontsize=9, color=PIN, fontweight="bold")

# external: right side, I2C bus devices
box(15.0, 6.45, 2.75, 1.8, "DS3231 RTC", "I2C 0x68, coin cell\nUTC time + temperature\nZS-042 module", C_EXT, tsize=11)
box(15.0, 3.9, 2.75, 1.8, "SSD1306 OLED", "I2C 0x3C, 128x64\nwrong-PIN alerts\nwith IST time", C_EXT, tsize=11)
ix = centers[5]
line([(ix, ys), (ix, 3.25), (14.6, 3.25), (14.6, 7.35)], PIN, lw=2.4)
arrow((14.6, 7.35), (15.0, 7.35), PIN, both=True)
arrow((14.6, 4.8), (15.0, 4.8), PIN, both=True)
ax.text(ix - 0.3, 3.0, "I2C bus: SCL R4, SDA N5 (Pmod D)", fontsize=9, color=PIN, fontweight="bold", ha="left")

# legend
lx, ly = 3.2, 0.45
for i, (c, t) in enumerate([(REQ, "request bus (CPU to blocks)"), (RSP, "response bus (blocks to CPU)"),
                            (PIN, "FPGA pins to the outside"), (WIPE, "hardware wipe path")]):
    line([(lx + i * 3.6, ly), (lx + i * 3.6 + 0.6, ly)], c, lw=4)
    ax.text(lx + i * 3.6 + 0.75, ly, t, va="center", fontsize=10, color="#28363d")

fig.savefig(OUT / "I_architecture.png", bbox_inches="tight", facecolor="white")
print("wrote", OUT / "I_architecture.png")
