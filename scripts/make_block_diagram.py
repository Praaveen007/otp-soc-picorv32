#!/usr/bin/env python3
"""make_block_diagram.py -- high-resolution architectural block diagram (SVG -> PNG via Chromium).

Writes docs/figures/architecture_block_diagram.svg and .png (3200 x 2140 px).
Needs: pip install playwright (Chromium already installed).
"""
import sys
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/figures")
OUT.mkdir(parents=True, exist_ok=True)
W, H = 1600, 1070

NAVY = "#123a63"
SERIF = "Caladea, 'Bitstream Charter', Georgia, serif"
SANS = "Inter, 'DejaVu Sans', Arial, sans-serif"
el = []


def rect(x, y, w, h, fill, stroke=NAVY, sw=1.6, r=10, dash=None, extra=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d} {extra}/>')


def text(x, y, s, size=15, weight=400, fill="#1b2a33", anchor="middle", family=SANS, style=""):
    el.append(f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
              f'fill="{fill}" text-anchor="{anchor}" {style}>{s}</text>')


def lines(x, y, rows, size=14, gap=19, weight=400, fill="#24343c", anchor="middle", family=SANS):
    for i, r in enumerate(rows):
        text(x, y + i * gap, r, size, weight, fill, anchor, family)


def arrow(x1, y1, x2, y2, color="#1d1d1d", sw=2.4, both=True, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    ms = 'marker-start="url(#a-%s)"' % color.strip("#") if both else ""
    el.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{d} '
              f'{ms} marker-end="url(#a-{color.strip("#")})"/>')


