#!/usr/bin/env python3
"""vcd2json.py -- turn build/sha_block.vcd into a per-cycle timeline for the results page.

It samples the CPU bus and the SHA-1 core just before every rising clock edge
and classifies each completed bus transfer (fetch, RAM data, SHA register).

usage: vcd2json.py BUILD_DIR
"""
import json
import sys
from pathlib import Path

WANT = {
    "tb_otp_soc.clk": "clk",
    "tb_otp_soc.dut.mem_valid": "valid",
    "tb_otp_soc.dut.mem_ready": "ready",
    "tb_otp_soc.dut.mem_instr": "instr",
    "tb_otp_soc.dut.mem_addr": "addr",
    "tb_otp_soc.dut.mem_wstrb": "wstrb",
    "tb_otp_soc.dut.sha_u.core.busy": "busy",
    "tb_otp_soc.dut.sha_u.core.done": "done",
    "tb_otp_soc.dut.sha_u.core.t": "t",
    "tb_otp_soc.dut.sha_u.core.a": "a",
}


def parse(path):
    codes, scope, ts, changes = {}, [], 1, {}
    with open(path) as f:
        it = iter(f)
        for line in it:
            tok = line.split()
            if not tok:
                continue
            if tok[0] == "$timescale":
                spec = " ".join(tok[1:]) if len(tok) > 1 else next(it).strip()
                spec = spec.replace("$end", "").strip()
                num = int("".join(ch for ch in spec if ch.isdigit()))
                unit = spec.lstrip("0123456789 ")
                ts = num * {"s": 10**12, "ms": 10**9, "us": 10**6, "ns": 10**3, "ps": 1}[unit]
            elif tok[0] == "$scope":
                scope.append(tok[2])
            elif tok[0] == "$upscope":
                scope.pop()
            elif tok[0] == "$var":
                code, name = tok[3], tok[4]
                full = ".".join(scope + [name])
                if full in WANT:
                    codes.setdefault(code, []).append(WANT[full])
            elif tok[0] == "$enddefinitions":
                break
        t = 0
        for line in it:
            line = line.strip()
            if not line:
                continue
            if line[0] == "#":
                t = int(line[1:]) * ts
            elif line[0] in "01xz" and len(line) > 1:
                for n in codes.get(line[1:], []):
                    changes.setdefault(n, []).append((t, line[0]))
            elif line[0] == "b":
                val, code = line[1:].split()
                for n in codes.get(code, []):
                    changes.setdefault(n, []).append((t, val))
    return changes


def value_at(series, t):
    """last value at or before time t (series sorted by time)"""
    lo, hi, v = 0, len(series) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if series[mid][0] <= t:
            v = series[mid][1]
            lo = mid + 1
        else:
            hi = mid - 1
    return v


def as_int(v):
    try:
        return int(v, 2)
    except (TypeError, ValueError):
        return None


def main():
    build = Path(sys.argv[1])
    ch = parse(build / "sha_block.vcd")
    edges = [t for t, v in ch["clk"] if v == "1"]
    cycles = []
    for e in edges:
        s = {n: value_at(ch[n], e - 1) for n in ch if n != "clk"}
        cycles.append(s)

    rows, tx = [], []
    first = None
    for i, s in enumerate(cycles):
        valid, ready = as_int(s["valid"]), as_int(s["ready"])
        addr, wstrb, instr = as_int(s["addr"]), as_int(s["wstrb"]), as_int(s["instr"])
        if valid and first is None:
            first = i
        rows.append({
            "busy": as_int(s["busy"]) or 0,
            "done": as_int(s["done"]) or 0,
            "t": as_int(s["t"]),
            "a": f"{as_int(s['a']):08x}" if as_int(s["a"]) is not None else None,
        })
        if valid and ready:
            if instr:
                kind = "fetch"
            elif addr is not None and addr >> 28 == 3:
                off = addr & 0xFF
                if wstrb:
                    kind = "sha_msg" if 0x10 <= off <= 0x4C else "sha_ctrl"
                else:
                    kind = "sha_status" if off == 0x04 else ("sha_digest" if off >= 0x50 else "sha_other")
            else:
                kind = "ram_store" if wstrb else "ram_load"
            tx.append({"cycle": i, "kind": kind, "addr": f"{addr:08x}" if addr is not None else None})

    # trim to the window that matters: first SHA access .. 20 cycles after done
    sha_tx = [x["cycle"] for x in tx if x["kind"].startswith("sha")]
    start = max(0, sha_tx[0] - 10)
    done_at = next(i for i, r in enumerate(rows) if r["done"])
    end = min(len(rows), max(sha_tx[-1], done_at) + 12)
    busy_cycles = [i for i, r in enumerate(rows) if r["busy"]]
    out = {
        "start": start,
        "end": end,
        "transactions": [dict(x, cycle=x["cycle"] - start) for x in tx if start <= x["cycle"] < end],
        "busy": [busy_cycles[0] - start, busy_cycles[-1] - start] if busy_cycles else None,
        "done_at": done_at - start,
        "rounds": [{"cycle": i - start, "t": r["t"], "a": r["a"]} for i, r in enumerate(rows)
                   if r["busy"] and start <= i < end],
    }
    counts = {}
    for x in out["transactions"]:
        counts[x["kind"]] = counts.get(x["kind"], 0) + 1
    out["counts"] = counts
    (build / "wave.json").write_text(json.dumps(out))
    print(f"window {end - start} cycles, busy {out['busy']}, done at {out['done_at']}, counts {counts}")


if __name__ == "__main__":
    main()
