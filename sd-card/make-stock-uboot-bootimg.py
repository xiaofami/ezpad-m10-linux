#!/usr/bin/env python3
"""Build an AVB-signed boot image for the stock Unisoc U-Boot on the EZpad M10.

The stock fastboot protocol has no `boot` command, so Linux has to live in a
boot slot and be loaded by the stock cboot.  A v2 boot header makes cboot
parse the DTB as an Android-era Unisoc DT table, apply the stock dtbo overlay
and merge stock Android bootargs.  Header v0 takes `boot_img_offset_v01` and
the legacy SPRD DT table path instead: no dtbo merge, no bootargs merge, and
our DTB is loaded as-is.  The kernel command line is forced via
CONFIG_CMDLINE_FORCE because cboot ignores the boot header cmdline.
"""
import argparse
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAGE = 2048
PARTITION_SIZE = 64 * 1024 * 1024

# Unisoc legacy dt_table (common/loader/dev_tree.h in u-boot-ums512).
LEGACY_DT_MAGIC = 0x44525053        # "SPRD"
LEGACY_DT_VERSION = 1
DT_PLATFORM_ID = 512                # include/configs/ums512_1h10.h
DT_HARDWARE_ID = 1
DT_SOC_VER = 0x20000
ENTRY_SIZE = 20

# Matches backup/boot_a.img AVB footer.
AVB_SALT = "6e7a76beb8434f65c0c3ff73127aa4467a9e468f43489d9a57cd7e5f233ee860"
AVB_FINGERPRINT = (
    "Jumper/EZpad_M10_EEA/EZpad_M10:11/RP1A.201005.001/29540:user/release-keys"
)


def pad(n, page=PAGE):
    return (n + page - 1) // page * page


def make_legacy_dt_table(dtb: bytes) -> bytes:
    if dtb[:4] != b"\xd0\x0d\xfe\xed":
        raise SystemExit("DTB has no FDT magic")
    header = struct.pack("<3I", LEGACY_DT_MAGIC, LEGACY_DT_VERSION, 1)
    fdt_offset = len(header) + ENTRY_SIZE
    entry = struct.pack(
        "<5I", DT_PLATFORM_ID, DT_HARDWARE_ID, DT_SOC_VER, fdt_offset, len(dtb)
    )
    return header + entry + dtb


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kernel", type=Path,
                    default=REPO / "artifacts/boot/Image")
    ap.add_argument("--ramdisk", type=Path,
                    default=REPO / "artifacts/boot/initrd-fw.cpio.gz")
    ap.add_argument("--dtb", type=Path,
                    default=REPO / "artifacts/boot/ums512-ezpad-m10.dtb")
    ap.add_argument("--header-cmdline", default="console=ttyS1,115200n8",
                    help="ignored by stock cboot; the real cmdline is in the kernel")
    ap.add_argument("--output", type=Path,
                    default=REPO / "artifacts/stockuboot/boot-v0-avb.img")
    ap.add_argument("--mkbootimg", type=Path,
                    default=REPO / "artifacts/fastbootboot/mkbootimg.py")
    ap.add_argument("--avbtool", type=Path,
                    default=REPO / "ezpad-m10-root/tools/工具包/签名工具/avbtool")
    ap.add_argument("--avb-key", type=Path,
                    default=REPO / "ezpad-m10-root/tools/工具包/签名工具/rsa4096_boot.pem")
    args = ap.parse_args()

    kernel = args.kernel.read_bytes()
    ramdisk = args.ramdisk.read_bytes()
    dtb = args.dtb.read_bytes()

    expected_boot_len = PAGE + pad(len(kernel)) + pad(len(ramdisk))
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "boot.img"
        subprocess.run([
            sys.executable, str(args.mkbootimg),
            "--header_version", "0",
            "--kernel", str(args.kernel),
            "--ramdisk", str(args.ramdisk),
            "--cmdline", args.header_cmdline,
            "--base", "0",
            "--kernel_offset", "0x8000",
            "--ramdisk_offset", "0x5400000",
            "--second_offset", "0",
            "--tags_offset", "0x100",
            "--pagesize", str(PAGE),
            "--os_version", "11.0.0",
            "--os_patch_level", "2021-08",
            "-o", str(tmp),
        ], check=True)

        raw = tmp.read_bytes()
        if len(raw) != expected_boot_len:
            raise SystemExit(
                f"unexpected v0 image size {len(raw)} != {expected_boot_len}"
            )
        if raw[:8] != b"ANDROID!":
            raise SystemExit("bad boot image magic")

        dt_table = make_legacy_dt_table(dtb)
        tmp.write_bytes(raw + dt_table)

        subprocess.run([
            sys.executable, str(args.avbtool), "add_hash_footer",
            "--image", str(tmp),
            "--partition_size", str(PARTITION_SIZE),
            "--partition_name", "boot",
            "--key", str(args.avb_key),
            "--algorithm", "SHA256_RSA4096",
            "--rollback_index", "0",
            "--rollback_index_location", "0",
            "--salt", AVB_SALT,
            "--prop", f"com.android.build.boot.fingerprint:{AVB_FINGERPRINT}",
            "--prop", "com.android.build.boot.os_version:11",
        ], check=True)

        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(tmp.read_bytes())

    print(f"wrote {args.output} ({args.output.stat().st_size} bytes)")
    print(f"boot contents: kernel {len(kernel)} + ramdisk {len(ramdisk)} "
          f"+ dt_table {len(dt_table)} = {expected_boot_len + len(dt_table)} bytes")
    print(f"legacy dt_table: magic=0x{LEGACY_DT_MAGIC:x} version={LEGACY_DT_VERSION} "
          f"platform_id={DT_PLATFORM_ID} hardware_id={DT_HARDWARE_ID} "
          f"soc_rev=0x{DT_SOC_VER:x} fdt_offset={ENTRY_SIZE + 12}")


if __name__ == "__main__":
    main()
