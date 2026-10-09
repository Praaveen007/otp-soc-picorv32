# BIT Demo Bank: the website side of the OTP token

A small internet-banking website that plays the bank in a real two-factor login. It is a demo with no real accounts or money. It runs on the laptop with the Python standard library only, so there is nothing to install.

| Log in: password + the code on the token | Account page with the token's alerts |
|---|---|
| ![Login](../docs/figures/bank_login.png) | ![Account](../docs/figures/bank_account.png) |
| **After a wipe: the token's codes are refused** | **The owner activates the new key** |
| ![Wiped](../docs/figures/bank_wiped.png) | ![Activate](../docs/figures/bank_activate.png) |

## Run it (Windows)

Press BTN1 on the board first, then either use the one-click script or start the two windows by hand.

**One-click:** `start_demo.bat COM24`. It opens the bank, the browser and the board console.

**By hand:**
```
py website\bank_server.py --reset          (first time only; later without --reset)
py host\otp_console.py COM24 board_build\otp.bin
```
Then:
1. Open http://localhost:8000. Phones on the same Wi-Fi can use the address the server prints.
2. Log in as `demo` with password `Demo@2026` and the 6-digit code from the board.
3. Open http://localhost:8000/monitor to see the bank server view.

## How it works

- **What the bank stores:** the token's secret key, enrolled once, and the password as a PBKDF2-SHA256 hash. It never stores or sends a code.
- **Login check:** the server computes HOTP(key, ⌊unix / 30⌋) itself, as in RFC 6238, and accepts a ±30 s clock drift.
- **Replay protection:** each code is accepted once.
- **Lockout:** 5 failed logins lock the account for 5 minutes.
- **Alerts:** `otp_console.py` forwards the board's security events to `/api/event`, which accepts them from this laptop only. Events are a wrong PIN, a key wipe and a new TRNG key. The account page shows them as alerts.
- **New key after a wipe:** a new key is accepted only after the owner confirms it on `/activate` with the password and a code from the new key. A stranger who re-enrols a stolen token gets nothing.

| Page | What it is |
|---|---|
| `/` | login: username, password, code |
| `/account` | balance, transactions, token status, live security alerts |
| `/activate` | the owner confirms a new token key |
| `/monitor` | bank server view: server time, step T, every login attempt |

Options: `--port 8000`, `--user NAME --password PW --reset`. The state is kept in `bank_data.json`, next to the script, which git does not track.
