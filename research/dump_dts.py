#!/usr/bin/env python3
"""把 DTB 反编译成 DTS 文本。"""
import sys, os
from pyfdt.pyfdt import FdtBlobParse

DST = '<workspace>/research/dts'
os.makedirs(DST, exist_ok=True)

files = sys.argv[1:] or [
    'boot_a/dtb_real.dtb',
    'dtbo/dtbo_00.dtb', 'dtbo/dtbo_01.dtb', 'dtbo/dtbo_02.dtb',
]
for f in files:
    path = f if os.path.isabs(f) else os.path.join('<workspace>/research', f)
    if not os.path.exists(path):
        print('SKIP', f); continue
    try:
        fdt = FdtBlobParse(open(path, 'rb')).to_fdt()
        out = os.path.join(DST, os.path.basename(path) + '.dts')
        text = fdt.to_dts()
        open(out, 'w').write(text)
        print(os.path.basename(path), '->', out, len(text), 'bytes')
    except Exception as e:
        print('FAIL', f, repr(e))
