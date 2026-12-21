#!/usr/bin/env python3
"""Build the EZpad M10 SD card image (GPT + uboot + FAT boot + ext4 rootfs).

Layout (512-byte sectors):
  LBA     2048 ..    34815  p1 "uboot"   16 MiB   DHTB-wrapped U-Boot (raw)
  LBA    34816 ..   559103  p2 "bootfs"  256 MiB  FAT32: Image.uimg, initrd, dtb, extlinux
  LBA   559104 .. 17336319  p3 "rootfs"   8 GiB   ext4: Debian 13 trixie + our modules/fw
  LBA 17336320 .. 17338367  GPT backup + tail padding
"""
import os, struct, sys, uuid, zlib

BASE = sys.argv[1] if len(sys.argv) > 1 else '<workspace>'
ART = os.path.join(BASE, 'artifacts')
OUT = os.path.join(BASE, 'sd-card', 'ezpad-m10-debian13-sd.img')

SECTOR = 512
P1_START, P1_COUNT = 2048, 32768                 # 16 MiB
P2_START, P2_COUNT = P1_START + P1_COUNT, 524288 # 256 MiB
P3_START, P3_COUNT = P2_START + P2_COUNT, 16777216  # 8 GiB
TOTAL = P3_START + P3_COUNT + 2048

P3_PARTUUID = '6e7a4d2c-1b3f-4a5e-9c8d-0f1e2d3c4b5a'
LINUX_DATA = uuid.UUID('0FC63DAF-8483-4772-8E79-3D69D8477DE4')
P1_UUID = uuid.UUID('a1b2c3d4-0001-4000-8000-000000000001')
P2_UUID = uuid.UUID('a1b2c3d4-0002-4000-8000-000000000002')
P3_UUID = uuid.UUID(P3_PARTUUID)
DISK_UUID = uuid.UUID('a1b2c3d4-0000-4000-8000-000000000000')


def crc32(b):
    return zlib.crc32(b) & 0xffffffff


def gpt_entry(name, type_uuid, part_uuid, first, last, attrs=0):
    e = bytearray(128)
    e[0:16] = type_uuid.bytes_le
    e[16:32] = part_uuid.bytes_le
    struct.pack_into('<QQQ', e, 32, first, last, attrs)
    n = name.encode('utf-16-le')
    e[56:56 + len(n)] = n
    return bytes(e)


def build_entries():
    ents = bytearray(128 * 128)
    def put(i, ent):
        ents[i * 128:(i + 1) * 128] = ent
    put(0, gpt_entry('uboot', LINUX_DATA, P1_UUID, P1_START, P1_START + P1_COUNT - 1))
    put(1, gpt_entry('bootfs', LINUX_DATA, P2_UUID, P2_START, P2_START + P2_COUNT - 1))
    put(2, gpt_entry('rootfs', LINUX_DATA, P3_UUID, P3_START, P3_START + P3_COUNT - 1))
    return bytes(ents)


def gpt_header(entries_crc, current_lba, backup_lba, entry_lba, last_usable):
    h = bytearray(92)
    h[0:8] = b'EFI PART'
    struct.pack_into('<I', h, 8, 0x00010000)      # revision
    struct.pack_into('<I', h, 12, 92)             # header size
    struct.pack_into('<I', h, 16, 0)              # crc placeholder
    struct.pack_into('<I', h, 20, 0)              # reserved
    struct.pack_into('<Q', h, 24, current_lba)
    struct.pack_into('<Q', h, 32, backup_lba)
    struct.pack_into('<Q', h, 40, 34)             # first usable
    struct.pack_into('<Q', h, 48, last_usable)
    h[56:72] = DISK_UUID.bytes_le
    struct.pack_into('<Q', h, 72, entry_lba)
    struct.pack_into('<I', h, 80, 128)            # entries
    struct.pack_into('<I', h, 84, 128)            # entry size
    struct.pack_into('<I', h, 88, entries_crc)
    struct.pack_into('<I', h, 16, crc32(h))
    return bytes(h)


def protective_mbr(total):
    mbr = bytearray(512)
    # partition entry 1 at offset 446
    struct.pack_into('<B3sB3sII', mbr, 446, 0, b'\x00\x02\x00', 0xEE, b'\xff\xff\xff',
                     1, min(total - 1, 0xFFFFFFFF))
    mbr[510:512] = b'\x55\xaa'
    return bytes(mbr)


def main():
    entries = build_entries()
    ecrc = crc32(entries)
    last_usable = TOTAL - 34
    primary = gpt_header(ecrc, 1, TOTAL - 1, 2, last_usable)
    backup = gpt_header(ecrc, TOTAL - 1, 1, TOTAL - 33, last_usable)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    print('creating', OUT, 'total', TOTAL, 'sectors =', TOTAL * SECTOR // 1024 // 1024, 'MiB')
    with open(OUT, 'wb') as f:
        f.truncate(TOTAL * SECTOR)
        f.seek(0)
        f.write(protective_mbr(TOTAL))
        f.seek(1 * SECTOR); f.write(primary)
        f.seek(2 * SECTOR); f.write(entries)
        f.seek((TOTAL - 33) * SECTOR); f.write(entries)
        f.seek((TOTAL - 1) * SECTOR); f.write(backup)

        def putfile(path, lba, maxbytes=None):
            print('  writing', os.path.basename(path), 'at LBA', lba)
            f.seek(lba * SECTOR)
            with open(path, 'rb') as src:
                n = 0
                while True:
                    b = src.read(8 * 1024 * 1024)
                    if not b:
                        break
                    if maxbytes and n + len(b) > maxbytes:
                        b = b[:maxbytes - n]
                    f.write(b); n += len(b)
                    if maxbytes and n >= maxbytes:
                        break
            return n

        n1 = putfile(os.path.join(ART, 'uboot_dhtb.img'), P1_START, P1_COUNT * SECTOR)
        n2 = putfile(os.path.join(ART, 'boot.fat'), P2_START, P2_COUNT * SECTOR)
        n3 = putfile(os.path.join(BASE, 'rootfs-mod.img'), P3_START, P3_COUNT * SECTOR)
        print('  sizes: uboot', n1, 'boot', n2, 'rootfs', n3)
    print('done', OUT)


if __name__ == '__main__':
    main()
