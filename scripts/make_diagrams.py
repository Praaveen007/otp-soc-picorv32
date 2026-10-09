#!/usr/bin/env python3
"""make_diagrams.py -- block diagram, firmware flowchart, novelty architecture (PNG)."""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
NAVY, BLUE, TEAL, ORG, GRN, GRY, RED = "#16324f", "#2b6cb0", "#2c9c8f", "#e8890c", "#3a9d4f", "#eef2f6", "#c0392b"

def box(ax, x, y, w, h, text, fc="white", ec=NAVY, tc=NAVY, fs=10, bold=False, lw=1.8, ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=2))
    ax.text(x + w/2, y + h/2, text, ha="center", va="center", fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", zorder=3, linespacing=1.35)

def arrow(ax, p, q, text=None, color=NAVY, both=False, lw=1.8, rad=0.0, fs=8, off=(0, 0.12)):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="<|-|>" if both else "-|>", mutation_scale=14,
                                 color=color, lw=lw, connectionstyle=f"arc3,rad={rad}", zorder=1))
    if text:
        ax.text((p[0]+q[0])/2 + off[0], (p[1]+q[1])/2 + off[1], text, ha="center", va="bottom",
                fontsize=fs, color=color, zorder=4,
                bbox=dict(fc="white", ec="none", pad=0.6))

def canvas(w, h, title, sub=None):
    fig, ax = plt.subplots(figsize=(w, h), dpi=170)
    ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis("off")
    ax.text(w/2, h - 0.35, title, ha="center", va="center", fontsize=17, fontweight="bold", color=NAVY)
    if sub: ax.text(w/2, h - 0.75, sub, ha="center", va="center", fontsize=10.5, color="#555")
    return fig, ax

# ------------------------------------------------------------------ 1. block diagram
def block():
    W, H = 15, 9.6
    fig, ax = canvas(W, H, "OTP Token SoC - Block Diagram",
                     "PicoRV32 + custom SHA-1/HMAC accelerator on RealDigital Boolean (Spartan-7 XC7S50, 100 MHz)")
    ax.add_patch(FancyBboxPatch((0.4, 1.9), 14.2, 6.6, boxstyle="round,pad=0.02,rounding_size=0.2",
                                fc=GRY, ec=NAVY, lw=2.2, ls="--", zorder=0))
    ax.text(0.7, 8.2, "FPGA fabric", fontsize=10, color=NAVY, fontweight="bold")
    box(ax, 1.0, 6.2, 3.4, 1.4, "PicoRV32 CPU\nRV32I - fixed config\nruns C firmware", fc=BLUE, ec=BLUE, tc="white", bold=True)
    box(ax, 1.0, 3.9, 3.4, 1.3, "RAM 16 KB\n0x0000_0000\nfirmware via $readmemh", fc="white")
    arrow(ax, (2.7, 6.2), (2.7, 5.2), "load/store", both=True)
    box(ax, 5.6, 6.35, 8.4, 1.1, "ADDRESS DECODER  -  memory-mapped I/O (valid / ready handshake)", fc=NAVY, ec=NAVY, tc="white", bold=True, fs=11)
    arrow(ax, (4.4, 6.9), (5.6, 6.9), "mem bus", both=True)
    periph = [
        (5.6, "SHA-1 / HMAC\naccelerator\n0x3000_0000\n82 cycles/block\nmidstate regs", ORG, "white"),
        (8.0, "I2C master\n0x1000_2000\nopen-drain\n~400 kHz\nclock stretch", TEAL, "white"),
        (10.3, "UART TX/RX\n0x1000_0000\n115200 8N1\n64 B RX FIFO", TEAL, "white"),
        (12.6, "GPIO + 7-seg\n0x1000_1000\nLED/SW/BTN\nscan + debounce", TEAL, "white"),
    ]
    xs = []
    for x, t, fc, tc in periph:
        w = 2.1 if x < 10.2 else (2.0 if x < 12 else 1.8)
        box(ax, x, 3.7, w, 1.9, t, fc=fc, ec=fc, tc=tc, bold=True, fs=9)
        arrow(ax, (x + w/2, 6.35), (x + w/2, 5.6), both=True)
        xs.append(x + w/2)
    # external world
    ext = [
        (xs[1], "DS3231 RTC\n(Pmod, UTC time)\n+ CR2032"),
        (xs[2], "Laptop terminal\nT / H / K / Q\n(USB-UART)"),
        (xs[3], "7-segment 6-digit code\n+ LED countdown bar"),
    ]
    ax.text(0.7, 1.7, "ON-BOARD / EXTERNAL (outside FPGA)", fontsize=9, color="#666")
    for x, t in ext:
        box(ax, x - 0.95, 0.55, 1.9, 1.1, t, fc="white", ec=GRN, tc=NAVY, fs=8)
    arrow(ax, (xs[1], 3.7), (xs[1], 1.65), "SDA / SCL", color=GRN, both=True)
    arrow(ax, (xs[2], 3.7), (xs[2], 1.65), "TX / RX", color=GRN, both=True)
    arrow(ax, (xs[3], 3.7), (xs[3], 1.65), "an[7:0], seg[6:0]", color=GRN)
    box(ax, 4.6, 0.55, 2.6, 1.1, "Phone authenticator\n(same key, same 6 digits)", fc="white", ec=RED, tc=RED, fs=8.5, ls="--")
    ax.text(0.7, 1.45, "Owners:", fontsize=9, fontweight="bold", color=NAVY)
    ax.text(0.7, 1.15, "VLSI-1: SHA core\nVLSI-2: bus, UART, I2C, 7-seg\nEmbedded: firmware", fontsize=8.5, color=NAVY, va="top")
    ax.text(0.7, 0.95, "", fontsize=8)
    fig.savefig(OUT / "1_block_diagram.png", bbox_inches="tight", facecolor="white"); plt.close(fig)

