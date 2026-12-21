import os, mmap, struct, time
fd=os.open('/dev/mem', os.O_RDWR|os.O_SYNC)
dpu=mmap.mmap(fd,0x1000,mmap.MAP_SHARED,mmap.PROT_READ|mmap.PROT_WRITE,offset=0x20300000)
dsi=mmap.mmap(fd,0x1000,mmap.MAP_SHARED,mmap.PROT_READ|mmap.PROT_WRITE,offset=0x20400000)
rd=lambda m,o: struct.unpack_from('<I',m,o)[0]
wr=lambda m,o,v: struct.pack_into('<I',m,o,v)
print('before DPI_CTRL=%x DSI_MODE=%x PHY=%x' % (rd(dpu,0x1f0), rd(dsi,0x18), rd(dsi,0x9c)))
wr(dpu,0x1f0, rd(dpu,0x1f0)|0x10000)
wr(dsi,0x18, rd(dsi,0x18)|0x2)
time.sleep(1.0)
phy=rd(dsi,0x9c)
print('after  DPI_CTRL=%x DSI_MODE=%x PHY=%x' % (rd(dpu,0x1f0), rd(dsi,0x18), phy))
if (phy & 0x30) == 0x30:
    wr(dpu,0x1f0, rd(dpu,0x1f0)&~0x10000)
    wr(dsi,0x18, rd(dsi,0x18)&~0x2)
    time.sleep(0.5)
    print('reverted DPI_CTRL=%x DSI_MODE=%x PHY=%x' % (rd(dpu,0x1f0), rd(dsi,0x18), rd(dsi,0x9c)))
else:
    print('left enabled')
