#!/usr/bin/env python3
"""otp_console.py -- upload otp.bin through the mentor's bootloader, then stay on the
serial port as a console (like upload.py + PuTTY in one window).

    py -m pip install pyserial
    py host\\otp_console.py COM14 build\\otp.bin

Steps it does:
  1. Same protocol as host/upload.py: 4-byte little-endian length, the bytes, wait for 'K'.
  2. Prints everything the board sends (self-tests, codes, "UART> " prompts).
  3. Every line you type is sent to the board (T59, H0, K<hex>, R, Z, L ...).
     'sync' sends D<unix> with this PC's UTC time, which sets the board's DS3231 clock.
  4. When the board prints an otpauth:// line (command G: new key from the on-chip TRNG),
     a window shows it as a QR code: scan it with Google Authenticator (+ -> Scan a QR code).
     Needs:  py -m pip install qrcode   (without it, type the Base32 secret into the app:
     + -> Enter a setup key, Time based). The QR is drawn on screen only, never saved to disk.
  5. Token security events (wrong PIN, key wiped, new TRNG key) are forwarded to the bank
     website website/bank_server.py if it is running on this laptop (http://localhost:8000).
Press BTN1 (reset) on the board first: the LEDs show 0x0001 while the bootloader waits.
Ctrl+C to quit.
"""
import struct
import sys
import threading
import time

import serial


def show_qr(uri: str) -> None:
    """Draw the otpauth URI as a QR code in a window (no file is written)."""
    try:
        import qrcode
    except ImportError:
        print("\n(QR: run  py -m pip install qrcode  to see a QR code here; for now type the"
              " Base32 secret into Google Authenticator: + -> Enter a setup key, Time based)")
        return
    qr = qrcode.QRCode(border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(uri)
    qr.make(fit=True)
    matrix = qr.get_matrix()

    def window() -> None:
        try:
            import tkinter as tk
            cell = max(4, 400 // len(matrix))
            size = cell * len(matrix)
            root = tk.Tk()
            root.title("Scan with Google Authenticator, then close (shown once)")
            root.attributes("-topmost", True)
            cv = tk.Canvas(root, width=size, height=size, bg="white", highlightthickness=0)
            cv.pack(padx=10, pady=10)
            for y, row in enumerate(matrix):
                for x, dark in enumerate(row):
                    if dark:
                        cv.create_rectangle(x * cell, y * cell, (x + 1) * cell, (y + 1) * cell,
                                            fill="black", outline="black")
            tk.Label(root, text="Google Authenticator: + -> Scan a QR code. Closes in 2 minutes.").pack(pady=(0, 10))
            root.after(120_000, root.destroy)
            root.mainloop()
        except Exception:                       # no GUI available: draw it in the terminal
            qr.print_ascii(invert=True)

    threading.Thread(target=window, daemon=True).start()


BANK = "http://127.0.0.1:8000/api/event"     # bank_server.py on this laptop (optional)
EVENTS = ("[ALERT]", "key wiped", "otpauth://", "[RE-ENROL] done", "[VAULT] key -> write-only registers")


def to_bank(line: str) -> None:
    """Forward a token security event to the bank website, if it is running."""
    def post() -> None:
        try:
            import urllib.parse
            import urllib.request
            urllib.request.urlopen(BANK, urllib.parse.urlencode({"line": line}).encode(), timeout=1.5)
        except Exception:
            pass                                 # no bank server running: the console still works
    threading.Thread(target=post, daemon=True).start()


def reader(port: serial.Serial, stop: threading.Event) -> None:
    pending = ""
    while not stop.is_set():
        data = port.read(256)
        if data:
            text = data.decode("ascii", errors="replace").replace("\r", "")
            sys.stdout.write(text)
            sys.stdout.flush()
            pending += text
            while "\n" in pending:
                line, pending = pending.split("\n", 1)
                i = line.find("otpauth://")
                if i >= 0:
                    show_qr(line[i:].strip())
                if any(e in line for e in EVENTS):
                    to_bank(line.strip())
            pending = pending[-512:]


def main() -> None:
    if len(sys.argv) not in (2, 3):
        print("Usage: py otp_console.py <COM_PORT> <path_to_otp.bin>   upload, then console")
        print("       py otp_console.py <COM_PORT>                     console only (app already running)")
        sys.exit(1)

    port = serial.Serial(sys.argv[1], 115200, timeout=0.1, rtscts=False, dsrdtr=False)
    port.dtr = False
    port.rts = False
    time.sleep(0.2)
    port.reset_input_buffer()

    if len(sys.argv) == 2:
        # attach to the running app: no reset, no upload (key, PIN state and clock are kept)
        print("Connected to the running app (no upload). Type commands (T59, G, N, Z, L ...); Ctrl+C quits.")
        port.write(b"\n")                       # ask for a fresh prompt
        run_console(port)
        return

    image = open(sys.argv[2], "rb").read()
    if len(image) > 32768:
        sys.exit(f"{sys.argv[2]} is {len(image)} bytes; the app RAM holds 32768")

    print(f"Uploading {sys.argv[2]} ({len(image)} bytes) ...")
    port.write(struct.pack("<I", len(image)))
    port.write(image)
    port.flush()

    deadline = time.time() + 5 + len(image) / 11520 * 2   # ~11.5 KB/s at 115200 baud
    ack = b""
    while time.time() < deadline and not ack:
        ack = port.read(1)
    if ack != b"K":
        print(f"No 'K' from the bootloader (got {ack!r}). Press BTN1 (reset) and try again;"
              " check the COM port.")
        port.close()
        sys.exit(1)
    print("Upload confirmed, the OTP app is running. Type commands (sync, R, T59, H0, G, N, Z, L); Ctrl+C quits.\n")
    run_console(port)


def run_console(port: serial.Serial) -> None:
    stop = threading.Event()
    t = threading.Thread(target=reader, args=(port, stop), daemon=True)
    t.start()
    try:
        while True:
            line = input().strip()
            if line.lower() == "sync":
                # set the board's DS3231 to this PC's clock, in UTC (time.time() is UTC)
                line = f"D{int(time.time())}"
                print(f"(sync -> {line})")
            port.write(line.encode("ascii") + b"\n")
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        stop.set()
        time.sleep(0.2)
        port.close()


if __name__ == "__main__":
    main()