# ------------------------------------------------------------------ 2. firmware flowchart
def flow():
    W, H = 14.8, 15.6
    fig, ax = canvas(W, H, "OTP Token - Firmware Flowchart", "What the CPU does every second (HOTP RFC 4226 / TOTP RFC 6238)")
    cx = 4.9; bw = 4.6; bh = 0.85
    steps = [
        ("Power-up / reset  -  clear .bss, set stack, init UART + I2C + display", NAVY, "white"),
        ("Self-tests: SHA-1 and HMAC vectors (hardware vs software)", GRY, NAVY),
        ("Read DS3231 over I2C  ->  seconds, minutes, hours, date (BCD)", TEAL, "white"),
        ("Convert calendar time to Unix seconds (UTC)", GRY, NAVY),
        ("T = unix / 30   (TOTP time step, 8-byte big-endian counter)", GRY, NAVY),
        ("Load HMAC key midstates (ipad / opad) into SHA accelerator", ORG, "white"),
        ("Block 1: hash counter T from inner midstate  ->  inner digest", ORG, "white"),
        ("Block 2: hash inner digest from outer midstate  ->  20-byte HMAC", ORG, "white"),
        ("Dynamic truncation (RFC 4226): offset = last nibble, 31-bit word mod 10^6", GRY, NAVY),
        ("Show 6-digit code on 7-segment, print on UART, update LED countdown", GRN, "white"),
    ]
    y = H - 1.6
    ys = []
    for t, fc, tc in steps:
        box(ax, cx - bw/2 + 1.6, y - bh, bw + 1.8, bh, t, fc=fc, ec=fc if fc != GRY else NAVY, tc=tc, fs=8.8, bold=(fc != GRY))
        ys.append(y)
        y -= 1.0
    mx = cx + 1.6 + 0.0 + 1.1
    for i in range(len(steps) - 1):
        arrow(ax, (mx + 0.0, ys[i] - bh), (mx + 0.0, ys[i+1]))
    # decision
    dy = ys[-1] - bh - 0.55
    ax.add_patch(plt.Polygon([(mx, dy + 0.0), (mx + 1.9, dy - 0.5), (mx, dy - 1.0), (mx - 1.9, dy - 0.5)],
                             fc="white", ec=NAVY, lw=1.8, zorder=2))
    ax.text(mx, dy - 0.5, "UART command\nreceived?", ha="center", va="center", fontsize=9, color=NAVY, zorder=3)
    arrow(ax, (mx, ys[-1] - bh), (mx, dy))
    # command box (side note on the "yes" branch)
    box(ax, mx + 2.7, dy - 0.95, 3.6, 0.9, "T<unix> / H<ctr> : recompute code\nK<hex> : load new key   Q : finish", fc="white", ec=ORG, fs=8.3)
    arrow(ax, (mx + 1.9, dy - 0.5), (mx + 2.7, dy - 0.5), "yes", off=(0, 0.05))
    ax.text(mx + 4.5, dy - 1.25, "then continue", ha="center", fontsize=8, color="#666")
    # timer decision
    ty = dy - 1.8
    ax.add_patch(plt.Polygon([(mx, ty), (mx + 1.9, ty - 0.5), (mx, ty - 1.0), (mx - 1.9, ty - 0.5)],
                             fc="white", ec=NAVY, lw=1.8, zorder=2))
    ax.text(mx, ty - 0.5, "1 s tick\nelapsed?", ha="center", va="center", fontsize=9, color=NAVY, zorder=3)
    arrow(ax, (mx, dy - 1.0), (mx, ty), "no", off=(0.25, 0.0))
    def poly(pts, color, text=None, tpos=None):
        for (x0, y0), (x1, y1) in zip(pts[:-2], pts[1:-1]):
            ax.plot([x0, x1], [y0, y1], color=color, lw=1.8, zorder=1)
        arrow(ax, pts[-2], pts[-1], color=color)
        if text: ax.text(*tpos, text, fontsize=8, color=color, ha="center", bbox=dict(fc="white", ec="none", pad=0.6), zorder=4)
    # yes: new second -> re-read the RTC (right channel, up to the RTC box)
    rx = mx + 7.0
    poly([(mx + 1.9, ty - 0.5), (rx, ty - 0.5), (rx, ys[2] - bh/2), (mx + 3.0, ys[2] - bh/2)], GRN,
         "yes: re-read RTC, new code", (rx - 1.75, ty - 0.4))
    # no: nothing to do -> poll again (left channel)
    lx = mx - 3.3
    poly([(mx - 1.9, ty - 0.5), (lx, ty - 0.5), (lx, dy - 0.5), (mx - 1.9, dy - 0.5)], NAVY,
         "no: keep polling", (lx + 0.0, ty - 1.2))
    ax.text(lx - 0.1, ty - 2.0, "Same window -> same code.\nNew 30 s window -> new code,\nno human action.", fontsize=8.5, color="#555", va="top", ha="left")
    fig.savefig(OUT / "2_firmware_flowchart.png", bbox_inches="tight", facecolor="white"); plt.close(fig)

