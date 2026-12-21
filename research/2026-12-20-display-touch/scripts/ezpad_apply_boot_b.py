#!/usr/bin/env python3
import os, struct, zlib, hashlib, base64, sys
DEV = "/dev/mmcblk3p43"
EXPECT = "22d96e91f1d296ecd0b1c51d7cb644183118d3f5bf4244e9213e48e454b0311b"
BLOB = "/tmp/ezpad_patch.z"
BACKUP = "/root/boot_b-old-chunks-16c72d7b.bin"

def sha(b):
    return hashlib.sha256(b).hexdigest()

ue = open("/sys/class/block/mmcblk3p43/uevent").read()
sz = int(open("/sys/class/block/mmcblk3p43/size").read())
assert "PARTNAME=boot_b" in ue, ue
assert sz == 131072, sz

blob = zlib.decompress(open(BLOB, "rb").read())
chunks = []
pos = 0
while pos < len(blob):
    off, ln = struct.unpack_from("<QI", blob, pos); pos += 12
    data = blob[pos:pos+ln]; pos += ln
    chunks.append((off, data))
assert pos == len(blob)

fd = os.open(DEV, os.O_RDWR)
try:
    old = []
    for off, data in chunks:
        os.lseek(fd, off, os.SEEK_SET)
        cur = os.pread(fd, len(data), off)
        assert len(cur) == len(data)
        old.append(cur)
    # save old chunks for rollback
    with open(BACKUP, "wb") as f:
        for (off, data), cur in zip(chunks, old):
            f.write(struct.pack("<QI", off, len(cur)))
            f.write(cur)
    for off, data in chunks:
        os.lseek(fd, off, os.SEEK_SET)
        n = os.write(fd, data)
        assert n == len(data), n
    os.fsync(fd)
    os.lseek(fd, 0, os.SEEK_SET)
    h = hashlib.sha256()
    total = 0
    while True:
        b = os.read(fd, 4*1024*1024)
        if not b:
            break
        h.update(b); total += len(b)
finally:
    os.close(fd)
got = h.hexdigest()
miscfd = os.open("/dev/mmcblk3p3", os.O_RDONLY)
try:
    mh = hashlib.sha256()
    while True:
        b = os.read(miscfd, 1024*1024)
        if not b:
            break
        mh.update(b)
finally:
    os.close(miscfd)
print("boot_b readback:", got, "bytes", total)
print("boot_b expected:", EXPECT)
print("misc readback:", mh.hexdigest())
if got == EXPECT and mh.hexdigest() == "cad477bfb3718212b7f6534d8e07d8e18ffdfb36f8de7b723f006fbf93a9c6b1":
    print("BOOT_B_UPDATED_VERIFIED: NEW DTB ACTIVE ON NEXT REBOOT; MISC UNTOUCHED")
else:
    print("BOOT_B_UPDATE_FAILED - old chunks saved in", BACKUP)
    sys.exit(1)
