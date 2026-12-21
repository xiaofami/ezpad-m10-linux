import os,mmap,struct,time
fd=os.open('/dev/mem',os.O_RDWR|os.O_SYNC)
m=mmap.mmap(fd,4096,1,3,offset=0x20300000)
g=lambda o:struct.unpack_from('<I',m,o)[0]
p=lambda o,v:struct.pack_into('<I',m,o,v)
print('before ctrl=%x cfg2=%x' % (g(4),g(0x10)))
p(0x10,0)
p(4,g(4)|4)
time.sleep(0.5)
print('after  ctrl=%x cfg2=%x' % (g(4),g(0x10)))
