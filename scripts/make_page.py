#!/usr/bin/env python3
"""make_page.py -- build the results page from the simulation outputs.

usage: make_page.py BUILD_DIR OUT_HTML
Reads results.json, wave.json and synth/*.stat; writes one self-contained HTML file.
"""
import json
import re
import sys
from pathlib import Path

BLOCKS = [
    ("sha1_mmio", "SHA-1/HMAC core + registers", "custom RTL (mandatory block)"),
    ("i2c_master", "I2C master", "ours"),
    ("uart_mmio", "UART TX + RX", "ours (TX layout = kit)"),
    ("gpio7seg", "GPIO + 7-segment", "ours"),
]


def stat(path: Path):
    if not path.exists():
        return None
    s = path.read_text()
    def cells(pattern):
        return sum(int(n) for n in re.findall(pattern + r"\s+(\d+)", s))
    return {
        "lut": cells(r"\bLUT[1-6]"),
        "ff": cells(r"\bFD[RSCP]E"),
        "carry": cells(r"\bCARRY4"),
        "bram36": cells(r"\bRAMB36E1"),
        "bram18": cells(r"\bRAMB18E1"),
        "dsp": cells(r"\bDSP48E1"),
        "lutram": cells(r"\bRAM(?:32|64|128|256)[A-Z0-9]*"),
    }


def main() -> None:
    build, out = Path(sys.argv[1]), Path(sys.argv[2])
    res = json.loads((build / "results.json").read_text())
    wave = json.loads((build / "wave.json").read_text())
    synth = []
    for mod, name, role in BLOCKS:
        st = stat(build / "synth" / f"{mod}.stat")
        if st:
            synth.append(dict(st, name=name, role=role))
    total = stat(build / "synth" / "otp_soc.stat")
    data = {"res": res, "wave": wave, "synth": synth, "total": total}
    blob = json.dumps(data).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", blob)
    out.write_text(html)
    print(f"wrote {out} ({len(html) // 1024} KB)")


