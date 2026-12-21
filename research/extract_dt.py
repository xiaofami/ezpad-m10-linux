#!/usr/bin/env python3
"""从展锐 boot/vendor_boot/dtbo 镜像中提取 DTB blob。"""
import struct, os

DST = '<workspace>/research'
BKP = '<workspace>/backup'
MAGIC = b'\xd0\x0d\xfe\xed'


def dtbs_in(data, label):
    found = []
    pos = 0
    while True:
        i = data.find(MAGIC, pos)
        if i < 0:
            break
        if i + 8 <= len(data):
            size = struct.unpack('>I', data[i + 4:i + 8])[0]
            if 64 <= size <= len(data) - i:
                found.append((i, size))
        pos = i + 1
    print(f'{label}: 发现 {len(found)} 个候选 DTB: ' + ', '.join(f'off={o:#x} size={s}' for o, s in found[:12]))
    return found


def dump(data, off, size, path):
    blob = data[off:off + size]
    open(path, 'wb').write(blob)
    print('  写出', path, len(blob))


def main():
    # boot_a 里 magiskboot 已解出 dtb，这里仅确认
    boot_dtb = open(f'{DST}/boot_a/dtb', 'rb').read()
    print('boot_a/dtb:', len(boot_dtb), 'magic ok:', boot_dtb[:4] == MAGIC)

    vb = open(f'{BKP}/vendor_boot_a.img', 'rb').read()
    print('vendor_boot header:', vb[:8], 'size:', len(vb))
    print('  page_size:', struct.unpack('<I', vb[8:12])[0])
    for off, size in dtbs_in(vb, 'vendor_boot_a'):
        dump(vb, off, size, f'{DST}/vendor_boot_a/dtb_{off:x}.dtb')

    dtbo = open(f'{BKP}/dtbo_a.img', 'rb').read()
    magic, total, hsize, esize, count, psize = struct.unpack('>IIIIII', dtbo[:24])
    print(f'dtbo header magic={magic:#x} total={total} hsize={hsize} esize={esize} count={count} page={psize}')
    for n in range(min(count, 40)):
        e = hsize + n * esize
        ds, do, eid, rev = struct.unpack('>IIII', dtbo[e:e + 16])
        off = do
        if ds > 64 and off + ds <= len(dtbo):
            blob = dtbo[off:off + ds]
            if blob[:4] == MAGIC:
                dump(blob, 0, ds, f'{DST}/dtbo/dtbo_{n:02d}.dtb')


if __name__ == '__main__':
    main()
