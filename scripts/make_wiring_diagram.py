#!/usr/bin/env python3
"""make_wiring_diagram.py -- DS3231 wiring + how board and phone make the same OTP."""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
NAVY, BLUE, TEAL, ORG, GRN, GRY, RED = "#16324f", "#2b6cb0", "#2c9c8f", "#e8890c", "#3a9d4f", "#eef2f6", "#c0392b"

def box(ax, x, y, w, h, text, fc="white", ec=NAVY, tc=NAVY, fs=9.5, bold=False, ls="-", lw=1.8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=2))
    ax.text(x + w/2, y + h/2, text, ha="center", va="center", fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", zorder=3, linespacing=1.35)

def arrow(ax, p, q, color=NAVY, both=False, lw=1.8, ls="-"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="<|-|>" if both else "-|>", mutation_scale=13,
                                 color=color, lw=lw, linestyle=ls, zorder=1))

def line(ax, pts, color=NAVY, lw=2.0):
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, lw=lw, zorder=1, solid_capstyle="round")

def label(ax, x, y, t, color=NAVY, fs=8.5, ha="center"):
    ax.text(x, y, t, ha=ha, va="center", fontsize=fs, color=color, zorder=4,
            bbox=dict(fc="white", ec="none", pad=0.8))

W, H = 16.4, 13.6
fig, ax = plt.subplots(figsize=(W, H), dpi=170)
ax.set_xlim(0, W); ax.set_ylim(-0.4, H); ax.axis("off")
ax.text(W/2, H - 0.4, "DS3231 RTC wiring, and how the board and the phone make the same code",
        ha="center", fontsize=16.5, fontweight="bold", color=NAVY)

# ---------------------------------------------------------------- part A: wiring
ax.text(0.5, H - 1.15, "A.  Hardware connection (4 wires)", fontsize=12.5, fontweight="bold", color=BLUE)
ax.add_patch(FancyBboxPatch((0.5, 7.7), 6.9, 4.5, boxstyle="round,pad=0.02,rounding_size=0.2",
                            fc=GRY, ec=NAVY, lw=2, ls="--", zorder=0))
ax.text(0.8, 11.9, "RealDigital Boolean board (Spartan-7)", fontsize=9.5, fontweight="bold", color=NAVY, va="center")
box(ax, 0.9, 9.3, 3.1, 1.9, "PicoRV32\n+ I2C master\n(our RTL)", fc=BLUE, ec=BLUE, tc="white", bold=True)
box(ax, 4.5, 8.0, 2.4, 3.2, "Pmod header\n\n3V3\nGND\nIO a  (SDA)\nIO b  (SCL)", fc="white", ec=NAVY, fs=9)
arrow(ax, (4.0, 10.25), (4.5, 10.25), both=True)
label(ax, 4.25, 10.6, "MMIO", fs=7.5)
ax.text(2.45, 8.7, "pins a and b are\nchosen in the XDC", ha="center", fontsize=8, color="#555")

# wires board -> module
mx0, mx1 = 9.3, 15.9
box(ax, mx0, 8.0, mx1 - mx0, 4.2, "", fc="white", ec=GRN, ls="-")
ax.text((mx0 + mx1)/2, 11.85, "DS3231 RTC module (Pmod or jumper wires)", ha="center", fontsize=9.5, fontweight="bold", color=GRN)
ys = {"3V3": 10.75, "GND": 10.15, "SDA": 9.35, "SCL": 8.75}
cols = {"3V3": RED, "GND": "#444", "SDA": ORG, "SCL": TEAL}
for k, y in ys.items():
    line(ax, [(6.9, y), (mx0 + 0.0, y)], color=cols[k])
    ax.plot([mx0 + 0.0], [y], marker="o", color=cols[k], ms=6, zorder=5)
    label(ax, 8.1, y + 0.2, k, color=cols[k], fs=9)
    ax.text(mx0 + 0.25, y, {"3V3": "VCC", "GND": "GND", "SDA": "SDA", "SCL": "SCL"}[k], fontsize=9, va="center", color=NAVY)
# pull-ups
for k in ("SDA", "SCL"):
    x = 8.35 if k == "SDA" else 8.75
    ax.plot([x, x], [ys[k], 11.3], color=cols[k], lw=1.5, zorder=1, ls=":")