# ------------------------------------------------------------------ 3. novelty architecture
def novelty():
    W, H = 15, 10.4
    fig, ax = canvas(W, H, "Where Our Novelty Kicks In", "Standard approach (slow, software) vs ours (custom hardware HMAC with midstates)")
    # left: baseline
    ax.text(3.6, 8.7, "BASELINE: all-software OTP", ha="center", fontsize=12, fontweight="bold", color=RED)
    box(ax, 0.8, 7.2, 5.6, 1.0, "PicoRV32 runs SHA-1 in C  (CPI ~ 4)", fc="white", ec=RED, tc=RED, bold=True)
    box(ax, 0.8, 5.9, 5.6, 0.9, "HMAC = 4 SHA-1 compressions per code\n(key re-hashed every time)", fc="white", ec=RED, tc=RED)
    box(ax, 0.8, 4.5, 5.6, 1.1, "20,964 cycles / block\n93,758 cycles / code (textbook)\n43,464 with cached midstates", fc=RED, ec=RED, tc="white", bold=True)
    arrow(ax, (3.6, 7.2), (3.6, 6.8), color=RED); arrow(ax, (3.6, 5.9), (3.6, 5.6), color=RED)
    # right: ours
    ax.text(10.6, 8.7, "OURS: hardware accelerator + midstates", ha="center", fontsize=12, fontweight="bold", color=GRN)
    box(ax, 7.6, 7.2, 6.0, 1.0, "PicoRV32 only moves data and does control", fc="white", ec=GRN, tc=GRN, bold=True)
    box(ax, 7.6, 5.9, 6.0, 0.9, "Custom SHA-1 core: 1 round per clock\nrotations = wiring, 16-word schedule window", fc=ORG, ec=ORG, tc="white", bold=True)
    box(ax, 7.6, 4.5, 6.0, 1.1, "82 cycles / block (core)    814 end-to-end over MMIO\n2,364 cycles / code", fc=GRN, ec=GRN, tc="white", bold=True)
    arrow(ax, (10.6, 7.2), (10.6, 6.8), color=GRN); arrow(ax, (10.6, 5.9), (10.6, 5.6), color=GRN)
    ax.text(7.0, 6.35, "vs", fontsize=16, fontweight="bold", color="#555", ha="center", va="center")
    ax.text(7.0, 5.05, "18x vs cached sw\n40x vs textbook", fontsize=9.5, fontweight="bold", color=GRN, ha="center", va="center")
    # novelty detail: HMAC midstate
    ax.add_patch(FancyBboxPatch((0.5, 0.5), 14.0, 3.6, boxstyle="round,pad=0.02,rounding_size=0.2", fc="#fff8ec", ec=ORG, lw=2, zorder=0))
    ax.text(7.5, 3.8, "Novelty 1: HMAC midstate registers  -  2 compressions instead of 4", ha="center", fontsize=11.5, fontweight="bold", color=ORG)
    box(ax, 0.9, 2.2, 2.4, 1.0, "Secret key K\n(set once)", fc="white")
    box(ax, 3.9, 2.9, 2.7, 0.7, "K xor ipad -> compress", fc="white", fs=8.8)
    box(ax, 3.9, 1.8, 2.7, 0.7, "K xor opad -> compress", fc="white", fs=8.8)
    box(ax, 7.2, 2.9, 2.2, 0.7, "mid_i  (saved)", fc=ORG, ec=ORG, tc="white", bold=True, fs=9)
    box(ax, 7.2, 1.8, 2.2, 0.7, "mid_o  (saved)", fc=ORG, ec=ORG, tc="white", bold=True, fs=9)
    box(ax, 10.0, 2.9, 4.0, 0.7, "per code: load mid_i, hash counter T", fc="white", fs=8.8)
    box(ax, 10.0, 1.8, 4.0, 0.7, "then: load mid_o, hash inner digest", fc="white", fs=8.8)
    arrow(ax, (3.3, 2.9), (3.9, 3.25)); arrow(ax, (3.3, 2.5), (3.9, 2.15))
    arrow(ax, (6.6, 3.25), (7.2, 3.25)); arrow(ax, (6.6, 2.15), (7.2, 2.15))
    arrow(ax, (9.4, 3.25), (10.0, 3.25)); arrow(ax, (9.4, 2.15), (10.0, 2.15))
    ax.text(7.5, 1.2, "Novelty 2: standalone token - own RTC (DS3231 via our I2C master), no phone or PC clock needed, matches a standard authenticator app\n"
                       "Novelty 3: proof, not claims - rdcycle benchmarks + 24/24 checks against Python hashlib/hmac + RFC 2202/4226/6238 vectors",
            ha="center", va="center", fontsize=8.8, color=NAVY, linespacing=1.6)
    fig.savefig(OUT / "3_novelty_architecture.png", bbox_inches="tight", facecolor="white"); plt.close(fig)

block(); flow(); novelty()
print("ok")
