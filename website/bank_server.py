#!/usr/bin/env python3
"""bank_server.py -- "BIT Demo Bank": the server side of the hardware OTP token.

A small internet-banking website that runs on the laptop (Python standard library only,
nothing to install). It plays the role of the bank in a real two-factor login:

  * The bank stores the token's secret key (enrolled once) and the user's password as a
    PBKDF2-SHA256 hash. It never stores or sends any OTP code.
  * Login = username + password + the 6-digit code on the board's 7-segment display.
    The server computes HOTP(key, floor(unix/30)) itself (RFC 6238) and compares, with a
    +-1 window (30 s) of clock drift. A code is accepted once only (replay protection).
    5 wrong attempts lock the account for 5 minutes.
  * otp_console.py forwards the board's security events: wrong PIN on the token, key
    wiped, new TRNG key after Z. The account page shows them as alerts, like Gmail's
    "was this you?". After a wipe the old key is refused; a new key from the board is only
    activated after the owner confirms it with the password AND a code from the new key,
    so a stranger who re-enrols a stolen token gets nothing.

Run:   py website\\bank_server.py                (http://localhost:8000, and the LAN address)
       py website\\bank_server.py --reset        (forget everything, back to the demo key)
Login: user  demo   password  Demo@2026     (change with --user / --password)
"""
import argparse
import base64
import hashlib
import hmac
import html
import json
import secrets
import socket
import struct
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path(__file__).with_name("bank_data.json")
DEMO_KEY_B32 = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"   # RFC 6238 test key "12345678901234567890"
STEP, DIGITS, WINDOW = 30, 6, 1
MAX_FAILS, LOCK_S, SESSION_S = 5, 300, 600
IST = 19800
LOCK = threading.Lock()
SESSIONS = {}                                           # cookie -> (user, expiry)


# ---------------------------------------------------------------- crypto (same as the board)
def hotp(key: bytes, counter: int) -> str:
    hs = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()   # HMAC-SHA-1
    off = hs[19] & 0x0F                                                      # dynamic truncation
    p = struct.unpack(">I", hs[off:off + 4])[0] & 0x7FFFFFFF
    return f"{p % 10 ** DIGITS:0{DIGITS}d}"


def b32key(s: str) -> bytes:
    s = s.strip().replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def pw_hash(pw: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000).hex()


def ist(t: float) -> str:
    return time.strftime("%d %b %H:%M:%S IST", time.gmtime(t + IST)) if t else "never"


# ---------------------------------------------------------------- state (bank_data.json)
def fresh_state(user: str, pw: str) -> dict:
    salt = secrets.token_bytes(16)
    now = time.time()
    return {
        "users": {user: {"salt": salt.hex(), "pw": pw_hash(pw, salt), "fails": 0, "locked_until": 0,
                         "last_login": 0, "name": "Praaveen", "account": "XXXX XXXX 4821",
                         "balance": 248650.75}},
        "token": {"status": "active", "key": DEMO_KEY_B32, "pending": None, "last_T": 0,
                  "enrolled": now, "changed": now, "serial": "PicoRV32-OTP"},
        "alerts": [{"t": now, "level": "info", "text": "Token registered with the factory demo key."}],
        "log": [],
    }


def load(args) -> dict:
    if args.reset or not DATA.exists():
        st = fresh_state(args.user, args.password)
        save(st)
        return st
    return json.loads(DATA.read_text())


def save(st: dict) -> None:
    DATA.write_text(json.dumps(st, indent=1))


def alert(st, level, text):
    st["alerts"].append({"t": time.time(), "level": level, "text": text})
    st["alerts"] = st["alerts"][-60:]


def log(st, user, code, result):
    masked = code[:2] + "****" if len(code) == 6 else "------"
    st["log"].append({"t": time.time(), "user": user, "code": masked, "result": result})
    st["log"] = st["log"][-80:]


def check_code(st, code: str, key_b32: str, update: bool):
    """RFC 6238 check with a +-1 step window and replay protection. Returns (ok, why, step)."""
    if not (len(code) == DIGITS and code.isdigit()):
        return False, "The code is 6 digits.", 0
    key = b32key(key_b32)
    T = int(time.time()) // STEP
    for d in range(-WINDOW, WINDOW + 1):
        if hmac.compare_digest(hotp(key, T + d), code):
            if update and T + d <= st["token"]["last_T"]:
                return False, "This code was already used. Wait for the next one on the token.", 0
            if update:
                st["token"]["last_T"] = T + d
            return True, f"window {d:+d}", T + d
    return False, "Wrong code.", 0