label(ax, 8.55, 11.55, "4.7k pull-ups to 3V3\n(most modules have them)", fs=7.8, color=RED)
box(ax, 11.3, 8.4, 2.0, 3.0, "DS3231\nTCXO RTC\nI2C addr 0x68\nsecs, mins, hrs,\ndate (BCD)\n\nset to UTC", fc="#eaf6ee", ec=GRN, fs=8.8)
box(ax, 13.7, 8.6, 1.9, 1.3, "CR2032\nbattery\nkeeps time\nwhen off", fc="white", ec=GRN, fs=8.3)
ax.text(11.3, 8.15, "", fontsize=8)
box(ax, 13.7, 10.2, 1.9, 1.2, "Temp sensor\n(read, not used\nfor the code)", fc="white", ec="#999", fs=7.8, ls="--")
arrow(ax, (mx0 + 1.4 + 0.6, 9.9), (11.3, 9.9), color=GRN, both=True)
ax.text(8.0, 7.05, "Power the module from 3V3, not 5V (Spartan-7 pins are not 5V tolerant).\nSet the DS3231 to UTC once, or the codes will not match the phone.",
        ha="center", fontsize=8.8, color=RED)

# ---------------------------------------------------------------- part B: two pipelines
ax.text(0.5, 6.55, "B.  Two independent generators, one shared secret", fontsize=12.5, fontweight="bold", color=BLUE)
bw, gap, x0 = 2.05, 0.4, 2.0
row_board, row_phone = 3.7, 0.9
steps_board = [
    ("Time source\nDS3231 over I2C\n(UTC)", TEAL, "white"),
    ("Unix seconds\n(firmware,\nBCD to epoch)", GRY, NAVY),
    ("T = unix / 30\n8-byte counter", GRY, NAVY),
    ("HMAC-SHA-1\nhardware core\n(82 cycles/blk)", ORG, "white"),
    ("Truncate\n(RFC 4226)\n6 digits", GRY, NAVY),
]
steps_phone = [
    ("Time source\nphone clock\n(network time)", TEAL, "white"),
    ("Unix seconds", GRY, NAVY),
    ("T = unix / 30\n8-byte counter", GRY, NAVY),
    ("HMAC-SHA-1\nin app software", ORG, "white"),
    ("Truncate\n(RFC 4226)\n6 digits", GRY, NAVY),
]
for row, steps, name, nc in ((row_board, steps_board, "Our board", BLUE), (row_phone, steps_phone, "Phone\nauthenticator\napp", "#7a4fb5")):
    box(ax, 0.3, row, 1.45, 1.4, name, fc=nc, ec=nc, tc="white", bold=True, fs=9)
    for i, (t, fc, tc) in enumerate(steps):
        x = x0 + i * (bw + gap)
        box(ax, x, row, bw, 1.4, t, fc=fc, ec=(fc if fc != GRY else NAVY), tc=tc, fs=8.4, bold=(fc != GRY))
        if i < len(steps) - 1:
            arrow(ax, (x + bw, row + 0.7), (x + bw + gap, row + 0.7))
    arrow(ax, (1.75, row + 0.7), (x0, row + 0.7))

# shared secret boxes
kx = x0 + 3 * (bw + gap)
box(ax, kx - 0.3, 5.55, bw + 0.6, 0.75, "Secret key K  (stored in firmware)", fc="#fff8ec", ec=ORG, fs=8.2, bold=True)
arrow(ax, (kx + bw/2, 5.55), (kx + bw/2, row_board + 1.4), color=ORG)
box(ax, kx - 0.5, 0.0, bw + 1.0, 0.7, "Same K in Base32\n(typed or scanned once)", fc="#fff8ec", ec=ORG, fs=8.2, bold=True)
arrow(ax, (kx + bw/2, 0.7), (kx + bw/2, row_phone), color=ORG)
# display and match
dx = x0 + 4 * (bw + gap)
ax.text(dx + bw/2, row_board + 1.65, "7-segment display", ha="center", fontsize=8.5, color=GRN, fontweight="bold")
ax.text(dx + bw/2, row_phone + 1.65, "phone screen", ha="center", fontsize=8.5, color="#7a4fb5", fontweight="bold")
mxm = dx + bw + 0.35
box(ax, mxm, 1.6, 1.15, 4.2, "SAME\n6 digits\n\n=\n\nPASS", fc=GRN, ec=GRN, tc="white", bold=True, fs=10)
arrow(ax, (dx + bw, row_board + 0.7), (mxm, 4.4), color=GRN)
arrow(ax, (dx + bw, row_phone + 0.7), (mxm, 2.9), color=GRN)
ax.text(2.0, 5.95, "Same key + same 30 s window + same algorithm\n= same code. No network link between the two.",
        fontsize=9, color=NAVY, va="center", style="italic")
fig.savefig(OUT / "4_rtc_wiring_and_phone_match.png", bbox_inches="tight", facecolor="white")
print("ok")
