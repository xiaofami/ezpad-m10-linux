import os,mmap,struct,sys
base=int(sys.argv[1],0); off=int(sys.argv[2],0); val=int(sys.argv[3],0)
fd=os.open('/dev/mem',os.O_RDWR|os.O_SYNC)
m=mmap.mmap(fd,4096,mmap.MAP_SHARED,mmap.PROT_READ|mmap.PROT_WRITE,offset=base)
old=struct.unpack_from('<I',m,off)[0]
struct.pack_into('<I',m,off,val)
new=struct.unpack_from('<I',m,off)[0]
print('reg %x %x: %x -> %x' % (base,off,old,new))