# ---------------------------------------------------------------- events from the board
def board_event(st, line: str) -> None:
    tok = st["token"]
    if "[ALERT] wrong PIN, attempt" in line:
        n = line.split("attempt", 1)[1].split("of")[0].strip()
        at = line.rsplit(" at ", 1)[-1].strip()
        alert(st, "warn", f"Someone entered a wrong PIN on your token (attempt {n} of 3, {at}).")
    elif "key wiped" in line:
        why = "the wipe buttons were pressed" if "BTN3+BTN2" in line else "3 wrong PINs were entered"
        tok["status"], tok["changed"], tok["pending"] = "wiped", time.time(), None
        alert(st, "danger", f"Your token erased its key because {why}. Codes from it are no longer "
                            "accepted. If this was not you, your account is still safe: the key is gone.")
    elif "token BLOCKED" in line:
        tok["status"], tok["changed"] = "blocked", time.time()
        alert(st, "danger", "Your token is blocked after more wrong PINs during re-enrolment. "
                            "Visit the branch to get it re-flashed.")
    elif "otpauth://" in line and "secret=" in line:
        secret = line.split("secret=", 1)[1].split("&", 1)[0]
        if secret != tok["key"]:
            tok["pending"] = secret
            alert(st, "info", "Your token made a new key. Confirm it on the activation page with your "
                              "password and a code from the token; until then it is not accepted.")
    elif "[VAULT] key -> write-only registers" in line:            # board re-flashed / reset
        if tok["key"] != DEMO_KEY_B32:
            tok["pending"] = DEMO_KEY_B32
            alert(st, "info", "Your token was reset to its factory key. Confirm it on the activation "
                              "page before it is accepted again.")
    elif "[RE-ENROL] done" in line:
        alert(st, "info", "Re-enrolment finished on the token (owner PIN accepted).")


