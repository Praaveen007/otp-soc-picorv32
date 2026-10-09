#!/usr/bin/env python3
"""makehex.py -- raw firmware binary -> one 32-bit little-endian word per line for $readmemh.

usage: makehex.py firmware.bin MEM_WORDS [out.hex]      (without out.hex, writes to stdout)
"""
import struct
import sys


def main() -> None:
    data = open(sys.argv[1], "rb").read()
    mem_words = int(sys.argv[2])
    data += b"\0" * (-len(data) % 4)
    words = len(data) // 4
    if words > mem_words:
        sys.exit(f"firmware is {words} words, RAM holds only {mem_words}")
    lines = [f"{struct.unpack_from('<I', data, 4 * i)[0]:08x}" for i in range(words)]
    if len(sys.argv) > 3:   # write the file ourselves: ASCII, LF endings (PowerShell's > would write UTF-16)
        with open(sys.argv[3], "w", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    else:
        print("\n".join(lines))
    print(f"{len(data)} bytes -> {words} words", file=sys.stderr)


if __name__ == "__main__":
    main()