def poly(points, color="#1d1d1d", sw=2.4, end=True, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    pts = " ".join(f"{x},{y}" for x, y in points)
    me = f'marker-end="url(#a-{color.strip("#")})"' if end else ""
    el.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{sw}"{d} {me}/>')


import base64
PH = Path(__file__).resolve().parent.parent / "docs" / "photos"
PHOTOS = {0: "ds3231_cell.jpg", 1: "oled.jpg", 3: "switches.jpg", 4: "sevenseg.jpg", 5: "buttons.jpg"}
_clip = [0]


def photo(name, x, y, w, h, r=7, fit="slice"):
    """Embed a real photo (docs/photos) clipped to a rounded rectangle."""
    data = base64.b64encode((PH / name).read_bytes()).decode()
    _clip[0] += 1
    cid = f"clip{_clip[0]}"
    el.append(f'<clipPath id="{cid}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}"/></clipPath>'
              f'<image href="data:image/jpeg;base64,{data}" x="{x}" y="{y}" width="{w}" height="{h}" '
              f'preserveAspectRatio="xMidYMid {fit}" clip-path="url(#{cid})"/>'
              f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="none" stroke="#7d8a92" stroke-width="1"/>')


# ---------------------------------------------------------------- title
rect(14, 10, W - 28, 96, NAVY, NAVY, r=14)
text(W / 2, 58, "Hardware OTP Token on a PicoRV32 RISC-V SoC", 44, 700, "#ffffff", family=SERIF)
text(W / 2, 92, "Architectural block diagram  ·  Make-a-thon Theme 1  ·  photos: our hardware", 22, 400, "#dbe7f5", family=SERIF)

# ---------------------------------------------------------------- FPGA region
rect(28, 122, 1196, 592, "#fdf1e7", "#c9a184", 1.6, 16)
text(48, 158, "FPGA  (Xilinx Spartan-7 XC7S50-1CSGA324C)", 26, 700, "#1b2a33", "start", SERIF)
rect(46, 174, 1160, 452, "#eef5fc", NAVY, 2, 14)
text(500, 210, "OTP Token SoC  (otp_soc.v, 100 MHz)", 25, 700, "#1b2a33", family=SERIF)

# CPU
rect(66, 236, 196, 262, "#cfe3f8", "#2b5f93", 2, 12)
lines(164, 318, ["PicoRV32", "RISC-V CPU", "(RV32I)"], 27, 34, 700, NAVY, family=SERIF)
lines(164, 438, ["unmodified YosysHQ core", "C firmware, rdcycle"], 13.5, 19, 400, "#2f4450")

# CPU <-> bus
arrow(268, 316, 392, 316)
lines(330, 284, ["Instruction", "fetch"], 15, 18, 500)
arrow(268, 420, 392, 420)
lines(330, 388, ["Data", "load / store"], 15, 18, 500)
text(330, 470, "native valid/ready", 12.5, 400, "#4b5d66")
text(330, 486, "memory interface", 12.5, 400, "#4b5d66")

# bus / decoder
rect(398, 230, 178, 372, "#fbe9a6", "#a8862a", 2, 12)
lines(487, 330, ["System Bus", "&amp;", "Address", "Decoder", "(MMIO)"], 23, 33, 700, "#3a2f0c", family=SERIF)
lines(487, 520, ["addr[31:28] selects", "one block; ready =", "OR, rdata = mux;", "unmapped reads 0"], 12.5, 17, 400, "#4a3e14")

# memory
rect(606, 230, 200, 244, "#dde8f3", "#5c7f9e", 1.8, 12)
text(706, 262, "Memory", 22, 700, "#1b2a33", family=SERIF)
rect(620, 278, 172, 86, "#fbd9d9", "#b5525b", 1.8, 10)
lines(706, 328, ["0x0000_0000 · 2 KB", "UART bootloader"], 15, 20, 400)
text(706, 306, "Boot ROM", 18, 700, "#1b2a33", family=SERIF)
rect(620, 376, 172, 86, "#fbd9d9", "#b5525b", 1.8, 10)
lines(706, 426, ["0x1000_0000 · 32 KB", "firmware, data, stack"], 15, 20, 400)
text(706, 404, "App RAM", 18, 700, "#1b2a33", family=SERIF)
arrow(578, 320, 618, 320)
arrow(578, 418, 618, 418)

# peripherals group
rect(830, 186, 362, 424, "#f8f3fc", "#8a5fb8", 1.6, 12, "6 4")
text(1011, 212, "Memory-mapped peripherals", 20, 700, "#1b2a33", family=SERIF)
per = [
    ("SHA-1 / HMAC Accelerator", "0x4000_0000 · 1 round/clock, 82 cycles", "#ffe3c4", "#d17a1c", True),
    ("I²C Master", "0x5000_0000 · DS3231 RTC + SSD1306 OLED", "#d6f1e4", "#2f9a6e", True),
    ("Ring-Oscillator TRNG", "0x6000_0000 · 8 rings, RCT + APT health", "#ece0f8", "#8656b7", True),
    ("UART", "0x2000_0000 · 115200 8N1, 64-byte RX FIFO", "#ffffff", "#5c6f7a", False),
    ("GPIO / 7-Segment", "0x3000_0000 · switches, buttons, LEDs, display", "#ffffff", "#5c6f7a", False),
]
py0, ph, pg = 228, 66, 9
pyc = []
for i, (t, s, fc, ec, custom) in enumerate(per):
    y = py0 + i * (ph + pg)
    w = 252 if i == 0 else 326
    rect(846, y, w, ph, fc, ec, 2, 9)
    cx = 846 + w / 2
    text(cx, y + 27, t, 18, 700, "#1b2a33", family=SERIF)
    text(cx, y + 50, s, 12.2 if i == 0 else 13, 400, "#2f4450")
    pyc.append(y + ph / 2)
    if custom:
        el.append(f'<rect x="{846 + w - (78 if i else 0) - 2}" y="{y - 9}" width="74" height="18" rx="9" fill="{ec}"/>' if i else "")
        if i:
            text(846 + w - 43, y + 4, "custom", 11.5, 600, "#ffffff")
# key vault sub-box on SHA row
rect(1104, py0 + 2, 70, ph - 4, "#ffd2a1", "#d17a1c", 1.6, 7)
lines(1139, py0 + 20, ["Key vault", "write-only", "key never", "read back"], 10.5, 12.5, 600, "#5a3307")
el.append(f'<rect x="976" y="{py0 - 9}" width="74" height="18" rx="9" fill="#d17a1c"/>')
text(1013, py0 + 4, "custom", 11.5, 600, "#ffffff")

# bus to peripherals trunk
poly([(818, 560), (818, pyc[0])], "#1d1d1d", 2.4, end=False)
arrow(580, 560, 818, 560)
for yc in pyc:
    arrow(818, yc, 842, yc, both=False)
el.append('<circle cx="818" cy="560" r="0"/>')

# wipe path GPIO -> vault
poly([(1172, pyc[4]), (1184, pyc[4]), (1184, py0 + ph + 4), (1150, py0 + ph + 4)], "#c0392b", 2.2, end=True, dash="6 4")
el.append(f'<text x="1201" y="{(pyc[4] + py0) / 2 + 40}" font-family="{SANS}" font-size="11.5" font-weight="600" fill="#c0392b" '
          f'transform="rotate(-90 1201 {(pyc[4] + py0) / 2 + 40})" text-anchor="middle">wipe_in = BTN3 + BTN2 (no CPU)</text>')

# clock / reset
rect(170, 644, 270, 54, "#e9e1f8", "#7b5cb3", 1.8, 9)
lines(305, 688, ["100 MHz oscillator (F14)"], 15, 20, 400)
text(305, 666, "Clock", 17, 700, "#1b2a33", family=SERIF)
rect(540, 644, 270, 54, "#fbe0e0", "#b5525b", 1.8, 9)
lines(675, 688, ["BTN1 (resetn = ~btn[1])"], 15, 20, 400)
text(675, 666, "Reset", 17, 700, "#1b2a33", family=SERIF)
arrow(305, 642, 305, 630, both=False)
arrow(675, 642, 675, 630, both=False)

# ---------------------------------------------------------------- external devices
rect(1264, 122, 322, 592, "#f1f9ee", "#5aa25a", 1.6, 16, "7 5")
text(1425, 154, "Board &amp; external devices", 22, 700, "#1b2a33", family=SERIF)
ext = [
    ("DS3231 RTC", ["battery-backed UTC", "time, I²C 0x68"], "I²C"),
    ("SSD1306 OLED", ["wrong-PIN alerts,", "IST time, I²C 0x3C"], "I²C"),
    ("PC / Laptop", ["USB-UART (FT2232):", "upload, console"], "UART"),
    ("Switches", ["16-bit, 4-digit", "PIN input"], "GPIO in"),
    ("7-Segment display", ["8 digits: the", "6-digit OTP code"], "GPIO out"),
    ("Buttons", ["BTN0 submit, BTN1", "reset, BTN2+3 wipe"], "GPIO in"),
]
ey0, eh, eg = 172, 82, 9
for i, (t, s, lab) in enumerate(ext):
    y = ey0 + i * (eh + eg)
    rect(1276, y, 298, eh, "#ffffff", "#9cc59c", 1.4, 9)
    text(1400, y + 30, t, 16.5, 700, "#1b2a33", "start", SERIF)
    lines(1400, y + 52, s, 12.5, 17, 400, "#2f4450", "start")
    yc = y + eh / 2
    arrow(1210, yc, 1272, yc)
    text(1241, yc - 8, lab, 12, 600, "#1b2a33")
    ix, iy = 1284, y + 7           # photo area 110 x (eh - 14)
    if i == 2:  # laptop (drawn)
        el.append(f'<rect x="{ix+18}" y="{iy+6}" width="72" height="42" rx="3" fill="#2c3e50"/>')
        el.append(f'<rect x="{ix+23}" y="{iy+11}" width="62" height="32" fill="#8fc3f1"/>')
        el.append(f'<path d="M{ix+8} {iy+50} h92 l-6 8 h-80 z" fill="#5d6d7e"/>')
    else:
        photo(PHOTOS[i], ix, iy, 110, eh - 14)

# ---------------------------------------------------------------- end-to-end
rect(28, 732, 1106, 324, "#ffffff", NAVY, 1.8, 16)
el.append(f'<path d="M28 748 a16 16 0 0 1 16 -16 h280 l30 0 v44 h-326 z" fill="{NAVY}"/>')
text(46, 763, "End-to-end system", 24, 700, "#ffffff", "start", SERIF)

# token: real photo of the board running the firmware
rect(48, 792, 380, 168, "#eaf5e4", "#9cc59c", 1.2, 10)
photo("board.jpg", 58, 802, 206, 148, r=8)
text(276, 840, "OTP token", 22, 700, "#1b2a33", "start", SERIF)
lines(276, 864, ["Boolean board running", "the firmware: code on", "the 7-segment display", "after the PIN"], 13.5, 19, 400, "#2f4450", "start")

arrow(436, 876, 556, 876)
lines(496, 846, ["UART", "(USB serial)"], 15, 18, 500)

# laptop icon
el.append('<g transform="translate(582,800)">'
          '<rect x="16" y="0" width="140" height="88" rx="6" fill="#2c3e50"/>'
          '<rect x="24" y="8" width="124" height="70" fill="#8fc3f1"/>'
          '<path d="M0 92 h172 l-12 14 h-148 z" fill="#5d6d7e"/></g>')
text(668, 936, "Host tools", 21, 700, "#1b2a33", family=SERIF)
lines(668, 960, ["otp_console.py: upload firmware,", "console, clock sync, QR", "enrolment, forward alerts"], 14, 19, 400)

arrow(784, 876, 900, 876)
lines(842, 846, ["HTTP", "(localhost:8000)"], 15, 18, 500)

# server + globe icon
el.append('<g transform="translate(930,794)">'
          '<rect x="0" y="0" width="70" height="104" rx="6" fill="#33475b"/>'
          + "".join(f'<rect x="10" y="{14 + k * 24}" width="50" height="6" rx="3" fill="#a9c4dd"/>' for k in range(4))
          + '<circle cx="118" cy="44" r="38" fill="none" stroke="#1f5fae" stroke-width="5"/>'
          '<ellipse cx="118" cy="44" rx="16" ry="38" fill="none" stroke="#1f5fae" stroke-width="4"/>'
          '<line x1="80" y1="44" x2="156" y2="44" stroke="#1f5fae" stroke-width="4"/>'
          '<line x1="86" y1="26" x2="150" y2="26" stroke="#1f5fae" stroke-width="3"/>'
          '<line x1="86" y1="62" x2="150" y2="62" stroke="#1f5fae" stroke-width="3"/></g>')
text(1010, 936, "Bank website", 21, 700, "#1b2a33", family=SERIF)
lines(1010, 960, ["bank_server.py: password +", "OTP login, token alerts,", "new key only after owner OK"], 14, 19, 400)
text(581, 1040, "No code is ever sent between token and bank: both compute HMAC-SHA-1(key, ⌊unix / 30⌋) and compare.",
     14.5, 600, "#b03a2e")

# ---------------------------------------------------------------- main functions
rect(1152, 732, 434, 324, "#e9f1fb", "#9db7d3", 1.6, 16)
el.append(f'<path d="M1152 748 a16 16 0 0 1 16 -16 h402 a16 16 0 0 1 16 16 v28 h-434 z" fill="{NAVY}"/>')
text(1172, 763, "Main functions", 22, 700, "#ffffff", "start", SERIF)
funcs = ["PIN unlock on the switches (4 digits, 90 s)", "TOTP, RFC 6238, 6 digits, matches", "Google Authenticator",
         "SHA-1 / HMAC in hardware (15.9× per code)", "Trusted UTC time from the DS3231",
         "TRNG keys with health tests", "Write-only key vault", "Alerts on OLED, UART and bank site",
         "Key wipe: 3 wrong PINs or BTN2 + BTN3"]
yy = 800
for f in funcs:
    if f == "Google Authenticator":
        text(1192, yy, f, 15, 400, "#1b2a33", "start")
    else:
        el.append(f'<circle cx="1176" cy="{yy - 5}" r="3.6" fill="{NAVY}"/>')
        text(1190, yy, f, 15, 400, "#1b2a33", "start")
    yy += 29

# ---------------------------------------------------------------- write
markers = ""
for c in {"1d1d1d", "c0392b"}:
    markers += (f'<marker id="a-{c}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" '
                f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#{c}"/></marker>')
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
       f'<defs>{markers}</defs><rect width="{W}" height="{H}" fill="#ffffff"/>' + "\n".join(e for e in el if e) + "</svg>")
(OUT / "architecture_block_diagram.svg").write_text(svg)

from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch()
    pg_ = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
    pg_.set_content(f'<html><body style="margin:0">{svg}</body></html>')
    pg_.wait_for_timeout(300)
    pg_.screenshot(path=str(OUT / "architecture_block_diagram.png"), clip={"x": 0, "y": 0, "width": W, "height": H})
    b.close()
print("wrote", OUT / "architecture_block_diagram.png")
