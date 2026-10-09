#!/usr/bin/env python3
"""make_system_flow.py -- end-to-end picture: token board, laptop console, bank website, user."""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/figures")
OUT.mkdir(parents=True, exist_ok=True)
NAVY, BLUE, TEAL, ORG, RED, GRY = "#16324f", "#2b6cb0", "#2c9c8f", "#e8890c", "#c0392b", "#eef2f6"

fig, ax = plt.subplots(figsize=(16, 9), dpi=170)
W, H = 16, 9
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
ax.text(W / 2, H - 0.4, "End to end: hardware token, laptop, bank website", ha="center",
        fontsize=17, fontweight="bold", color=NAVY)


def box(x, y, w, h, title, lines, fc, ec=NAVY):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.18",
                                fc=fc, ec=ec, lw=2, zorder=1))
    ax.text(x + 0.25, y + h - 0.38, title, fontsize=12.5, fontweight="bold", color=NAVY, va="center")
    for i, t in enumerate(lines):
        ax.text(x + 0.3, y + h - 0.95 - i * 0.43, t, fontsize=10, color="#1c2a2f", va="center")


def arrow(p, q, text, color, off=(0, 0.25), both=False):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="<|-|>" if both else "-|>", mutation_scale=16,
                                 color=color, lw=2.4, zorder=2))
    ax.text((p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1], text, ha="center", va="center",
            fontsize=9.5, color=color, fontweight="bold", zorder=3,
            bbox=dict(fc="white", ec="none", pad=1.5))


box(0.4, 3.0, 4.9, 4.9, "Token: Boolean board (Spartan-7)", [
    "PicoRV32 RV32I + firmware",
    "SHA-1/HMAC core, write-only key vault",
    "TRNG (8 ring oscillators)",
    "I2C: DS3231 RTC (UTC time)",
    "I2C: SSD1306 OLED (alerts)",
    "PIN on switches, BTN0",
    "code on the 7-segment display",
    "wipe: 3 wrong PINs or BTN2+BTN3"], "#d6e4f0")
box(6.4, 4.3, 3.6, 3.6, "Laptop: otp_console.py", [
    "uploads otp.bin (bootloader)",
    "sync: sets the RTC to UTC",
    "QR window for a new key",
    "forwards security events",
    "to the bank"], GRY)
box(11.1, 3.0, 4.5, 4.9, "Bank: bank_server.py", [
    "stores the key + PBKDF2 password",
    "login = password + 6-digit code",
    "recomputes HOTP(key, unix/30)",
    "+-1 step window, each code once",
    "5 failed logins -> 5 min lock",
    "alerts page for the owner",
    "new key only after owner confirms",
    "/monitor: server view"], "#e8f4ee")
box(6.4, 0.5, 3.6, 2.6, "User", [
    "reads the code on the token",
    "types it with the password",
    "in the browser (laptop/phone)"], "#fdf3e2")

arrow((5.3, 6.5), (6.4, 6.5), "USB UART 115200", BLUE, both=True)
arrow((10.0, 6.5), (11.1, 6.5), "HTTP events", TEAL)
arrow((2.85, 3.0), (6.4, 1.8), "reads the code", ORG, off=(-0.4, 0.3))
arrow((10.0, 1.8), (13.35, 3.0), "password + code", ORG, off=(0.3, 0.3))
ax.text(8.2, 3.75, "no code is ever sent between token and bank:\nboth compute HMAC-SHA-1(key, floor(unix/30))",
        ha="center", fontsize=10.5, color=RED, fontweight="bold")

fig.savefig(OUT / "H_system_flow.png", bbox_inches="tight", facecolor="white")
print("wrote", OUT / "H_system_flow.png")
