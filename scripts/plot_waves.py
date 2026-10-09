#!/usr/bin/env python3
"""plot_waves.py -- IEEE-style waveform figures from the simulation VCDs.

Reads build/tb_crypto_path.vcd and build/tb_trng.vcd (run the testbenches first) and
writes docs/figures/sim_*.png (300 dpi) and .pdf (vector) at IEEE double-column width.
usage: python3 scripts/plot_waves.py
"""
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.linewidth": 0.6})
INK, GRID, ACC, BLUE = "#1a1a1a", "#d0d4da", "#c0560a", "#1f5fa8"
OUT = Path("docs/figures")


def load_vcd(path, wanted):
    """Return {name: [(t_ns, value_int_or_None), ...]} for the wanted full names."""
    ids, sigs, scope = {}, {}, []
    t = 0
    with open(path) as f:
        for line in f:
            if line.startswith("$scope"):
                scope.append(line.split()[2])
            elif line.startswith("$upscope"):
                scope.pop()
            elif line.startswith("$var"):
                p = line.split()
                name = ".".join(scope + [p[4]])
                if name in wanted:
                    ids.setdefault(p[3], []).append(name)
                    sigs[name] = []
            elif line.startswith("$enddefinitions"):
                break
        for line in f:
            c = line[0]
            if c == "#":
                t = int(line[1:]) / 1000.0           # ps -> ns
            elif c in "01xz":
                i = line[1:].strip()
                if i in ids:
                    v = None if c in "xz" else int(c)
                    for n in ids[i]:
                        sigs[n].append((t, v))
            elif c == "b":
                val, i = line[1:].split()
                if i in ids:
                    v = None if re.search("[xz]", val) else int(val, 2)
                    for n in ids[i]:
                        sigs[n].append((t, v))
    return sigs


def value_at(ch, t):
    v = None
    for tt, vv in ch:
        if tt > t:
            break
        v = vv
    return v


def segs(ch, t0, t1):
    """[(start, end, value)] covering [t0, t1]."""
    out, cur = [], value_at(ch, t0)
    start = t0
    for tt, vv in ch:
        if tt <= t0:
            continue
        if tt >= t1:
            break
        if vv != cur:
            out.append((start, tt, cur))
            start, cur = tt, vv
    out.append((start, t1, cur))
    return out


