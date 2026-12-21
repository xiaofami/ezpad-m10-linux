#!/usr/bin/env python3
"""Create a misc image that makes the stock U-Boot select slot B once.

A/B metadata lives at misc + 0x800 (struct bootloader_control, 32 bytes,
CRC32 over the first 28 bytes).  Both slots are marked successful_boot=1 so
ab_select_slot never decrements tries and rb_slot stays -1; the splloader
rollback path in common/android_ab.c is therefore never entered.
"""
import argparse
import struct
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MISC_OFFSET = 0x800
CTRL_SIZE = 32


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=Path, default=REPO / "backup/misc.img")
    ap.add_argument("--out", type=Path,
                    default=REPO / "artifacts/stockuboot/misc-select-b.img")
    args = ap.parse_args()

    data = bytearray(args.src.read_bytes())
    ctrl = bytearray(data[MISC_OFFSET:MISC_OFFSET + CTRL_SIZE])
    if ctrl[4:8] != b"BCAB" or ctrl[8] != 1 or (ctrl[9] & 7) != 2:
        raise SystemExit("unexpected stock A/B metadata layout")

    ctrl[0:4] = b"_b\0\0"
    # slot 0: priority 14, tries 7, successful 1, verity 0
    ctrl[12] = (1 << 7) | (7 << 4) | 14
    ctrl[13] = 0
    # slot 1: priority 15, tries 7, successful 1, verity 0
    ctrl[14] = (1 << 7) | (7 << 4) | 15
    ctrl[15] = 0
    struct.pack_into("<I", ctrl, 28, zlib.crc32(ctrl[:28]) & 0xFFFFFFFF)
    data[MISC_OFFSET:MISC_OFFSET + CTRL_SIZE] = ctrl

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(data)
    print(f"wrote {args.out} ({len(data)} bytes), A/B crc=0x{zlib.crc32(ctrl[:28]) & 0xFFFFFFFF:08x}")


if __name__ == "__main__":
    main()
