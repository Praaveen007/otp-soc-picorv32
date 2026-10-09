#!/usr/bin/env python3
"""make_oled_breadboard.py -- FPGA, DS3231 and OLED sharing 4 breadboard columns."""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/figures")
OUT.mkdir(parents=True, exist_ok=True)
NAVY = "#16324f"
WIRE = {"SCL": "#e8890c", "SDA": "#2b6cb0", "VCC": "#c0392b", "GND": "#222222"}
names = ["SCL", "SDA", "VCC", "GND"]

fig, ax = plt.subplots(figsize=(16, 11.2), dpi=170)
W, H = 16, 11.2
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
ax.text(W / 2, H - 0.4, "OLED on a breadboard: FPGA, DS3231 and OLED share the same 4 columns",
        ha="center", fontsize=16, fontweight="bold", color=NAVY)

# ---------------- breadboard (top half: holes a..e, each numbered column is one strip)
bx, by, bw, bh = 2.2, 3.3, 11.6, 3.6
ax.add_patch(FancyBboxPatch((bx, by), bw, bh, boxstyle="round,pad=0.02,rounding_size=0.15",
                            fc="#f2efe6", ec="#9a9a9a", lw=2, zorder=1))
ax.text(bx + 0.1, by - 0.3, "breadboard (top half)", ha="left", fontsize=10, color="#666", style="italic")
ncol, pitch = 30, 0.37
x0 = bx + 0.55
rows = "abcde"
yrow = {r: by + bh - 0.75 - i * 0.55 for i, r in enumerate(rows)}
for r in rows:
    ax.text(bx + 0.22, yrow[r], r, ha="center", va="center", fontsize=9, color="#666")
cols = {"SCL": 6, "SDA": 12, "VCC": 18, "GND": 24}
for c in range(1, ncol + 1):
    x = x0 + (c - 1) * pitch
    if c % 5 == 0 or c == 1:
        ax.text(x, by + bh - 0.3, str(c), ha="center", fontsize=8, color="#666")
    for r in rows:
        ax.add_patch(Rectangle((x - 0.06, yrow[r] - 0.06), 0.12, 0.12, fc="#555", ec="none", zorder=2))
# highlight the 4 strips used
for n, c in cols.items():
    x = x0 + (c - 1) * pitch
    ax.add_patch(Rectangle((x - 0.16, yrow["e"] - 0.22), 0.32, yrow["a"] - yrow["e"] + 0.44,
                           fc="none", ec=WIRE[n], lw=2.2, ls="--", zorder=3))
    ax.text(x + 0.25, yrow["e"] - 0.35, f"col {c} = {n}", ha="left", va="top", fontsize=9.5,
            fontweight="bold", color=WIRE[n])


def hole(c, r):
    return (x0 + (c - 1) * pitch, yrow[r])


def plug(c, r, color):
    x, y = hole(c, r)
    ax.add_patch(Circle((x, y), 0.11, fc=color, ec="white", lw=1.2, zorder=6))


def wire(p, q, color, bend):
    ax.plot([p[0], p[0], q[0], q[0]], [p[1], bend, bend, q[1]], color=color, lw=3,
            solid_capstyle="round", zorder=5)


def module(x, y, w, h, title, fc, pins_y_top, sub):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.15",
                                fc=fc, ec=NAVY, lw=2, zorder=4))
    ax.text(x + w / 2, y + h / 2 + 0.15, title, ha="center", va="center", fontsize=11.5,
            fontweight="bold", color="white" if fc != "#d6e4f0" else NAVY, zorder=5)
    ax.text(x + w / 2, y + h / 2 - 0.3, sub, ha="center", va="center", fontsize=8.5,
            color="white" if fc != "#d6e4f0" else NAVY, zorder=5)
    pts = []
    for i, n in enumerate(names):
        px = x + 0.45 + i * (w - 0.9) / 3
        py = y + h if pins_y_top else y
        ax.add_patch(Rectangle((px - 0.11, py - 0.11), 0.22, 0.22, fc="#f4d03f", ec="black", zorder=6))
        ax.text(px, py + (0.3 if pins_y_top else -0.3), n, ha="center", va="center", fontsize=9,
                fontweight="bold", color=WIRE[n], zorder=6)
        pts.append((px, py))
    return pts


# FPGA (top left), DS3231 (top right), OLED (bottom)
fp = module(0.5, 8.7, 4.4, 1.2, "Boolean board Pmod JD", "#d6e4f0", False,
            "pin1 R4=SCL  pin3 N5=SDA  3V3  GND")
ds = module(10.9, 8.7, 4.4, 1.2, "DS3231 RTC (ZS-042)", "#1f5fa8", False, "I2C 0x68  (32K, SQW unused)")
ol = module(5.6, 0.6, 4.8, 1.2, "SSD1306 OLED 0.96\"", "#1f5fa8", True, "I2C 0x3C")

for i, n in enumerate(names):
    c = cols[n]
    wire(fp[i], hole(c, "a"), WIRE[n], 8.25 - i * 0.14); plug(c, "a", WIRE[n])
    wire(ds[i], hole(c, "b"), WIRE[n], 7.6 - i * 0.14); plug(c, "b", WIRE[n])
    wire(ol[i], hole(c, "e"), WIRE[n], 2.2 + i * 0.12); plug(c, "e", WIRE[n])

notes = ["Each numbered column (a..e) is one metal strip: everything in column 6 is connected, so SCL of the FPGA, RTC and OLED meet there.",
         "FPGA wire -> hole a, RTC wire -> hole b, OLED wire -> hole e of the SAME column.  Use male-female jumpers (female on the module pins).",
         "Match by NAME on each module (some OLEDs print VCC/GND swapped).  VCC = 3V3 only.  Switch the board OFF while wiring."]
for i, t in enumerate(notes):
    ax.text(W - 0.4, 2.15 - i * 0.0, "", fontsize=1)
for i, t in enumerate(notes):
    ax.text(0.45, 0.15 - i * 0.0 + (2 - i) * 0.0, "", fontsize=1)
fig.text(0.04, 0.035, "\n".join(notes), fontsize=10.5, color=NAVY, va="bottom", linespacing=1.6)

fig.savefig(OUT / "G2_oled_breadboard.png", bbox_inches="tight", facecolor="white")
print("wrote", OUT / "G2_oled_breadboard.png")