def draw(ax, rows, sigs, t0, t1, title, notes=()):
    """rows: (label, signal, kind, extra); kind = bit | bus | ramp | phase."""
    n = len(rows)
    ax.set_xlim(t0 / 1000, t1 / 1000)
    ax.set_ylim(n, -0.4)
    ax.set_yticks([i + 0.5 for i in range(n)])
    ax.set_yticklabels([r[0] for r in rows])
    ax.tick_params(axis="y", length=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.set_xlabel("time (µs)")
    ax.set_title(title, fontsize=9, loc="left", fontweight="bold", pad=16 if notes else 6)
    for i, (label, name, kind, extra) in enumerate(rows):
        y0, y1 = i + 0.8, i + 0.2
        ax.axhline(i + 0.95, color=GRID, lw=0.4, zorder=0)
        color = extra.get("color", INK) if extra else INK
        ch = sigs[name]
        if kind == "bit":
            xs, ys = [], []
            for a, b, v in segs(ch, t0, t1):
                y = y1 if v == 1 else y0
                xs += [a / 1000, b / 1000]
                ys += [y, y]
            ax.plot(xs, ys, color=color, lw=0.9, drawstyle="default")
            # fill high periods lightly for readability
            for a, b, v in segs(ch, t0, t1):
                if v == 1:
                    ax.fill_between([a / 1000, b / 1000], y1, y0, color=color, alpha=0.12, lw=0)
            if extra and extra.get("labels"):
                lab = sigs[extra["labels"]]
                for a, b, v in segs(ch, t0, t1):
                    if v == 1:
                        lv = value_at(lab, a)
                        ax.text((a + b) / 2000, y1 - 0.08, str(lv), ha="center", va="bottom", fontsize=7,
                                color=color, family="DejaVu Sans Mono", fontweight="bold")
        elif kind == "ramp":
            vmax = extra.get("max", 1)
            xs, ys = [], []
            for a, b, v in segs(ch, t0, t1):
                y = y0 - (y0 - y1) * ((v or 0) / vmax)
                xs += [a / 1000, b / 1000]
                ys += [y, y]
            ax.plot(xs, ys, color=color, lw=0.9)
            if extra.get("label_max"):
                ax.text(t1 / 1000, y1, f" {extra['label_max']}", va="center", ha="left", fontsize=7, color=color,
                        clip_on=False)
        else:  # bus / phase: hexagon bands with value labels
            fmt = extra.get("fmt", lambda v: f"{v:x}") if extra else (lambda v: f"{v:x}")
            minw = extra.get("minw", 0.04) if extra else 0.04
            span = (t1 - t0)
            for a, b, v in segs(ch, t0, t1):
                if v is None:
                    continue
                if extra and extra.get("hide") is not None and v == extra["hide"]:
                    ax.plot([a / 1000, b / 1000], [(y0 + y1) / 2] * 2, color=GRID, lw=0.9)
                    continue
                d = min(0.06 * span, (b - a) / 3) / 1000
                xa, xb = a / 1000, b / 1000
                ym = (y0 + y1) / 2
                poly = [(xa, ym), (xa + d, y1), (xb - d, y1), (xb, ym), (xb - d, y0), (xa + d, y0)]
                ax.add_patch(plt.Polygon(poly, closed=True, fc=extra.get("fc", "#eef2f7") if extra else "#eef2f7",
                                         ec=color, lw=0.6))
                if (b - a) / span > minw:
                    ax.text((xa + xb) / 2, ym, fmt(v), ha="center", va="center", fontsize=6.6, color=INK,
                            family="DejaVu Sans Mono")
    for x, txt, ha in notes:
        ax.axvline(x / 1000, color=ACC, lw=0.6, ls="--")
        ax.text(x / 1000, -0.42, txt, color=ACC, fontsize=7, ha=ha, va="bottom", clip_on=False)


def first_time(ch, value, after=0.0):
    for t, v in ch:
        if t >= after and v == value:
            return t
    return None


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)
    print("wrote", OUT / f"{name}.png")


# ------------------------------------------------------------------ crypto path
P = "tb_crypto_path."
TR, SH, CO = P + "trng_u.", P + "sha_u.", P + "sha_u.core."
want = {P + "phase", P + "wipe_in",
        TR + "raw_valid", TR + "raw_bit", TR + "out_valid", TR + "out_bit", TR + "nbits", TR + "rdy",
        TR + "data_out", TR + "en", TR + "win_valid",
        SH + "dstate", SH + "key_loaded", SH + "secret", SH + "cmd_load_i", SH + "cmd_load_o",
        SH + "cmd_save_i", SH + "cmd_save_o", SH + "msg_we", SH + "cmd_start", SH + "cmd_wipe",
        CO + "busy", CO + "done", CO + "t", P + "sel_s", P + "addr", P + "wstrb"}
S = load_vcd("build/tb_crypto_path.vcd", want)

# (a) TRNG: raw sampling, von Neumann pairing, word assembly (zoom on the first word)
t_en = first_time(S[TR + "en"], 1)
t_rdy = first_time(S[TR + "rdy"], 1, t_en)
t_rdy2 = first_time(S[TR + "rdy"], 1, t_rdy + 100)
fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.16, 4.6), gridspec_kw={"height_ratios": [1, 1], "hspace": 0.75})
z0 = t_en + 2000
draw(a1, [("raw_valid", TR + "raw_valid", "bit", None),
          ("raw_bit", TR + "raw_bit", "bit", None),
          ("vn_out_valid (bit)", TR + "out_valid", "bit", {"color": BLUE, "labels": TR + "out_bit"}),
          ("nbits[5:0]", TR + "nbits", "bus", {"fmt": lambda v: str(v), "minw": 0.02})],
     S, z0, z0 + 3200, "(a) Raw sampling every 16 clocks and von Neumann pairing (01→0, 10→1, 00/11 dropped)")
