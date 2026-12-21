#!/bin/bash
# Flash a verified boot_b image from the running Linux system (no BROM needed).
# Usage: ezpad-flash-bootb /path/to/boot-v0-avb.img
set -euo pipefail
IMG="${1:?usage: ezpad-flash-bootb <boot-v0-avb.img>}"
BOOTB=/dev/disk/by-partlabel/boot_b
SIZE=$(stat -c %s "$IMG")
[ "$SIZE" = 67108864 ] || { echo "bad image size: $SIZE" >&2; exit 1; }
EXPECT=$(sha256sum "$IMG" | awk '{print $1}')
CUR=$(sha256sum "$BOOTB" | awk '{print $1}')
echo "boot_b current: $CUR"
echo "boot_b target : $EXPECT"
if [ "$CUR" = "$EXPECT" ]; then
    echo "boot_b already matches target"
    exit 0
fi
BK="/root/boot_b-backup-$CUR.img"
if [ ! -f "$BK" ]; then
    echo "backing up current boot_b to $BK"
    dd if="$BOOTB" of="$BK" bs=4M status=none
fi
dd if="$IMG" of="$BOOTB" bs=4M conv=fsync status=none
sync
GOT=$(sha256sum "$BOOTB" | awk '{print $1}')
if [ "$GOT" != "$EXPECT" ]; then
    echo "BOOT_B WRITE VERIFY FAILED: got $GOT expected $EXPECT" >&2
    exit 1
fi
echo "BOOT_B WRITE VERIFIED: $GOT"