TEMPLATE = r"""<title>OTP Token SoC Simulation</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&family=IBM+Plex+Sans:wght@400;500;600&family=JetBrains+Mono:wght@400;600&display=swap">
<style>
/* Layout: a datasheet column (60rem); the board/phone bench breaks out wider. */
:root {
  --bg: #f1f3ef;
  --surface: #fafbf8;
  --ink: #17201c;
  --muted: #58635d;
  --rule: #d3d9d4;
  --accent: #1e6b57;          /* solder-mask green */
  --accent-soft: #dcebe4;
  --good: #1d7a40;
  --good-soft: #dff0e4;
  --bad: #b3261e;
  --board: #121719;           /* the physical board: dark in both themes */
  --board-edge: #2a3235;
  --board-ink: #c9d2cf;
  --seg-on: #ff4b2b;
  --seg-off: #3a2420;
  --led-on: #ff4b2b;
  --led-off: #3b2b28;
  --phone: #ffffff;
  --phone-ink: #111816;
  --phone-muted: #66706b;
  --s1: #2a78d6;              /* chart: SHA register writes */
  --s2: #eb6834;              /* chart: SHA register reads */
  --s3: #1baf7a;              /* chart: RAM data */
  --s0: #9aa39e;              /* chart: instruction fetch (background activity) */
  --bar: #2a78d6;
  --f-display: "Archivo", "Arial Narrow", Arial, sans-serif;
  --f-body: "IBM Plex Sans", "Segoe UI", system-ui, sans-serif;
  --f-mono: "JetBrains Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0f1412; --surface: #161c1a; --ink: #e2e8e4; --muted: #9aa59f; --rule: #2b3431;
    --accent: #5bb89b; --accent-soft: #1b2b26; --good: #5cc283; --good-soft: #17291e; --bad: #f2756a;
    --board: #0b0f10; --board-edge: #2a3235; --board-ink: #c9d2cf;
    --phone: #1d2422; --phone-ink: #eef2ef; --phone-muted: #9aa59f;
    --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s0: #5f6964; --bar: #3987e5;
    color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #0f1412; --surface: #161c1a; --ink: #e2e8e4; --muted: #9aa59f; --rule: #2b3431;
  --accent: #5bb89b; --accent-soft: #1b2b26; --good: #5cc283; --good-soft: #17291e; --bad: #f2756a;
  --board: #0b0f10; --board-edge: #2a3235; --board-ink: #c9d2cf;
  --phone: #1d2422; --phone-ink: #eef2ef; --phone-muted: #9aa59f;
  --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s0: #5f6964; --bar: #3987e5;
  color-scheme: dark;
}
* { box-sizing: border-box; }
body { background: var(--bg); color: var(--ink); font-family: var(--f-body); font-size: 15px; line-height: 1.55; }
.page { max-width: 64rem; margin: 0 auto; padding-inline: 20px; padding-block: 28px 64px; display: grid; gap: 44px; }
h1, h2, h3 { font-family: var(--f-display); text-wrap: balance; margin: 0; }
h1 { font-size: clamp(2.2rem, 5vw, 3.4rem); font-weight: 760; font-stretch: 82%; letter-spacing: -0.01em; line-height: 1.02; }
h2 { font-size: 1.45rem; font-weight: 700; font-stretch: 88%; }
h3 { font-size: 1.02rem; font-weight: 650; font-stretch: 95%; }
p { margin: 0; max-width: 68ch; }
code, .mono { font-family: var(--f-mono); font-size: 0.86em; }
.eyebrow { font-family: var(--f-mono); font-size: 0.74rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
.muted { color: var(--muted); }
section { display: grid; gap: 16px; min-width: 0; }
.sec-head { display: grid; gap: 6px; }

/* ---------- header ---------- */
.head { display: grid; gap: 14px; border-bottom: 1px solid var(--rule); padding-bottom: 22px; }
.partline { display: flex; flex-wrap: wrap; gap: 8px 18px; align-items: baseline; }
.partno { font-family: var(--f-mono); font-size: 0.8rem; color: var(--accent); border: 1px solid var(--accent); padding: 2px 8px; border-radius: 3px; }
.lead { font-size: 1.06rem; max-width: 62ch; }
.facts { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); border: 1px solid var(--rule); border-radius: 6px; background: var(--surface); }
.fact { padding: 12px 14px; display: grid; gap: 2px; min-width: 0; }
.fact + .fact { border-left: 1px solid var(--rule); }
.fact b { font-family: var(--f-display); font-stretch: 85%; font-size: 1.6rem; font-weight: 720; font-variant-numeric: tabular-nums; line-height: 1.1; }
.fact span { font-size: 0.82rem; color: var(--muted); }
@media (max-width: 720px) {
  .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .fact:nth-child(3) { border-left: 0; }
  .fact:nth-child(n+3) { border-top: 1px solid var(--rule); }
}

/* ---------- bench: board + phone ---------- */
.bench { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); gap: 18px; align-items: stretch; }
@media (max-width: 820px) { .bench { grid-template-columns: minmax(0, 1fr); } }
.board { background: var(--board); color: var(--board-ink); border: 1px solid var(--board-edge); border-radius: 10px; padding: 18px; display: grid; gap: 14px; min-width: 0;
  background-image: radial-gradient(circle at 12px 12px, var(--board-edge) 1.6px, transparent 2px), radial-gradient(circle at calc(100% - 12px) 12px, var(--board-edge) 1.6px, transparent 2px); background-repeat: no-repeat; }
.silk { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; font-family: var(--f-mono); font-size: 0.72rem; letter-spacing: 0.06em; text-transform: uppercase; opacity: 0.85; }
.seg-wrap { background: #050607; border-radius: 6px; padding: 14px 12px 10px; border: 1px solid var(--board-edge); overflow-x: auto; }
.seg-wrap svg { display: block; width: 100%; height: auto; min-width: 320px; }
.seg-cap { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 6px; font-family: var(--f-mono); font-size: 0.7rem; color: #8f9995; margin-top: 6px; }
.leds { display: grid; grid-template-columns: repeat(16, minmax(0, 1fr)); gap: 4px; }
.led { display: grid; gap: 3px; justify-items: center; font-family: var(--f-mono); font-size: 0.58rem; color: #8f9995; }
.led i { width: 10px; height: 14px; border-radius: 2px; background: var(--led-off); display: block; }
.led.on i { background: var(--led-on); box-shadow: 0 0 8px var(--led-on); }
.ledkey { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 0.74rem; color: #a7b0ac; }
.uartline { font-family: var(--f-mono); font-size: 0.76rem; background: #050607; border: 1px solid var(--board-edge); border-radius: 4px; padding: 8px 10px; color: #b6e3c9; overflow-x: auto; white-space: pre; }

.phone { background: var(--phone); color: var(--phone-ink); border: 1px solid var(--rule); border-radius: 28px; padding: 22px 20px 20px; display: grid; gap: 14px; align-content: start; min-width: 0; box-shadow: 0 1px 0 var(--rule); }
.phone-top { display: flex; justify-content: space-between; align-items: center; font-size: 0.8rem; color: var(--phone-muted); }
.phone-app { font-family: var(--f-display); font-weight: 650; font-stretch: 92%; font-size: 1.05rem; color: var(--phone-ink); }
.acct { display: grid; gap: 4px; border-top: 1px solid var(--rule); padding-top: 14px; }
.acct small { color: var(--phone-muted); font-size: 0.78rem; }
.code-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.phone-code { font-family: var(--f-mono); font-weight: 600; font-size: clamp(2rem, 5.2vw, 2.6rem); letter-spacing: 0.04em; font-variant-numeric: tabular-nums; color: var(--accent); }
.ring { width: 44px; height: 44px; flex: none; }
.ring circle { fill: none; stroke-width: 4; }
.ring .track { stroke: var(--rule); }
.ring .arc { stroke: var(--accent); stroke-linecap: round; transform: rotate(-90deg); transform-origin: 50% 50%; }
.ring text { fill: var(--phone-muted); font-family: var(--f-mono); font-size: 12px; }
.phone-note { font-size: 0.78rem; color: var(--phone-muted); }
.verdict { display: inline-flex; align-items: center; gap: 8px; padding: 6px 10px; border-radius: 999px; font-weight: 600; font-size: 0.84rem; width: fit-content; }
.verdict.ok { background: var(--good-soft); color: var(--good); }
.verdict.no { background: var(--bad); color: #fff; }
.verdict svg { width: 14px; height: 14px; }

.events { display: flex; flex-wrap: wrap; gap: 8px; }
.ev { font: inherit; font-size: 0.84rem; border: 1px solid var(--rule); background: var(--surface); color: var(--ink); border-radius: 6px; padding: 7px 11px; cursor: pointer; display: grid; text-align: left; gap: 1px; }
.ev small { font-family: var(--f-mono); font-size: 0.7rem; color: var(--muted); }
.ev[aria-pressed="true"] { border-color: var(--accent); background: var(--accent-soft); box-shadow: inset 0 0 0 1px var(--accent); }
.ev:focus-visible, button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.ev-row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between; }
.play { font: inherit; font-size: 0.84rem; border: 1px solid var(--accent); color: var(--accent); background: transparent; border-radius: 6px; padding: 7px 12px; cursor: pointer; }

/* ---------- flow ---------- */
.flow { list-style: none; margin: 0; padding: 0; display: grid; gap: 0; border-left: 2px solid var(--rule); }
.flow li { display: grid; grid-template-columns: 6.2rem minmax(0, 1fr); gap: 14px; padding: 8px 0 8px 16px; position: relative; }
.flow li::before { content: ""; position: absolute; left: -6px; top: 15px; width: 10px; height: 10px; border-radius: 50%; background: var(--bg); border: 2px solid var(--accent); }
.flow time { font-family: var(--f-mono); font-size: 0.8rem; color: var(--muted); font-variant-numeric: tabular-nums; padding-top: 2px; }
.flow b { font-weight: 600; }

/* ---------- tables ---------- */
.tbl-wrap { overflow-x: auto; border: 1px solid var(--rule); border-radius: 6px; background: var(--surface); }
table { border-collapse: collapse; width: 100%; font-size: 0.86rem; }
th, td { text-align: left; padding: 7px 12px; border-bottom: 1px solid var(--rule); vertical-align: top; }
th { font-family: var(--f-mono); font-size: 0.7rem; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); font-weight: 600; background: var(--surface); }
tr:last-child td { border-bottom: 0; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
td.val { font-family: var(--f-mono); font-size: 0.8rem; word-break: break-all; }
.chip { display: inline-flex; align-items: center; gap: 5px; font-weight: 600; font-size: 0.76rem; padding: 2px 8px; border-radius: 999px; white-space: nowrap; }
.chip.ok { background: var(--good-soft); color: var(--good); }
.chip.no { background: var(--bad); color: #fff; }
.chip svg { width: 11px; height: 11px; }
tr.total td { font-weight: 600; border-top: 2px solid var(--rule); }

/* ---------- charts ---------- */
.charts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
@media (max-width: 760px) { .charts { grid-template-columns: minmax(0, 1fr); } }
.card { background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: 16px; display: grid; gap: 12px; min-width: 0; }
.bars { display: grid; gap: 10px; }
.bar-row { display: grid; grid-template-columns: 8.6rem minmax(0, 1fr); gap: 10px; align-items: center; }
.bar-label { font-size: 0.82rem; line-height: 1.25; }
.bar-label small { display: block; color: var(--muted); font-size: 0.72rem; }
.bar-track { position: relative; height: 22px; display: flex; align-items: center; gap: 8px; }
.bar-fill { height: 16px; background: var(--bar); border-radius: 0 4px 4px 0; min-width: 3px; flex: none; }
.bar-val { font-family: var(--f-mono); font-size: 0.78rem; font-variant-numeric: tabular-nums; white-space: nowrap; }
.bar-row.hw .bar-label { font-weight: 600; }
.takeaway { font-size: 0.88rem; }
.wave-wrap { overflow-x: auto; }
.wave-wrap svg { display: block; width: 100%; min-width: 640px; height: auto; }
.wave text { font-family: var(--f-mono); font-size: 11px; fill: var(--muted); }
.wave .lane-name { fill: var(--ink); font-family: var(--f-body); font-size: 12px; }
.wave .grid { stroke: var(--rule); stroke-width: 1; }
.wave .phase { fill: var(--ink); font-family: var(--f-body); font-size: 12px; font-weight: 600; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 0.8rem; color: var(--muted); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i { width: 12px; height: 12px; border-radius: 2px; display: inline-block; }
.tip { position: fixed; z-index: 10; pointer-events: none; background: var(--ink); color: var(--bg); font-family: var(--f-mono); font-size: 0.74rem; padding: 6px 8px; border-radius: 4px; max-width: 260px; }

/* ---------- console ---------- */
.console { background: #0b0f0e; color: #cfe0d6; border-radius: 6px; border: 1px solid var(--rule); padding: 14px 16px; font-family: var(--f-mono); font-size: 0.76rem; line-height: 1.5; max-height: 30rem; overflow: auto; white-space: pre; }
.console .pass { color: #6fdc96; }
.console .tag { color: #7fb4ff; }
.console .cmd { color: #ffd479; }

.limits { display: grid; gap: 8px; padding-left: 18px; margin: 0; }
.limits li { max-width: 70ch; }
.files { display: grid; grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr)); gap: 10px; }
.file { border: 1px solid var(--rule); border-radius: 6px; padding: 10px 12px; background: var(--surface); display: grid; gap: 2px; min-width: 0; }
.file code { color: var(--accent); font-size: 0.8rem; }
.file span { font-size: 0.8rem; color: var(--muted); }
pre.cmds { margin: 0; background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: 12px 14px; overflow-x: auto; font-family: var(--f-mono); font-size: 0.8rem; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
</style>

<div class="page">
  <header class="head">
    <div class="partline">
      <span class="partno">otp_soc · XC7S50 · PicoRV32 RV32I</span>
      <span class="eyebrow">Make-a-thon Theme 1 · full-system RTL simulation</span>
    </div>
    <h1>OTP Token SoC</h1>
    <p class="lead">The fixed PicoRV32 runs our C firmware, our SHA-1/HMAC core does the hashing, the time comes from a DS3231 over our I2C master, and the code appears on the 7-segment pins. Every value below came out of a cycle-accurate Icarus Verilog run and was checked against Python's <code>hashlib</code>.</p>
    <div class="facts" id="facts"></div>
  </header>

  <section aria-labelledby="h-bench">
    <div class="sec-head">
      <h2 id="h-bench">Board and phone, side by side</h2>
      <p class="muted">The board shows what the simulated 7-segment pins displayed. The phone panel recomputes the same code in your browser with a separate JavaScript SHA-1, the way an authenticator app would. Pick an event.</p>
    </div>
    <div class="ev-row">
      <div class="events" id="events" role="group" aria-label="Simulation events"></div>
      <button class="play" id="play" type="button">Play all</button>
    </div>
    <div class="bench">
      <div class="board" aria-label="Simulated Boolean board">
        <div class="silk"><span>Boolean · Spartan-7 XC7S50</span><span>RealDigital</span></div>
        <div class="seg-wrap">
          <svg id="seg" viewBox="0 0 492 92" role="img" aria-label="7-segment display"></svg>
          <div class="seg-cap"><span id="seg-src">decoded from an[7:0] / seg[6:0]</span><span id="seg-t"></span></div>
        </div>
        <div class="leds" id="leds" aria-label="LEDs"></div>
        <div class="ledkey"><span>LD15–LD4 seconds left in the 30 s window</span><span>LD2 RTC answers</span><span>LD1 self-tests passed</span><span>LD0 running</span></div>
        <div class="uartline" id="uartline"></div>
      </div>
      <div class="phone" aria-label="Phone authenticator">
        <div class="phone-top"><span class="phone-app">Authenticator</span><span id="phone-mode"></span></div>
        <div class="acct">
          <small id="acct-name"></small>
          <div class="code-row">
            <span class="phone-code" id="phone-code">------</span>
            <svg class="ring" viewBox="0 0 44 44" id="ring" aria-hidden="true">
              <circle class="track" cx="22" cy="22" r="18"></circle>
              <circle class="arc" id="ring-arc" cx="22" cy="22" r="18" stroke-dasharray="113.1" stroke-dashoffset="0"></circle>
              <text x="22" y="26" text-anchor="middle" id="ring-text"></text>
            </svg>
          </div>
          <small id="acct-time"></small>
        </div>
        <div class="verdict ok" id="verdict"></div>
        <p class="phone-note">Phone side: SHA-1, HMAC and RFC 4226 truncation written in plain JavaScript on this page, sharing no code with the RTL or the firmware.</p>
      </div>
    </div>
  </section>

  <section aria-labelledby="h-flow">
    <div class="sec-head">
      <h2 id="h-flow">What the simulation ran</h2>
      <p class="muted">Times are simulated time on a 100 MHz clock, read from the testbench log.</p>
    </div>
    <ol class="flow" id="flow"></ol>
  </section>

  <section aria-labelledby="h-checks">
    <div class="sec-head">
      <h2 id="h-checks">Verification</h2>
      <p class="muted" id="checks-sum"></p>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>Check</th><th>Simulation output</th><th>Python reference</th><th>Result</th></tr></thead>
      <tbody id="checks"></tbody>
    </table></div>
  </section>

  <section aria-labelledby="h-cycles">
    <div class="sec-head">
      <h2 id="h-cycles">Where the cycles go</h2>
      <p class="muted">Measured on the simulated PicoRV32 with <code>rdcycle</code>; every hardware result was compared with the software result in the same run.</p>
    </div>
    <div class="charts">
      <div class="card"><h3>Cycles per OTP code (one HMAC-SHA-1)</h3><div class="bars" id="bars-code"></div><p class="takeaway" id="take-code"></p></div>
      <div class="card"><h3>Cycles per SHA-1 block</h3><div class="bars" id="bars-block"></div><p class="takeaway" id="take-block"></p></div>
    </div>
    <div class="card">
      <h3>One hardware block on the bus, cycle by cycle</h3>
      <p class="takeaway" id="wave-take"></p>
      <div class="legend" id="wave-legend"></div>
      <div class="wave-wrap"><svg class="wave" id="wave" viewBox="0 0 1000 250" role="img" aria-label="Bus activity while hashing one block"></svg></div>
      <p class="muted" style="font-size:0.8rem">From the waveform of the first hardware block (SHA-1 of "abc"). Hover a mark for its cycle and address.</p>
    </div>
  </section>

  <section aria-labelledby="h-res">
    <div class="sec-head">
      <h2 id="h-res">Resource estimate</h2>
      <p class="muted">Yosys <code>synth_xilinx -family xc7</code>, not Vivado: use these to size the design, and take the real numbers and timing (WNS, Fmax) from Vivado on Day 3.</p>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>Block</th><th>Role</th><th class="num">LUTs</th><th class="num">Flip-flops</th><th class="num">CARRY4</th><th class="num">BRAM36</th></tr></thead>
      <tbody id="synth"></tbody>
    </table></div>
  </section>

  <section aria-labelledby="h-console">
    <div class="sec-head">
      <h2 id="h-console">UART console</h2>
      <p class="muted">Decoded by the testbench from the real TX waveform. Lines after <code>UART&gt;</code> were typed back over RX by the testbench, playing the laptop.</p>
    </div>
    <div class="console" id="console" tabindex="0"></div>
  </section>

  <section aria-labelledby="h-limits">
    <div class="sec-head"><h2 id="h-limits">What this run does not prove yet</h2></div>
    <ul class="limits">
      <li>The bus here is PicoRV32's native interface with a simple decoder, like the kit's <code>soc_syn.v</code>. On the organizers' AXI → AHB → APB platform the same blocks need bus wrappers; the firmware does not change.</li>
      <li>Simulated time is compressed to keep the run short: the UART runs at 1 Mbaud, the 7-segment scans fast, and one RTC second lasts 1 ms (firmware built with <code>TICK_CYCLES=100000</code>). For the board use divider 868 (115200 baud), a 1 kHz scan and <code>make TICK_CYCLES=100000000</code>.</li>
      <li>The DS3231 is a behavioural model. The real module still needs pull-ups, 3.3 V, UTC time and the right pins in the XDC.</li>
      <li>No timing yet: WNS and Fmax come from Vivado. The SHA-1 round adds five 32-bit numbers in one cycle; if 100 MHz fails, pre-add <code>e + K + W</code> or run at 50 MHz.</li>
      <li>WiFi is not included. It stays an optional stretch that needs organizer approval.</li>
    </ul>
  </section>

  <section aria-labelledby="h-files">
    <div class="sec-head">
      <h2 id="h-files">Files in the bundle</h2>
      <p class="muted">The zip sent with this page holds everything needed to rerun it.</p>
    </div>
    <div class="files">
      <div class="file"><code>rtl/sha1_core.v</code><span>SHA-1 engine, one round per clock, HMAC midstates</span></div>
      <div class="file"><code>rtl/sha1_mmio.v</code><span>Register wrapper at 0x3000_0000</span></div>
      <div class="file"><code>rtl/i2c_master.v</code><span>Byte-level I2C master, open drain, clock stretching</span></div>
      <div class="file"><code>rtl/uart.v</code><span>TX (kit-compatible) + RX for provisioning</span></div>
      <div class="file"><code>rtl/gpio7seg.v</code><span>LEDs, switches, debounced buttons, 7-segment scan</span></div>
      <div class="file"><code>rtl/otp_soc.v</code><span>PicoRV32 (fixed) + 16 KB RAM + decoder</span></div>
      <div class="file"><code>fw/</code><span>start.S, link.ld, drivers, SHA-1/HMAC/HOTP, main</span></div>
      <div class="file"><code>tb/</code><span>Unit tests, DS3231 model, full-system testbench</span></div>
      <div class="file"><code>scripts/</code><span>makehex, golden check, waveform extract, this page</span></div>
    </div>
    <pre class="cmds">make sim      # unit tests + firmware + full-system run (about 2 minutes)
make check    # compare every output with Python hashlib/hmac</pre>
  </section>
</div>
<div class="tip" id="tip" hidden></div>

<script id="data" type="application/json">__DATA__</script>
<script>
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("data").textContent);
  var R = D.res, W = D.wave;
  var $ = function (id) { return document.getElementById(id); };
  var fmt = function (n) { return Number(n).toLocaleString("en-US"); };
  var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); };
  var CHECK = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var CROSS = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';

  /* ---------- independent SHA-1 / HMAC / HOTP (the "phone") ---------- */
  function sha1(bytes) {
    var ml = bytes.length, total = ((ml + 9 + 63) >> 6) << 6;
    var buf = new Uint8Array(total); buf.set(bytes); buf[ml] = 0x80;
    var dv = new DataView(buf.buffer), bits = ml * 8;
    dv.setUint32(total - 4, bits >>> 0); dv.setUint32(total - 8, Math.floor(bits / 4294967296));
    var h0 = 0x67452301, h1 = 0xEFCDAB89, h2 = 0x98BADCFE, h3 = 0x10325476, h4 = 0xC3D2E1F0;
    var w = new Uint32Array(80);
    for (var off = 0; off < total; off += 64) {
      for (var i = 0; i < 16; i++) w[i] = dv.getUint32(off + 4 * i);
      for (i = 16; i < 80; i++) { var x = w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16]; w[i] = (x << 1) | (x >>> 31); }
      var a = h0, b = h1, c = h2, d = h3, e = h4;
      for (var t = 0; t < 80; t++) {
        var f, k;
        if (t < 20) { f = (b & c) | (~b & d); k = 0x5A827999; }
        else if (t < 40) { f = b ^ c ^ d; k = 0x6ED9EBA1; }
        else if (t < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8F1BBCDC; }
        else { f = b ^ c ^ d; k = 0xCA62C1D6; }
        var tmp = (((a << 5) | (a >>> 27)) + f + e + k + w[t]) >>> 0;
        e = d; d = c; c = ((b << 30) | (b >>> 2)) >>> 0; b = a; a = tmp;
      }
      h0 = (h0 + a) >>> 0; h1 = (h1 + b) >>> 0; h2 = (h2 + c) >>> 0; h3 = (h3 + d) >>> 0; h4 = (h4 + e) >>> 0;
    }
    var out = new Uint8Array(20), ov = new DataView(out.buffer);
    [h0, h1, h2, h3, h4].forEach(function (v, j) { ov.setUint32(4 * j, v); });
    return out;
  }
  function hmac(key, msg) {
    if (key.length > 64) key = sha1(key);
    var ip = new Uint8Array(64 + msg.length), op = new Uint8Array(84);
    for (var i = 0; i < 64; i++) { var kb = i < key.length ? key[i] : 0; ip[i] = kb ^ 0x36; op[i] = kb ^ 0x5c; }
    ip.set(msg, 64); op.set(sha1(ip), 64);
    return sha1(op);
  }
  function hotp(key, counter) {
    var m = new Uint8Array(8), dv = new DataView(m.buffer);
    dv.setUint32(0, Math.floor(counter / 4294967296)); dv.setUint32(4, counter >>> 0);
    var hs = hmac(key, m), off = hs[19] & 15;
    var p = ((hs[off] & 0x7f) << 24) | (hs[off + 1] << 16) | (hs[off + 2] << 8) | hs[off + 3];
    return String(p % 1000000).padStart(6, "0");
  }
  var enc = function (s) { return new TextEncoder().encode(s); };
  var phoneOK = hotp(enc("12345678901234567890"), 0) === "755224" && hotp(enc("12345678901234567890"), 1) === "287082";

  /* ---------- facts ---------- */
  var B = R.bench, nPass = R.checks.filter(function (c) { return c.pass; }).length;
  var facts = [
    [nPass + " / " + R.checks.length, "checks pass against Python"],
    [String(B.block_core), "cycles per SHA-1 block in the core"],
    [(B.code_sw_cached / B.code_hw).toFixed(1) + "×", "faster per code than software"],
    [R.sim_ms.toFixed(1) + " ms", fmt(R.sim_cycles) + " cycles simulated"]
  ];
  $("facts").innerHTML = facts.map(function (f) { return '<div class="fact"><b>' + f[0] + "</b><span>" + f[1] + "</span></div>"; }).join("");

  /* ---------- 7-segment ---------- */
  var SEGS = { a: "8,2 40,2 36,8 12,8", b: "42,4 46,10 44,38 40,40 36,36 38,10", c: "40,46 44,48 42,76 36,82 34,78 36,50",
    d: "6,84 34,84 38,88 4,88", e: "2,48 6,46 8,50 6,78 0,82 0,76", f: "4,10 10,8 8,36 4,40 2,38", g: "8,42 36,42 38,45 34,48 10,48 6,45" };
  var DIGIT = { "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg", " ": "" };
  function drawSeg(text) {
    var svg = "";
    for (var i = 0; i < 8; i++) {
      var ch = text.charAt(i) || " ", on = DIGIT[ch] || "", x = 12 + i * 60;
      svg += '<g transform="translate(' + x + ',2) skewX(-6)">';
      for (var s in SEGS) svg += '<polygon points="' + SEGS[s] + '" fill="' + (on.indexOf(s) >= 0 ? "var(--seg-on)" : "var(--seg-off)") + '"/>';
      svg += '<circle cx="50" cy="86" r="3" fill="var(--seg-off)"/></g>';
    }
    $("seg").innerHTML = svg;
  }
  // LED state at a given simulated time, from the testbench's LED log (bits[0] = LD15)
  function ledsAt(tms) {
    var bits = "0000000000000000";
    (R.leds || []).forEach(function (l) { if (l.t_ms <= tms) bits = l.bits; });
    return bits;
  }
  function drawLeds(bits) {
    $("leds").innerHTML = Array.from({length: 16}, function (_, i) {
      return '<div class="led' + (bits.charAt(i) === "1" ? " on" : "") + '"><i></i>' + (15 - i) + "</div>";
    }).join("");
  }

  /* ---------- events ---------- */
  var events = R.events.map(function (e, i) {
    var seg = R.seven_segment[i] || {};
    var title;
    if (e.source === "RTC at boot" || e.source === "PIN unlock") title = e.source;
    else if (e.source === "RTC rollover") title = "RTC rollover";
    else if (e.kind === "HOTP") title = "UART H" + e.counter;
    else if (e.key === "12345678901234567890") title = "UART T" + e.unix;
    else title = "New key, T" + e.unix;
    var sub = e.kind === "HOTP" ? "counter " + e.counter : "Unix " + e.unix;
    return { e: e, seg: seg, title: title, sub: sub };
  });
  $("events").innerHTML = events.map(function (v, i) {
    return '<button class="ev" type="button" id="ev' + i + '" aria-pressed="false" data-i="' + i + '">' + esc(v.title) + "<small>" + esc(v.sub) + "</small></button>";
  }).join("");

  function utc(unix) { return new Date(unix * 1000).toISOString().replace("T", " ").replace(".000Z", " UTC"); }
  var current = 0;
  function show(i) {
    current = i;
    var v = events[i], e = v.e;
    for (var j = 0; j < events.length; j++) $("ev" + j).setAttribute("aria-pressed", j === i ? "true" : "false");
    var boardCode = (v.seg.text || "").trim();
    drawSeg(v.seg.text || "        ");
    drawLeds(ledsAt(v.seg.t_ms != null ? v.seg.t_ms + 0.4 : 0));
    $("seg-t").textContent = "t = " + (v.seg.t_ms != null ? v.seg.t_ms.toFixed(3) : "?") + " ms";
    var line = e.kind === "HOTP" ? "[HOTP] counter " + e.counter + "  code " + e.code + "  (" + e.source + ")"
                                 : "[TOTP] unix " + e.unix + "  T=" + Math.floor(e.unix / 30) + "  code " + e.code + "  (" + e.source + ")";
    $("uartline").textContent = "UART  " + line;
    var key = enc(e.key), phone;
    if (e.kind === "HOTP") {
      phone = hotp(key, e.counter);
      $("phone-mode").textContent = "counter-based";
      $("acct-time").textContent = "Counter " + e.counter;
      $("ring").style.visibility = "hidden";
    } else {
      phone = hotp(key, Math.floor(e.unix / 30));
      var left = 30 - (e.unix % 30);
      $("phone-mode").textContent = "time-based, 30 s";
      $("acct-time").textContent = utc(e.unix) + " · " + left + " s left in this window";
      $("ring").style.visibility = "visible";
      $("ring-arc").setAttribute("stroke-dashoffset", String(113.1 * (1 - left / 30)));
      $("ring-text").textContent = left;
    }
    $("acct-name").textContent = e.key === "12345678901234567890" ? "RFC test key · 12345678901234567890" : "New key · " + e.key;
    $("phone-code").textContent = phone.slice(0, 3) + " " + phone.slice(3);
    var match = phoneOK && phone === boardCode;
    var vd = $("verdict");
    vd.className = "verdict " + (match ? "ok" : "no");
    vd.innerHTML = (match ? CHECK + "Board and phone match" : CROSS + "Mismatch: board " + esc(boardCode) + ", phone " + esc(phone));
  }
  $("events").addEventListener("click", function (ev) {
    var b = ev.target.closest(".ev"); if (!b) return;
    stopPlay(); show(Number(b.getAttribute("data-i")));
  });
  var timer = null;
  function stopPlay() { if (timer) { clearInterval(timer); timer = null; $("play").textContent = "Play all"; } }
  $("play").addEventListener("click", function () {
    if (timer) { stopPlay(); return; }
    $("play").textContent = "Stop";
    show((current + 1) % events.length);
    timer = setInterval(function () { show((current + 1) % events.length); }, 2200);
  });
  show(0);

  /* ---------- flow ---------- */
  var segs = R.seven_segment, seg0 = segs[0], seg1 = segs[1], segL = segs[segs.length - 1];
  var i2c0 = (R.i2c_starts && R.i2c_starts.length) ? R.i2c_starts[0] : null;
  var flow = [
    ["0.007 ms", "<b>Boot.</b> PicoRV32 fetches <code>start.S</code> from the preloaded 16 KB RAM, sets the stack, clears .bss and calls <code>main</code>. LD0 lights."],
    ["0 – 23 ms", "<b>Self-tests and benchmark.</b> SHA-1 (FIPS 180, one and two blocks), HMAC (RFC 2202) and HOTP counters 0–9 (RFC 4226) through the core; software and hardware compared; cycles measured. LD1 lights."],
    [(i2c0 ? i2c0.toFixed(1) : "23") + " ms", "<b>RTC over I2C.</b> Our I2C master reads the time and temperature from the DS3231 at about 400 kHz: " + (R.rtc ? esc(R.rtc.datetime) + " UTC, " + R.rtc.temp_c + " °C" : "") +
      ". Firmware converts the calendar to Unix time " + (R.rtc ? fmt(R.rtc.unix) : "") + ". LD2 lights."],
    [seg0.t_ms.toFixed(1) + " ms", "<b>First code on the display.</b> TOTP <code>" + seg0.text.trim() + "</code> for that instant (the RFC 6238 value for its 30 s window). The LED bar starts counting down the seconds left."],
    [seg1.t_ms.toFixed(1) + " ms", "<b>Automatic rollover.</b> The RTC model runs at 1 ms per simulated second. The firmware re-reads it every tick; when the clock reaches 23:32:00 the window changes and <code>" + seg1.text.trim() + "</code> replaces the old code with no input from anyone."],
    [segs[2].t_ms.toFixed(1) + " – " + segL.t_ms.toFixed(1) + " ms", "<b>Laptop commands over UART RX.</b> Three RFC test times, one HOTP counter, then a new 19-byte key: the core recomputes its midstates and the next code changes. The clock keeps being re-read between commands."],
    [R.sim_ms.toFixed(1) + " ms", "<b>Done.</b> Firmware writes 0x2000_0000 and the testbench stops, as in the kit."]
  ];
  $("flow").innerHTML = flow.map(function (f) { return "<li><time>" + f[0] + "</time><div>" + f[1] + "</div></li>"; }).join("");

  /* ---------- checks ---------- */
  $("checks-sum").textContent = nPass + " of " + R.checks.length + " outputs match an independent Python computation (hashlib, hmac, datetime). The firmware's own PASS lines are not counted here.";
  $("checks").innerHTML = R.checks.map(function (c) {
    var got = Array.isArray(c.got) ? c.got.join(" · ") : c.got, exp = Array.isArray(c.expected) ? c.expected.join(" · ") : c.expected;
    return "<tr><td>" + esc(c.name) + '</td><td class="val">' + esc(got) + '</td><td class="val">' + esc(exp) + "</td><td>" +
      (c.pass ? '<span class="chip ok">' + CHECK + "Pass</span>" : '<span class="chip no">' + CROSS + "Fail</span>") + "</td></tr>";
  }).join("");

  /* ---------- tooltip ---------- */
  var tip = $("tip");
  function showTip(evt, html) { tip.innerHTML = html; tip.hidden = false; var x = evt.clientX + 14, y = evt.clientY + 14;
    var w = tip.offsetWidth, h = tip.offsetHeight; if (x + w > innerWidth - 8) x = evt.clientX - w - 14; if (y + h > innerHeight - 8) y = evt.clientY - h - 14;
    tip.style.left = x + "px"; tip.style.top = y + "px"; }
  function hideTip() { tip.hidden = true; }

  /* ---------- bar charts (one scale per chart, zero-based) ---------- */
  function bars(el, rows) {
    var max = Math.max.apply(null, rows.map(function (r) { return r.v; }));
    $(el).innerHTML = rows.map(function (r, i) {
      return '<div class="bar-row' + (r.hw ? " hw" : "") + '"><div class="bar-label">' + r.label + "<small>" + r.sub + '</small></div>' +
        '<div class="bar-track" data-i="' + i + '"><div class="bar-fill" style="width:calc((100% - 5.5rem) * ' + (r.v / max).toFixed(4) + ')"></div><span class="bar-val">' + fmt(r.v) + "</span></div></div>";
    }).join("");
    $(el).querySelectorAll(".bar-track").forEach(function (t) {
      var r = rows[Number(t.getAttribute("data-i"))];
      t.addEventListener("mousemove", function (e) { showTip(e, r.label + ": " + fmt(r.v) + " cycles<br>" + r.sub); });
      t.addEventListener("mouseleave", hideTip);
    });
  }
  bars("bars-code", [
    { label: "Software, textbook", sub: "4 SHA-1 blocks in C", v: B.code_sw_naive },
    { label: "Software, cached key", sub: "2 blocks in C (midstates)", v: B.code_sw_cached },
    { label: "Our core", sub: "2 blocks in hardware", v: B.code_hw, hw: true }
  ]);
  $("take-code").textContent = "The core makes a code " + (B.code_sw_cached / B.code_hw).toFixed(1) + "× faster than the best software version and " +
    (B.code_sw_naive / B.code_hw).toFixed(1) + "× faster than textbook HMAC. Keeping the key midstates halves the work in both.";
  bars("bars-block", [
    { label: "Software", sub: "C on PicoRV32, RV32I", v: B.block_sw },
    { label: "Hardware, end to end", sub: "16 writes + run + 5 reads", v: B.block_hw, hw: true },
    { label: "Hardware, core only", sub: "CYCLES register", v: B.block_core, hw: true }
  ]);
  $("take-block").textContent = "The core needs " + B.block_core + " cycles per block (" + (B.block_sw / B.block_core).toFixed(0) + "× fewer than software), but moving data over the bus brings the real figure to " +
    fmt(B.block_hw) + " (" + (B.block_sw / B.block_hw).toFixed(1) + "×).";

  /* ---------- waveform lanes ---------- */
  (function () {
    var tx = W.transactions, len = W.end - W.start;
    var lanes = [
      { key: "fetch", name: "Instruction fetch", color: "var(--s0)", test: function (k) { return k === "fetch"; } },
      { key: "ram", name: "RAM data", color: "var(--s3)", test: function (k) { return k === "ram_load" || k === "ram_store"; } },
      { key: "wr", name: "SHA register writes", color: "var(--s1)", test: function (k) { return k === "sha_msg" || k === "sha_ctrl"; } },
      { key: "rd", name: "SHA register reads", color: "var(--s2)", test: function (k) { return k === "sha_status" || k === "sha_digest"; } }
    ];
    var L = 150, Rr = 985, top = 46, laneH = 30, x = function (c) { return L + (Rr - L) * c / len; };
    var kindName = { fetch: "instruction fetch", ram_load: "RAM load", ram_store: "RAM store", sha_msg: "SHA MSG write", sha_ctrl: "SHA CTRL write (INIT / START)",
      sha_status: "SHA STATUS poll", sha_digest: "SHA DIGEST read" };
    var msg = tx.filter(function (t) { return t.kind === "sha_msg"; }), ctrl = tx.filter(function (t) { return t.kind === "sha_ctrl"; });
    var dig = tx.filter(function (t) { return t.kind === "sha_digest"; });
    var b0 = W.busy[0], b1 = W.busy[1] + 1;
    var loadStart = ctrl[0].cycle, loadEnd = ctrl[ctrl.length - 1].cycle, readEnd = dig[dig.length - 1].cycle;
    var svg = "";
    for (var c = 0; c <= len; c += 100) {
      svg += '<line class="grid" x1="' + x(c) + '" x2="' + x(c) + '" y1="' + (top - 6) + '" y2="' + (top + laneH * 5) + '"/>' +
             '<text x="' + x(c) + '" y="' + (top + laneH * 5 + 16) + '" text-anchor="middle">' + c + "</text>";
    }
    svg += '<text x="' + Rr + '" y="' + (top + laneH * 5 + 32) + '" text-anchor="end">cycles from the first SHA register access</text>';
    // phase brackets
    function bracket(a, b, label, sub) {
      var xa = x(a), xb = x(b), xm = (xa + xb) / 2;
      return '<path d="M' + xa + "," + (top - 10) + "v-6H" + xb + "v6" + '" fill="none" stroke="var(--muted)" stroke-width="1"/>' +
             '<text class="phase" x="' + xm + '" y="' + (top - 22) + '" text-anchor="middle">' + label + "</text>" +
             '<text x="' + xm + '" y="' + (top - 34) + '" text-anchor="middle" style="font-size:10.5px">' + sub + "</text>";
    }
    svg += bracket(loadStart, loadEnd, (loadEnd - loadStart) + " cycles", "load 16 words + START");
    svg += bracket(b0, b1, B.block_core + " cycles", "core computes");
    svg += bracket(b1, readEnd, (readEnd - b1) + " cycles", "poll + read digest");
    lanes.forEach(function (ln, li) {
      var y = top + li * laneH;
      svg += '<text class="lane-name" x="0" y="' + (y + 19) + '">' + ln.name + "</text>";
      svg += '<line class="grid" x1="' + L + '" x2="' + Rr + '" y1="' + (y + laneH - 2) + '" y2="' + (y + laneH - 2) + '"/>';
      tx.forEach(function (t, ti) {
        if (!ln.test(t.kind)) return;
        svg += '<rect x="' + (x(t.cycle) - 1.2) + '" y="' + (y + 6) + '" width="2.4" height="' + (laneH - 12) + '" rx="1" fill="' + ln.color + '" data-t="' + ti + '"/>';
      });
    });
    var yb = top + 4 * laneH;
    svg += '<text class="lane-name" x="0" y="' + (yb + 19) + '">SHA-1 core busy</text>';
    svg += '<rect x="' + x(b0) + '" y="' + (yb + 6) + '" width="' + (x(b1) - x(b0)) + '" height="' + (laneH - 12) + '" rx="3" fill="var(--accent)"/>';
    svg += '<text x="' + (x(b1) + 6) + '" y="' + (yb + 19) + '">80 rounds, one per clock</text>';
    $("wave").setAttribute("viewBox", "0 0 1000 " + (top + laneH * 5 + 40));
    $("wave").innerHTML = svg;
    $("wave-legend").innerHTML = lanes.map(function (ln) {
      var n = tx.filter(function (t) { return ln.test(t.kind); }).length;
      return '<span><i style="background:' + ln.color + '"></i>' + ln.name + " (" + n + ")</span>";
    }).join("") + '<span><i style="background:var(--accent)"></i>Core busy</span>';
    $("wave-take").textContent = "Writing the 16 message words took " + (loadEnd - loadStart) + " cycles, the core computed for " + B.block_core +
      ", and polling plus reading the 5 digest words took " + (readEnd - b1) + ". The CPU moving data costs several times the hashing itself, which is why we keep the HMAC key states inside the core.";
    $("wave").addEventListener("mousemove", function (e) {
      var r = e.target.closest("rect[data-t]"); if (!r) { hideTip(); return; }
      var t = tx[Number(r.getAttribute("data-t"))];
      showTip(e, "cycle " + t.cycle + "<br>" + kindName[t.kind] + "<br>0x" + t.addr);
    });
    $("wave").addEventListener("mouseleave", hideTip);
  })();

  /* ---------- synthesis table ---------- */
  (function () {
    var rows = D.synth.map(function (s) {
      return "<tr><td>" + esc(s.name) + '</td><td class="muted">' + esc(s.role) + '</td><td class="num">' + fmt(s.lut) + '</td><td class="num">' + fmt(s.ff) +
        '</td><td class="num">' + fmt(s.carry) + '</td><td class="num">' + (s.bram36 + s.bram18 / 2) + "</td></tr>";
    });
    if (D.total) {
      var t = D.total, pct = function (v, of) { return " <span class=\"muted\">(" + (100 * v / of).toFixed(1) + "%)</span>"; };
      rows.push('<tr class="total"><td>Whole SoC</td><td class="muted">incl. PicoRV32 and 16 KB RAM</td><td class="num">' + fmt(t.lut) + pct(t.lut, 32600) +
        '</td><td class="num">' + fmt(t.ff) + pct(t.ff, 65200) + '</td><td class="num">' + fmt(t.carry) + '</td><td class="num">' + (t.bram36 + t.bram18 / 2) + pct(t.bram36 + t.bram18 / 2, 75) + "</td></tr>");
    }
    $("synth").innerHTML = rows.join("");
  })();

  /* ---------- console ---------- */
  $("console").innerHTML = esc(R.uart_log.replace(/^\n+/, ""))
    .replace(/\bPASS\b/g, '<span class="pass">PASS</span>')
    .replace(/^(\[[A-Z]+\])/gm, '<span class="tag">$1</span>')
    .replace(/^(UART&gt; )(.+)$/gm, '$1<span class="cmd">$2</span>');
})();
</script>
"""

if __name__ == "__main__":
    main()