# ---------------------------------------------------------------- pages
CSS = """
:root{--ink:#10343f;--ink2:#1b4d5c;--paper:#f7f9f9;--line:#d5dfe1;--text:#1c2a2f;--muted:#5a6e74;
--gold:#a8791f;--ok:#1d7349;--warn:#9a5b00;--bad:#ad2a20;--seg:#ff4a2e;--segbg:#1d0c0a}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--text);font:16px/1.55 "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--ink2)}a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid var(--gold);outline-offset:2px}
header{background:var(--ink);color:#fff}
.bar{max-width:1040px;margin:0 auto;padding:14px 20px;display:flex;align-items:center;gap:14px}
.mark{width:34px;height:34px;border-radius:50%;border:2px solid var(--gold);display:grid;place-items:center;font-weight:700;color:var(--gold)}
.brand{font-weight:600;font-size:1.1rem;letter-spacing:.01em}.brand small{display:block;font-weight:400;opacity:.75;font-size:.78rem}
.bar .right{margin-left:auto;font-size:.9rem}.bar .right a{color:#fff}
main{max-width:1040px;margin:0 auto;padding:28px 20px 60px}
.login{display:grid;grid-template-columns:1fr 1fr;gap:48px;align-items:start}
.login h1{font-size:2rem;line-height:1.2;margin:.2em 0 .4em;color:var(--ink);font-weight:600}
.lede{color:var(--muted);max-width:34em}
.steps{margin:22px 0 0;padding-left:1.2em;color:var(--text)}.steps li{margin:.35em 0}
form.panel{background:#fff;border:1px solid var(--line);border-radius:10px;padding:26px}
label{display:block;font-weight:600;font-size:.92rem;margin:14px 0 6px}
input[type=text],input[type=password]{width:100%;padding:11px 12px;border:1px solid #b8c6ca;border-radius:6px;font:inherit;background:#fff}
.seg{margin-top:4px;background:var(--segbg);border-radius:8px;padding:12px 14px;box-shadow:inset 0 0 0 1px #3a1915}
.seg input{width:100%;border:0;background:transparent;color:var(--seg);font:600 2.3rem/1 "IBM Plex Mono",ui-monospace,Consolas,monospace;
letter-spacing:.42em;text-align:center;text-shadow:0 0 10px rgba(255,74,46,.55);caret-color:var(--seg)}
.seg input::placeholder{color:#5c2219;text-shadow:none}
.hint{font-size:.85rem;color:var(--muted);margin:6px 0 0}
button{margin-top:22px;width:100%;padding:12px;border:0;border-radius:6px;background:var(--ink);color:#fff;font:600 1rem/1 inherit;cursor:pointer}
button:hover{background:var(--ink2)}
.msg{border-radius:6px;padding:10px 12px;margin:0 0 14px;font-size:.95rem}
.msg.bad{background:#fbeceb;color:var(--bad);border:1px solid #efc3bf}.msg.ok{background:#e8f4ee;color:var(--ok);border:1px solid #bfe0cd}
.msg.warn{background:#fdf3e2;color:var(--warn);border:1px solid #efd7a8}
.acct{display:grid;grid-template-columns:1.4fr 1fr;gap:32px}
.balance{border-bottom:1px solid var(--line);padding-bottom:18px;margin-bottom:8px}
.balance .num{font-size:2.4rem;font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}
.balance p{margin:0;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{padding:9px 4px;border-bottom:1px solid var(--line);text-align:left;font-size:.95rem}th{color:var(--muted);font-weight:500}
td.amt,th.amt{text-align:right}td.cr{color:var(--ok)}
.token{border:1px solid var(--line);border-left:4px solid var(--ok);background:#fff;border-radius:8px;padding:16px 18px}
.token.wiped,.token.blocked{border-left-color:var(--bad)}.token.pending{border-left-color:var(--warn)}
.token h2,.alerts h2{font-size:1.05rem;margin:0 0 8px;color:var(--ink)}
.token dl{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;margin:0;font-size:.92rem}.token dt{color:var(--muted)}.token dd{margin:0}
.ring{display:flex;align-items:center;gap:10px;margin-top:12px;font-size:.9rem;color:var(--muted)}
.ring span{display:inline-block;height:6px;background:var(--gold);border-radius:3px;transition:width 1s linear}
.alerts{margin-top:26px}.alerts ul{list-style:none;margin:0;padding:0}
.alerts li{padding:10px 0 10px 14px;border-bottom:1px solid var(--line);position:relative;font-size:.93rem}
.alerts li:before{content:"";position:absolute;left:0;top:16px;width:7px;height:7px;border-radius:50%;background:var(--muted)}
.alerts li.warn:before{background:#d08a10}.alerts li.danger:before{background:var(--bad)}.alerts li.info:before{background:var(--ink2)}
.alerts time{display:block;color:var(--muted);font-size:.8rem}
.fresh{animation:pulse 1.6s ease-out 1}@keyframes pulse{from{background:#fdf3e2}to{background:transparent}}
.demo{font-size:.8rem;color:var(--muted);margin-top:40px}
@media (max-width:760px){.login,.acct{grid-template-columns:1fr;gap:26px}.login h1{font-size:1.6rem}.seg input{font-size:1.9rem}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""


def page(title, body, user=None):
    right = f'<span>{html.escape(user)}</span> &nbsp; <a href="/logout">Log out</a>' if user else \
            '<a href="/monitor">Bank server view</a>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} | BIT Demo Bank</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@600&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<header><div class="bar"><div class="mark">B</div><div class="brand">BIT Demo Bank<small>Internet banking with a hardware token</small></div>
<div class="right">{right}</div></div></header><main>{body}
<p class="demo">A demonstration bank for the PicoRV32 OTP token project. No real accounts or money.</p></main></body></html>"""


def otp_field(name="code"):
    return f"""<label for="{name}">Code on your token</label>
<div class="seg"><input id="{name}" name="{name}" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{{6}}"
maxlength="6" placeholder="888888" required></div>
<p class="hint">Unlock the token with your PIN, then type the 6 digits from its display. A new code appears every 30 seconds.</p>"""


