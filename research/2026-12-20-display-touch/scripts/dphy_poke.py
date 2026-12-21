import mmap, os, struct, time
base=0x20400000
fd=os.open('/dev/mem', os.O_RDWR|os.O_SYNC)
mm=mmap.mmap(fd,0x1000,offset=base)
def rd(off): return struct.unpack_from('<I',mm,off)[0]
def wr(off,val): struct.pack_into('<I',mm,off,val & 0xffffffff)
def upd(off,mask,val):
    r=rd(off); wr(off,(r & ~mask) | (val & mask))
def tst_write(reg,val):
    upd(0xF4, 1<<16, 1<<16)
    upd(0xF4, 0xff, reg)
    upd(0xF0, 1<<1, 1<<1)
    upd(0xF0, 1<<1, 0)
    upd(0xF4, 1<<16, 0)
    upd(0xF4, 0xff, val)
    upd(0xF0, 1<<1, 1<<1)
    upd(0xF0, 1<<1, 0)
def tst_read(reg):
    upd(0xF4, 1<<16, 1<<16)
    upd(0xF4, 0xff, reg)
    upd(0xF0, 1<<1, 1<<1)
    upd(0xF0, 1<<1, 0)
    upd(0xF4, 1<<16, 0)
    time.sleep(0.001)
    return (rd(0xF4)>>8)&0xff
print('before 0x25=',hex(tst_read(0x25)))
tst_write(0x25, 7)
print('after 0x25=',hex(tst_read(0x25)))
