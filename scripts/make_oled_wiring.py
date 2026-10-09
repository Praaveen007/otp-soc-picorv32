#!/usr/bin/env python3
"""make_oled_wiring.py -- FPGA Pmod JD -> DS3231 (ZS-042) -> SSD1306 OLED wiring picture."""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/figures")
OUT.mkdir(parents=True, exist_ok=True)
NAVY, GRY = "#16324f", "#eef2f6"
WIRE = {"SCL": "#e8890c", "SDA": "#2b6cb0", "VCC": "#c0392b", "GND": "#222222"}

fig, ax = plt.subplots(figsize=(16, 8.6), dpi=170)
W, H = 16, 8.6
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
ax.text(W / 2, H - 0.45, "OLED wiring: FPGA  ->  DS3231 RTC  ->  SSD1306 OLED   (one I2C bus, two devices)",
        ha="center", fontsize=16, fontweight="bold", color=NAVY)


def board(x, y, w, h, title, fc, sub=""):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.18",
                                fc=fc, ec=NAVY, lw=2, zorder=1))
    ax.text(x + w / 2, y + h + 0.28, title, ha="center", fontsize=12.5, fontweight="bold", color=NAVY)
    if sub:
        ax.text(x + w / 2, y - 0.32, sub, ha="center", fontsize=9.5, color=NAVY, style="italic")


def pin(x, y, name, side, color):
    ax.add_patch(Rectangle((x - 0.13, y - 0.13), 0.26, 0.26, fc="#f4d03f", ec="black", lw=1, zorder=4))
    dx = -0.25 if side == "left" else 0.25
    ax.text(x + dx, y, name, ha="right" if side == "left" else "left", va="center",
            fontsize=10, fontweight="bold", color=color, zorder=5)


def wire(p, q, color):
    xm = (p[0] + q[0]) / 2
    ax.plot([p[0], xm, xm, q[0]], [p[1], p[1], q[1], q[1]], color=color, lw=3.2,
            solid_capstyle="round", zorder=3)


names = ["SCL", "SDA", "VCC", "GND"]
ys = [5.9, 5.1, 4.3, 3.5]

# FPGA Pmod JD
board(0.4, 2.4, 3.6, 4.6, "Boolean board  Pmod JD", "#d6e4f0", "(already wired for the RTC)")
fpga = [("pin 1  R4", "SCL"), ("pin 3  N5", "SDA"), ("3V3", "VCC"), ("GND", "GND")]
fp = []
for (lab, n), y in zip(fpga, ys):
    x = 3.75
    pin(x, y, lab, "left", WIRE[n])
    fp.append((x, y))

# DS3231 (ZS-042): 6-pin side left, 4-pin pass-through right
board(6.1, 2.4, 3.8, 4.6, "DS3231 RTC (ZS-042)", "#1f5fa8", "I2C address 0x68")
ax.add_patch(Circle((8.0, 4.7), 0.75, fc="#c9c9c9", ec="black", lw=1.2, zorder=2))
ax.text(8.0, 4.7, "CR2032", ha="center", va="center", fontsize=8.5, zorder=3)
ax.text(6.55, 6.65, "6-pin side", fontsize=9, color="white", fontweight="bold")
ax.text(8.65, 6.65, "4-pin side", fontsize=9, color="white", fontweight="bold")
ds_l, ds_r = [], []
for n, y in zip(names, ys):
    pin(6.35, y, "", "right", WIRE[n]); ax.text(6.6, y, n, va="center", fontsize=9.5, color="white", fontweight="bold", zorder=5)
    pin(9.65, y, "", "left", WIRE[n]);  ax.text(9.4, y, n, va="center", ha="right", fontsize=9.5, color="white", fontweight="bold", zorder=5)
    ds_l.append((6.35, y)); ds_r.append((9.65, y))
ax.text(8.0, 2.95, "(32K, SQW not used)", ha="center", fontsize=8.5, color="white")

# OLED
board(11.9, 2.4, 3.7, 4.6, "SSD1306 OLED 0.96\"", "#1f5fa8", "I2C address 0x3C (jumper on 0x78)")
ax.add_patch(Rectangle((12.85, 3.0), 2.45, 3.4, fc="black", ec="#555", lw=1.5, zorder=2))
ax.text(14.07, 4.7, "LOCKED:\nENTER PIN", ha="center", va="center", fontsize=9, color="white",
        family="monospace", zorder=3)
ol = []
for n, y in zip(names, ys):
    pin(12.15, y, "", "right", WIRE[n]); ax.text(12.4, y, n, va="center", fontsize=9.5, color="white", fontweight="bold", zorder=5)
    ol.append((12.15, y))

for a, b, n in zip(fp, ds_l, names):
    wire(a, b, WIRE[n])
for a, b, n in zip(ds_r, ol, names):
    wire(a, b, WIRE[n])
ax.text(5.05, 6.55, "wires you\nalready have", ha="center", fontsize=9.5, color=NAVY)
ax.text(10.9, 6.55, "4 NEW wires\n(female-female)", ha="center", fontsize=9.5, color="#c0392b", fontweight="bold")

notes = ["1. Switch the board OFF before wiring.",
         "2. Match by NAME (GND-GND, VCC-VCC, SCL-SCL, SDA-SDA), not by position: some OLEDs print VCC and GND swapped.",
         "3. VCC = 3V3 only (not 5 V).   No DS3231 4-pin side? Put all four signals on a breadboard: FPGA, RTC and OLED in the same 4 rows.",
         "4. Power on, BTN1, upload: the console prints  [OLED] SSD1306 at I2C 0x3C  and the RTC time as before."]
for i, t in enumerate(notes):
    ax.text(0.45, 1.55 - i * 0.42, t, fontsize=10.5, color=NAVY)

fig.savefig(OUT / "G_oled_wiring.png", bbox_inches="tight", facecolor="white")
print("wrote", OUT / "G_oled_wiring.png")