def login_page(st, msg="", kind="bad"):
    tok = st["token"]
    note = ""
    if tok["status"] in ("wiped", "blocked"):
        note = ('<div class="msg bad">Your token reported that its key was erased on ' + ist(tok["changed"]) +
                '. Codes from it are refused until a new key is activated.' +
                (' <a href="/activate">Activate the new key</a>.' if tok["pending"] else
                 ' On the token: type Z and enter your PIN to make a new key.') + '</div>')
    elif tok["pending"]:
        note = '<div class="msg warn">Your token has a new key waiting. <a href="/activate">Activate it</a> before logging in.</div>'
    m = f'<div class="msg {kind}">{html.escape(msg)}</div>' if msg else ""
    body = f"""<div class="login"><section>
<h1>Log in with your password and the code on your token</h1>
<p class="lede">The bank never sends you a code. Your token and the bank work out the same 6 digits on their own,
from a secret key you registered once and the current time.</p>
<ol class="steps"><li>Set your PIN on the token's switches and press BTN0.</li>
<li>Read the 6-digit code on the token's display.</li><li>Enter your username, password and that code.</li></ol>
</section>
<form class="panel" method="post" action="/login">{note}{m}
<label for="user">Username</label><input type="text" id="user" name="user" autocomplete="username" required>
<label for="pw">Password</label><input type="password" id="pw" name="pw" autocomplete="current-password" required>
{otp_field()}<button type="submit">Log in</button></form></div>"""
    return page("Log in", body)


def account_page(st, user):
    u, tok = st["users"][user], st["token"]
    rows = [("08 Oct", "Salary, BIT Sathy stipend", "+12,000.00", True), ("07 Oct", "Electricity bill", "-1,840.00", False),
            ("05 Oct", "UPI, college canteen", "-450.00", False), ("02 Oct", "Interest credit", "+312.40", True)]
    trs = "".join(f'<tr><td>{d}</td><td>{html.escape(t)}</td><td class="amt{" cr" if c else ""}">{a}</td></tr>'
                  for d, t, a, c in rows)
    cls = tok["status"] if tok["status"] != "active" else ("pending" if tok["pending"] else "active")
    status = {"active": "Active", "wiped": "Key erased", "blocked": "Blocked", "pending": "New key waiting"}[cls]
    body = f"""<div class="acct"><section>
<div class="balance"><p>Savings account {u['account']}</p><div class="num">&#8377; {u['balance']:,.2f}</div>
<p>Welcome back, {html.escape(u['name'])}. Last login {ist(u['last_login'])}.</p></div>
<table><thead><tr><th>Date</th><th>Description</th><th class="amt">Amount (&#8377;)</th></tr></thead><tbody>{trs}</tbody></table>
</section><aside>
<div class="token {cls}"><h2>Your hardware token</h2><dl>
<dt>Status</dt><dd id="tstat">{status}</dd><dt>Device</dt><dd>{tok['serial']} (Boolean board)</dd>
<dt>Key registered</dt><dd>{ist(tok['enrolled'])}</dd><dt>Algorithm</dt><dd>HMAC-SHA-1, 6 digits, 30 s</dd></dl>
<div class="ring"><span id="bar" style="width:0"></span><em id="left"></em></div></div>
<div class="alerts"><h2>Security alerts from your token</h2><ul id="alerts"></ul></div>
</aside></div>
<script>
let seen=0;
function tick(){{const s=30-Math.floor(Date.now()/1000)%30;document.getElementById('bar').style.width=(s/30*140)+'px';
document.getElementById('left').textContent=s+' s to the next code';}}
async function poll(){{try{{const r=await fetch('/api/alerts');if(!r.ok)return;const j=await r.json();
document.getElementById('tstat').textContent=j.status;const ul=document.getElementById('alerts');ul.innerHTML='';
j.alerts.slice().reverse().forEach((a,i)=>{{const li=document.createElement('li');li.className=a.level+(j.alerts.length>seen&&i<j.alerts.length-seen&&seen?' fresh':'');
const t=document.createElement('time');t.textContent=a.when;li.appendChild(t);li.appendChild(document.createTextNode(a.text));ul.appendChild(li);}});
seen=j.alerts.length;}}catch(e){{}}}}
tick();setInterval(tick,1000);poll();setInterval(poll,3000);
</script>"""
    return page("Account", body, user)


