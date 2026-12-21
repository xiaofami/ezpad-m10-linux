import os, mmap, struct
def dump(name, base, offs):
    fd=os.open('/dev/mem', os.O_RDONLY|os.O_SYNC)
    m=mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=base)
    print('===',name,hex(base))
    for k,o in offs:
        v=struct.unpack_from('<I',m,o)[0]
        print('%-18s %04x = %08x' % (k,o,v))
    m.close(); os.close(fd)
dump('DPU',0x20300000,[('CTRL',0x04),('CFG0',0x08),('CFG1',0x0c),('CFG2',0x10),('PANEL_SIZE',0x20),('BLEND_SIZE',0x24),('LAY_BASE0',0x30),('LAY_CTRL',0x40),('LAY_SIZE',0x44),('LAY_PITCH',0x48),('LAY_POS',0x4c),('LAY_CROP_START',0x5c),('DPI_CTRL',0x1f0),('DPI_H_TIMING',0x1f4),('DPI_V_TIMING',0x1f8)])
dump('DSI',0x20400000,[('DSI_MODE_CFG',0x18),('DPI_VIDEO_FORMAT',0x20),('VIDEO_PKT_CONFIG',0x24),('VIDEO_LINE_HBLK',0x28),('VIDEO_LINE_TIME',0x2c),('VIDEO_VBLK_LINES',0x30),('VIDEO_VACTIVE',0x34),('VID_MODE_CFG',0x38),('PHY_STATUS',0xb0),('PHY_TST_CTRL0',0xa0)])