draw(a2, [("en", TR + "en", "bit", None),
          ("nbits[5:0]", TR + "nbits", "ramp", {"max": 31, "label_max": "31"}),
          ("READY", TR + "rdy", "bit", {"color": ACC}),
          ("DATA[31:0]", TR + "data_out", "bus", {"fmt": lambda v: f"{v:08x}", "minw": 0.12, "hide": 0}),
          ("WIN_VALID", TR + "win_valid", "bit", None)],
     S, t_en - 1000, t_rdy2 + 30000,
     "(b) 32 corrected bits per word; READY until the CPU reads DATA; health window valid after 1,024 raw bits")
save(fig, "sim_trng_word")

# (c) key vault DERIVE
ph = S[P + "phase"]
t3 = first_time(ph, 3)
t4 = first_time(ph, 4)
names = {0: "IDLE", 1: "FILL", 2: "INIT", 3: "START", 4: "WAIT", 5: "WAIT", 6: "SAVE", 7: "CLEAR"}
t_derive = first_time(S[SH + "dstate"], 1, t3)
fig, ax = plt.subplots(figsize=(7.16, 2.8))
draw(ax, [("dstate", SH + "dstate", "bus", {"fmt": lambda v: names[v], "minw": 0.035, "hide": 0}),
          ("msg_we", SH + "msg_we", "bit", None),
          ("core busy", CO + "busy", "bit", {"color": BLUE}),
          ("round t", CO + "t", "ramp", {"max": 79, "label_max": "79"}),
          ("save_i", SH + "cmd_save_i", "bit", {"color": ACC}),
          ("save_o", SH + "cmd_save_o", "bit", {"color": ACC}),
          ("KEY_LOADED", SH + "key_loaded", "bit", {"color": ACC}),
          ("SECRET", SH + "secret", "bit", None)],
     S, t_derive - 150, first_time(S[SH + "key_loaded"], 1, t_derive) + 250,
     "(c) DERIVE: key ⊕ ipad and key ⊕ opad hashed inside the vault, midstates saved, key words cleared")
save(fig, "sim_vault_derive")

# (d) one HMAC-SHA-1 code from the midstates
t5 = first_time(ph, 5)
fig, ax = plt.subplots(figsize=(7.16, 2.7))
draw(ax, [("LOAD_I", SH + "cmd_load_i", "bit", {"color": ACC}),
          ("LOAD_O", SH + "cmd_load_o", "bit", {"color": ACC}),
          ("msg_we", SH + "msg_we", "bit", None),
          ("START", SH + "cmd_start", "bit", None),
          ("core busy", CO + "busy", "bit", {"color": BLUE}),
          ("round t", CO + "t", "ramp", {"max": 79, "label_max": "79"}),
          ("SECRET", SH + "secret", "bit", None)],
     S, t4 - 100, t5,
     "(d) HMAC-SHA-1 for one code: inner block from mid_i, outer block from mid_o, 82 core cycles each")
save(fig, "sim_hmac_code")

# (e) health tests catch a stuck source (tb_trng, sync2 forced to 0)
Q = "tb_trng.dut."
T = load_vcd("build/tb_trng.vcd", {Q + "sync2", Q + "raw_valid", Q + "raw_bit", Q + "rct_cnt", Q + "rct_fail",
                                    Q + "apt_n", Q + "apt_fail", Q + "rdy"})
t_rf = first_time(T[Q + "rct_fail"], 1)
t_af = first_time(T[Q + "apt_fail"], 1)
t_force = max(t for t, v in T[Q + "raw_bit"] if t < t_rf and v == 0)
fig, ax = plt.subplots(figsize=(7.16, 2.5))
draw(ax, [("raw_bit", Q + "raw_bit", "bit", None),
          ("rct_cnt", Q + "rct_cnt", "ramp", {"max": 63, "label_max": "63"}),
          ("RCT_FAIL", Q + "rct_fail", "bit", {"color": ACC}),
          ("apt_n", Q + "apt_n", "ramp", {"max": 1023, "label_max": "1023"}),
          ("APT_FAIL", Q + "apt_fail", "bit", {"color": ACC})],
     T, t_force - 4000, t_af + 6000,
     "(e) Fault injection: source forced to 0; repetition-count and adaptive-proportion tests both raise a failure",
     notes=[(t_force, "source forced to 0 ", "right"), (t_rf, " 64 equal bits: RCT fail", "left"),
            (t_af, "window with 0 ones: APT fail ", "right")])
save(fig, "sim_trng_health")