def activate_page(st, msg="", kind="bad"):
    tok = st["token"]
    if not tok["pending"]:
        return page("Activate", '<form class="panel"><div class="msg warn">There is no new token key waiting. '
                    'On the token: type Z and enter your PIN to make one.</div><a href="/">Back to log in</a></form>')
    m = f'<div class="msg {kind}">{html.escape(msg)}</div>' if msg else ""
    body = f"""<div class="login"><section><h1>Activate your token's new key</h1>
<p class="lede">Your token made a new secret key. The bank accepts it only when the account owner confirms it:
your password, plus a code made with the new key. A stranger who resets a stolen token cannot do this.</p></section>
<form class="panel" method="post" action="/activate">{m}
<label for="user">Username</label><input type="text" id="user" name="user" required>
<label for="pw">Password</label><input type="password" id="pw" name="pw" required>
{otp_field()}<button type="submit">Activate the new key</button></form></div>"""
    return page("Activate", body)


def monitor_page(st):
    tok = st["token"]
    rows = "".join(f'<tr><td>{ist(e["t"])}</td><td>{html.escape(e["user"])}</td><td>{e["code"]}</td><td>{html.escape(e["result"])}</td></tr>'
                   for e in reversed(st["log"][-25:])) or '<tr><td colspan="4">No login attempts yet.</td></tr>'
    T = int(time.time()) // STEP
    body = f"""<h1 style="color:var(--ink);font-weight:600">Bank server view</h1>
<p class="lede">What the bank's server sees. It stores the token key and recomputes the code at every login;
the expected code itself is never displayed or sent anywhere.</p>
<table style="margin:18px 0 28px;max-width:560px"><tbody>
<tr><th>Server time</th><td>{ist(time.time())} (unix {int(time.time())})</td></tr>
<tr><th>Time step T = floor(unix / 30)</th><td>{T}</td></tr>
<tr><th>Accepted window</th><td>T-1, T, T+1 (plus or minus 30 s drift)</td></tr>
<tr><th>Token status</th><td>{tok['status']}{' + new key waiting' if tok['pending'] else ''}</td></tr>
<tr><th>Last code used at step</th><td>{tok['last_T'] or 'none'} (older codes are refused)</td></tr></tbody></table>
<h2 style="font-size:1.1rem;color:var(--ink)">Login attempts</h2>
<table><thead><tr><th>Time</th><th>User</th><th>Code entered</th><th>Result</th></tr></thead><tbody>{rows}</tbody></table>
<script>setTimeout(()=>location.reload(),5000)</script>"""
    return page("Server view", body)


