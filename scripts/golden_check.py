#!/usr/bin/env python3
"""golden_check.py -- check the simulation output against Python's hashlib/hmac.

Reads build/uart.log and build/board.log written by tb_otp_soc.v, recomputes
every digest and code independently, and writes build/results.json.

usage: golden_check.py BUILD_DIR
"""
import base64
import hashlib
import hmac
import json
import re
import struct
import sys
from pathlib import Path


def hotp(key: bytes, counter: int) -> int:
    hs = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    off = hs[19] & 0x0F
    p = struct.unpack(">I", hs[off:off + 4])[0] & 0x7FFFFFFF
    return p % 1_000_000


def read_any(path: Path) -> str:
    """Read a log as text whether it is UTF-8 or UTF-16 (PowerShell's Tee-Object default)."""
    if not path.exists():
        return ""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", errors="replace")


def main() -> None:
    build = Path(sys.argv[1])
    uart = read_any(build / "uart.log")
    board = read_any(build / "board.log")
    checks = []

    def add(name, got, exp):
        checks.append({"name": name, "got": got, "expected": exp, "pass": got == exp})

    def digest(pattern):
        """160-bit digest printed as 5 hex words after `pattern`, spaces removed."""
        m = re.search(pattern + r" ((?:[0-9a-f]{8} ){4}[0-9a-f]{8})", uart)
        return m.group(1).replace(" ", "") if m else None

    add('SHA-1("abc"), hardware', digest(r'SHA-1\("abc"\)\s+hw'), hashlib.sha1(b"abc").hexdigest())
    add('SHA-1("abc"), software on PicoRV32', digest(r'SHA-1\("abc"\)\s+sw'),
        hashlib.sha1(b"abc").hexdigest())
    msg448 = b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"
    add("SHA-1(448-bit, 2 blocks), hardware", digest(r"SHA-1\(448-bit, 2 blk\)\s+hw"),
        hashlib.sha1(msg448).hexdigest())
    add("HMAC-SHA-1 RFC 2202 case 1, hardware", digest(r"HMAC RFC 2202 case 1\s+hw"),
        hmac.new(b"\x0b" * 20, b"Hi There", hashlib.sha1).hexdigest())

    key = b"12345678901234567890"
    for c, code in re.findall(r"^\s+counter (\d+)  (\d{6})", uart, re.M):
        add(f"HOTP counter {c} (RFC 4226 key)", code, f"{hotp(key, int(c)):06d}")

    # TOTP / HOTP lines in order. The firmware never echoes a key (it prints "K<key hidden>"),
    # so the keys come from what the testbench typed (board.log), in order, and switch at
    # every "[KEY]" line the firmware prints.
    typed = re.findall(r"^([\d.]+) ms TYPED (.*)$", board, re.M)
    typed_keys = [bytes.fromhex(c[1:]) for _, c in typed if c.startswith("K")]
    cur_key = key
    events = []
    def keyname(k):
        if k == key:
            return "RFC test key"
        if k in trng_keys:
            return "TRNG key " + k.hex()[:8] + "..."
        return f'new key "{k.decode(errors="replace")}"'
    trng_keys = []
    for line in uart.splitlines():
        if line.startswith("[KEY]") and typed_keys:
            cur_key = typed_keys.pop(0)
        m = re.match(r"\[TRNG\] secret \(Base32\): ([A-Z2-7]+)$", line)
        if m:   # the key the TRNG made, as the phone would get it from the QR code
            cur_key = base64.b32decode(m.group(1) + "=" * (-len(m.group(1)) % 8))
            trng_keys.append(cur_key)
        m = re.search(r"\[TOTP\] unix (\d+)\s+T=(\d+)\s+code (\d{6}).*\(([^)]+)\)", line)
        if m:
            t, T, code, src = int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)
            exp = f"{hotp(cur_key, t // 30):06d}"
            add(f"TOTP at Unix {t}, {src} ({keyname(cur_key)})", code, exp)
            events.append({"kind": "TOTP", "unix": t, "T": T, "code": code, "expected": exp,
                           "key": keyname(cur_key), "source": src})
        m = re.search(r"\[HOTP\] counter (\d+)\s+code (\d{6})", line)
        if m:
            c, code = int(m.group(1)), m.group(2)
            exp = f"{hotp(cur_key, c):06d}"
            add(f"HOTP counter {c}, UART command", code, exp)
            events.append({"kind": "HOTP", "counter": c, "code": code, "expected": exp,
                           "key": cur_key.decode(errors="replace"), "source": "UART command"})

    # the code must change by itself when the RTC crosses a 30 s boundary
    boot = [e for e in events if e.get("source") in ("RTC at boot", "PIN unlock")]
    roll = [e for e in events if e.get("source") == "RTC rollover"]
    add("Code rolled over by itself at the next 30 s window",
        bool(boot and roll and roll[0]["T"] == boot[0]["T"] + 1 and roll[0]["unix"] % 30 <= 1), True)

    # what the 7-segment pins actually showed, in order (codes only: the display is also
    # blank while locked and shows "dEAd" after a wipe)
    seg = [{"t_ms": float(t), "text": txt} for t, txt in re.findall(r"^([\d.]+) ms 7SEG (.{8})$", board, re.M)]
    shown_codes = [x["text"].strip() for x in seg if re.fullmatch(r"\s*\d{6}", x["text"])]
    printed_codes = [e["code"] for e in events]
    add("7-segment pins showed every printed code, in order", shown_codes, printed_codes)

    # ---------------- PIN and key vault ----------------
    def pos(text):
        i = uart.find(text)
        return i if i >= 0 else None
    p_wrong, p_right = pos("[PIN] wrong PIN, 2 tries left"), pos("[PIN] correct PIN")
    p_first_code = min([i for i in (pos("[TOTP]"), pos("[HOTP]")) if i is not None], default=None)
    add("PIN: wrong PIN rejected, and no code anywhere before the correct PIN",
        bool(p_wrong is not None and p_right is not None and p_wrong < p_right
             and p_first_code is not None and p_first_code > p_right), True)
    t_unlock = next((float(t) for t, c in typed if c == "#PIN1234"), None)
    early = [x for x in seg if t_unlock is not None and x["t_ms"] < t_unlock and re.search(r"\d", x["text"])]
    add("PIN: display shows no digits while locked", bool(t_unlock is not None and not early), True)
    vault_pass = re.findall(r"^\[VAULT\] .*  PASS$", uart, re.M)
    add("Vault: key write-only, midstates hidden, firmware copy erased, HOTP from vault (3 self-tests)",
        len(vault_pass), 3)
    p_wipe, p_nokey = pos("[VAULT] key wiped by the BTN3+BTN2 button"), pos("[PIN] no key in the vault")
    add("Vault: BTN3+BTN2 wiped the key in hardware; the next code request is refused",
        bool(p_wipe is not None and p_nokey is not None and p_nokey > p_wipe), True)
    add("Vault: display shows dEAd after the wipe", any("dEAd" in x["text"] for x in seg), True)
    prov = [m.start() for m in re.finditer(r"^(\[KEY\]|\[TRNG\] key -> hardware vault)", uart, re.M)]
    p_relock = uart.find("[PIN] token locked", prov[-1]) if prov else -1
    add("Vault: a newly provisioned token starts locked", bool(len(prov) >= 2 and p_relock > 0), True)
    add("PIN: 3 wrong PINs wipe the key", pos("[PIN] 3 wrong PINs: key wiped") is not None, True)
    leaked = [c[1:] for _, c in typed if c.startswith("K") and c[1:].lower() in uart.lower()]
    add("Vault: no key is ever echoed on the UART", leaked, [])
    # ---------------- TRNG ----------------
    add("TRNG: boot self-test (ID, health window, two different words)",
        bool(re.search(r"^\[TRNG\] ID 54524e47, .*health OK.*PASS$", uart, re.M)), True)
    words = re.findall(r"^\[TRNG\] random words: ((?:[0-9a-f]{8} ?){4})$", uart, re.M)
    add("TRNG: N gives 4 different random words", bool(words) and len(set(words[0].split())) == 4, True)
    b32 = re.findall(r"^\[TRNG\] secret \(Base32\): ([A-Z2-7]+)$", uart, re.M)
    uri = re.findall(r"^\[TRNG\] otpauth://totp/[^?]+\?secret=([A-Z2-7]+)&", uart, re.M)
    add("TRNG: every new key (G, Z) is 160 bits (32 Base32 chars), shown once, same key in the otpauth URI",
        bool(b32 and all(len(x) == 32 for x in b32) and uri == b32), True)
    earlier = [key] + [bytes.fromhex(c[1:]) for _, c in typed if c.startswith("K")]
    add("TRNG: each TRNG key differs from every other key",
        bool(trng_keys) and len(set(trng_keys)) == len(trng_keys) and not any(k in earlier for k in trng_keys), True)
    g_codes = [e for e in events if e["key"].startswith("TRNG key")]
    add("TRNG: board codes with the TRNG key match Python (= what the phone computes after scanning)",
        bool(g_codes) and all(e["code"] == e["expected"] for e in g_codes), True)
    vault_lines = [m.end() for m in re.finditer(r"^\[TRNG\] key -> hardware vault", uart, re.M)]
    add("TRNG: each Base32 key never appears again after enrollment",
        bool(b32) and len(vault_lines) == len(b32) and all(x not in uart[p:] for x, p in zip(b32, vault_lines)), True)
    # ---------------- alerts, re-enrolment after a wipe (Z), PIN privacy ----------------
    add("Alert: a wrong PIN prints [ALERT] with attempt number and IST time",
        bool(re.search(r"^\[ALERT\] wrong PIN, attempt 1 of 3 at \d\d:\d\d:\d\d IST$", uart, re.M)), True)
    add("Alert: the owner is told about failed tries at the next unlock",
        pos("[ALERT] 1 wrong PIN attempt(s) since your last unlock") is not None, True)
    add("OLED: no SSD1306 in the simulation, firmware falls back to UART alerts",
        pos("[OLED] no SSD1306 at I2C 0x3C") is not None, True)
    p_btnwipe = pos("[VAULT] key wiped by the BTN3+BTN2 button")
    p_kref = pos("[PIN] after a wipe only Z works")
    p_z = pos("[RE-ENROL] prove you are the owner")
    add("After a wipe, K/G are refused until Z",
        bool(p_btnwipe is not None and p_kref is not None and p_z is not None and p_btnwipe < p_kref < p_z), True)
    p_zwrong = uart.find("[ALERT] wrong PIN, attempt 1 of 3", p_z) if p_z is not None else -1
    p_owner = pos("[RE-ENROL] owner PIN correct")
    p_qr = uart.find("[TRNG] otpauth://", p_owner) if p_owner is not None else -1
    add("Z: a wrong PIN is refused with an alert; the new key and QR come only after the owner PIN",
        bool(p_z is not None and p_owner is not None and p_z < p_zwrong < p_owner < p_qr), True)
    p_done = pos("[RE-ENROL] done")
    after = [e for e in events if p_done is not None and e.get("source") == "UART command"
             and e.get("unix") == 59 and uart.find(f"code {e['code']}", p_done) > 0]
    add("Z: old key NOT restored: T59 with the new key != 287082 and = Python(new TRNG key)",
        bool(after and after[-1]["code"] != "287082" and after[-1]["key"].startswith("TRNG key")
             and after[-1]["code"] == after[-1]["expected"] and "[RESTORE]" not in uart), True)
    add("PIN: fixed in the firmware, P<digits> refused and its echo hidden",
        bool(pos("P<hidden>") is not None and pos("[PIN] the PIN is the owner's, fixed") is not None
             and "P4321" not in uart), True)
    pins = sorted({c[4:] for _, c in typed if c.startswith("#PIN")} | {"4321"})
    pin_lines = [l for l in uart.splitlines() if "PIN" in l and any(x in l for x in pins)]
    add("PIN privacy: no PIN value is ever printed on the UART", pin_lines, [])
    p_lock = pos("[PIN] locked")
    p_wipe2 = uart.rfind("[PIN] 3 wrong PINs: key wiped")
    add("After L, three wrong PINs wipe the key again", bool(p_lock is not None and p_wipe2 > p_lock), True)
    p_block = pos("token BLOCKED")
    add("A stranger's Z with 3 wrong PINs blocks the token", bool(p_block is not None and p_block > p_wipe2), True)
    tt = [(float(t), c) for t, c in typed]
    i0 = next(i for i, (_, c) in enumerate(tt) if c == "#PIN1111")
    iL = next(i for i, (_, c) in enumerate(tt) if c == "L")
    add("PIN back-off: next try only after 5 s, then 10 s (1 s = 1 ms in simulation)",
        bool(tt[i0 + 1][0] - tt[i0][0] >= 5.0 and tt[iL + 2][0] - tt[iL + 1][0] >= 5.0
             and tt[iL + 3][0] - tt[iL + 2][0] >= 10.0), True)
    add("Firmware reports 0 self-test failures", "[DONE] 0 failures" in uart, True)

    # RTC: the firmware's calendar -> Unix conversion vs Python's datetime
    import datetime as dt
    rtc_re = r"\[RTC\]\s+DS3231 via I2C: (\S+ \S+) UTC\s+\(IST (\d\d:\d\d:\d\d), unix (\d+)\)\s+temp ([\d.]+) C"
    m = re.search(rtc_re, uart)
    rtc = {"datetime": m.group(1), "ist": m.group(2), "unix": int(m.group(3)), "temp_c": m.group(4)} if m else None
    if rtc:
        utc = dt.datetime.strptime(rtc["datetime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
        add(f"RTC {rtc['datetime']} UTC -> Unix time (firmware vs Python)", rtc["unix"], int(utc.timestamp()))
        add("RTC: IST shown = UTC + 5:30", rtc["ist"],
            (utc + dt.timedelta(hours=5, minutes=30)).strftime("%H:%M:%S"))

    # D<unix>: the firmware's Unix -> calendar conversion, then the DS3231 really holds that time
    dset = [c for _, c in typed if c.startswith("D")]
    if dset:
        t = int(dset[0][1:])
        m = re.search(r"\[RTC\]\s+set to (\S+ \S+) UTC", uart)
        add(f"D{t}: Unix -> calendar (firmware vs Python)", m.group(1) if m else None,
            dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))
        after = [int(x[2]) for x in re.findall(rtc_re, uart[m.end():])[:1]] if m else []
        add("D: the DS3231 reads back the time that was set (within 2 s)",
            bool(after) and 0 <= after[0] - t <= 2, True)
        rr = re.findall(r"status 0F: OSF=(\d)\s+(\d\d)-hour mode", uart)
        add("D: RTC in 24-hour mode with OSF cleared afterwards", rr[-1] if rr else None, ("0", "24"))

    leds = [{"t_ms": float(t), "bits": b} for t, b in re.findall(r"^([\d.]+) ms LED ([01]{16})$", board, re.M)]
    i2c_starts = [float(t) for t in re.findall(r"^([\d.]+) ms I2C START", board, re.M)]

    b = re.search(r"SHA-1 block\s+sw (\d+)\s+hw (\d+) \(core (\d+)\)", uart)
    h = re.search(r"HMAC per code sw-naive (\d+)\s+sw-cached (\d+)\s+hw (\d+)", uart)
    bench = {
        "block_sw": int(b.group(1)), "block_hw": int(b.group(2)), "block_core": int(b.group(3)),
        "code_sw_naive": int(h.group(1)), "code_sw_cached": int(h.group(2)), "code_hw": int(h.group(3)),
    }
    done = re.search(r"done at ([\d.]+) ms \((\d+) cycles\)", read_any(build / "sim_stdout.txt"))

    result = {
        "checks": checks,
        "all_pass": all(c["pass"] for c in checks),
        "events": events,
        "seven_segment": seg,
        "leds": leds,
        "i2c_starts": i2c_starts,
        "rtc": rtc,
        "bench": bench,
        "sim_ms": float(done.group(1)) if done else None,
        "sim_cycles": int(done.group(2)) if done else None,
        "uart_log": uart,
    }
    (build / "results.json").write_text(json.dumps(result, indent=1))
    width = max(len(c["name"]) for c in checks)
    for c in checks:
        print(f"{'PASS' if c['pass'] else 'FAIL'}  {c['name']:<{width}}  {c['got']}")
    print(f"\n{sum(c['pass'] for c in checks)}/{len(checks)} checks pass against Python hashlib/hmac")


if __name__ == "__main__":
    main()
