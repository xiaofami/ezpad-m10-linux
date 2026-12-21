import os,mmap,struct,time
fd=os.open('/dev/mem',os.O_RDWR|os.O_SYNC)
d=mmap.mmap(fd,4096,1,3,offset=0x20300000)
s=mmap.mmap(fd,4096,1,3,offset=0x20400000)
g=lambda m,o:struct.unpack_from('<I',m,o)[0]
p=lambda m,o,v:struct.pack_into('<I',m,o,v)
def upd(): p(d,4,g(d,4)|4); time.sleep(0.2)
print('before dpictrl=%x dsimode=%x phy=%x' % (g(d,0x1f0),g(s,0x18),g(s,0x9c)))
p(d,0x1f0,g(d,0x1f0)|0x10000); upd(); p(s,0x18,g(s,0x18)|2); time.sleep(1.0)
phy=g(s,0x9c)
print('after  dpictrl=%x dsimode=%x phy=%x' % (g(d,0x1f0),g(s,0x18),phy))
if phy == 0x1f32 or g(s,0x18) == 0:
    p(d,0x1f0,g(d,0x1f0)&~0x10000); upd(); p(s,0x18,0); time.sleep(0.5)
    print('reverted dpictrl=%x dsimode=%x phy=%x' % (g(d,0x1f0),g(s,0x18),g(s,0x9c)))
else:
    print('LEFT_ENABLED')