# ---------------------------------------------------------------- HTTP
class Bank(BaseHTTPRequestHandler):
    st = None

    def log_message(self, *a):
        pass

    def send(self, body, code=200, ctype="text/html; charset=utf-8", headers=()):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, where, headers=()):
        self.send_response(303)
        self.send_header("Location", where)
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()

    def user(self):
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sid" and v in SESSIONS and SESSIONS[v][1] > time.time():
                return SESSIONS[v][0]
        return None

    def form(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        return {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}

    def local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def do_GET(self):
        st, path = self.st, self.path.split("?")[0]
        with LOCK:
            if path == "/":
                u = self.user()
                return self.redirect("/account") if u else self.send(login_page(st))
            if path == "/account":
                u = self.user()
                return self.send(account_page(st, u)) if u else self.redirect("/")
            if path == "/activate":
                return self.send(activate_page(st))
            if path == "/monitor":
                return self.send(monitor_page(st))
            if path == "/logout":
                for part in self.headers.get("Cookie", "").split(";"):
                    k, _, v = part.strip().partition("=")
                    if k == "sid":
                        SESSIONS.pop(v, None)
                return self.redirect("/", [("Set-Cookie", "sid=; Max-Age=0; Path=/")])
            if path == "/api/alerts":
                if not self.user():
                    return self.send("{}", 401, "application/json")
                tok = st["token"]
                status = {"active": "Active", "wiped": "Key erased", "blocked": "Blocked"}[tok["status"]]
                if tok["pending"] and tok["status"] == "active":
                    status = "New key waiting"
                out = {"status": status, "alerts": [{"when": ist(a["t"]), "level": a["level"], "text": a["text"]}
                                                    for a in st["alerts"][-20:]]}
                return self.send(json.dumps(out), ctype="application/json")
        self.send(page("Not found", "<p>That page does not exist. <a href='/'>Go to log in</a>.</p>"), 404)

    def do_POST(self):
        st, path = self.st, self.path.split("?")[0]
        if path == "/api/event":                               # from otp_console.py on this laptop
            if not self.local():
                return self.send("{}", 403, "application/json")
            line = self.form().get("line", "")
            with LOCK:
                board_event(st, line)
                save(st)
            return self.send("{}", ctype="application/json")
        f = self.form()
        name, pw, code = f.get("user", "").strip(), f.get("pw", ""), f.get("code", "").strip()
        with LOCK:
            u = st["users"].get(name)
            ok_pw = bool(u) and hmac.compare_digest(pw_hash(pw, bytes.fromhex(u["salt"])), u["pw"])
            if path == "/login":
                if u and u["locked_until"] > time.time():
                    return self.send(login_page(st, f"Too many failed attempts. Try again after {ist(u['locked_until'])}."))
                if not ok_pw:
                    log(st, name or "?", code, "wrong username or password")
                    if u:
                        self.fail(st, u)
                    save(st)
                    return self.send(login_page(st, "Wrong username or password."))
                tok = st["token"]
                if tok["status"] != "active":
                    log(st, name, code, f"refused: token {tok['status']}")
                    save(st)
                    return self.send(login_page(st, "Codes from this token are refused: its key was erased."))
                ok, why, _ = check_code(st, code, tok["key"], update=True)
                if not ok:
                    log(st, name, code, why)
                    self.fail(st, u)
                    save(st)
                    return self.send(login_page(st, why))
                log(st, name, code, f"accepted ({why})")
                u["fails"], u["last_login"] = 0, time.time()
                sid = secrets.token_urlsafe(24)
                SESSIONS[sid] = (name, time.time() + SESSION_S)
                save(st)
                return self.redirect("/account", [("Set-Cookie", f"sid={sid}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_S}")])
            if path == "/activate":
                tok = st["token"]
                if not tok["pending"]:
                    return self.send(activate_page(st))
                if not ok_pw:
                    log(st, name or "?", code, "activation: wrong password")
                    if u:
                        self.fail(st, u)
                    save(st)
                    return self.send(activate_page(st, "Wrong username or password."))
                ok, why, step = check_code(st, code, tok["pending"], update=False)
                if not ok:
                    log(st, name, code, "activation: " + why)
                    save(st)
                    return self.send(activate_page(st, why + " Use a code from the token after the new key was made."))
                tok.update(key=tok["pending"], pending=None, status="active", enrolled=time.time(),
                           changed=time.time(), last_T=step)      # the activation code cannot log in again
                alert(st, "info", "New token key activated by the account owner. The old key is no longer accepted.")
                log(st, name, code, "activation: new key accepted")
                save(st)
                return self.send(login_page(st, "New key activated. Log in with the next code on the token.", "ok"))
        self.send(page("Not found", "<p>Unknown action.</p>"), 404)

    @staticmethod
    def fail(st, u):
        u["fails"] += 1
        if u["fails"] >= MAX_FAILS:
            u["fails"], u["locked_until"] = 0, time.time() + LOCK_S
            alert(st, "danger", f"{MAX_FAILS} failed logins: account locked for {LOCK_S // 60} minutes.")


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description="BIT Demo Bank: server side of the OTP token")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--user", default="demo")
    ap.add_argument("--password", default="Demo@2026")
    ap.add_argument("--reset", action="store_true", help="forget everything, back to the demo key")
    args = ap.parse_args()
    Bank.st = load(args)
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), Bank)
    print("BIT Demo Bank is running")
    print(f"  on this laptop:          http://localhost:{args.port}")
    print(f"  phones on the same Wi-Fi: http://{lan_ip()}:{args.port}")
    print(f"  bank server view:        http://localhost:{args.port}/monitor")
    print(f"  login: {', '.join(Bank.st['users'])}  (password set when bank_data.json was created;"
          f" default Demo@2026, new one: --reset --user NAME --password PW)")
    print("Keep otp_console.py running too: it forwards the token's alerts here. Ctrl+C stops.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
