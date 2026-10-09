#!/usr/bin/env python3
"""check_crypto_path.py -- recompute tb_crypto_path's results with Python's hashlib/hmac.

Checks that the hardware SHA-1 engine conditioned the 24 TRNG words into the right key,
that the vault's HMAC (from midstates the testbench never saw) equals HMAC-SHA-1(key,
counter), and that the HOTP truncation gives the same 6 digits.
usage: check_crypto_path.py [build/crypto_path.txt]
"""
import hashlib
import hmac
import struct
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "build/crypto_path.txt"
vals, words = {}, []
for line in open(path):
    parts = line.split()
    if parts[0] == "word":
        words.append(int(parts[2], 16))
    else:
        vals[parts[0]] = parts[1]

pool = b"".join(struct.pack(">I", w) for w in words)
key = hashlib.sha1(pool).digest()
counter = int(vals["counter"])
hs = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
off = hs[19] & 0x0F
code = (struct.unpack(">I", hs[off:off + 4])[0] & 0x7FFFFFFF) % 1_000_000
ones = sum(bin(w).count("1") for w in words)

checks = [
    ("conditioning: hardware SHA-1(768 bits) == hashlib", vals["key"], key.hex()),
    ("vault HMAC-SHA-1(K, T) == hmac.new", vals["hs"], hs.hex()),
    ("HOTP code == Python", vals["code"], f"{code:06d}"),
]
fails = 0
for name, got, exp in checks:
    ok = got == exp
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {got}")
print(f"info  1s in the 768 corrected bits: {ones} ({ones / 768:.1%})")
print(f"info  cycles: TRNG {vals['cycles_trng']}, conditioning {vals['cycles_condition']}, "
      f"DERIVE {vals['cycles_derive']}, HMAC {vals['cycles_hmac']}")
print("ALL CHECKS PASS" if fails == 0 else f"{fails} CHECK(S) FAILED")
sys.exit(1 if fails else 0)
