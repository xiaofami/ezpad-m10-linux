import mmap, os, struct
fd=os.open('/dev/fb0', os.O_RDWR)
m=mmap.mmap(fd, 4800*1920, mmap.MAP_SHARED, mmap.PROT_READ|mmap.PROT_WRITE)
W,H=1200,1920
# black
m[:] = b'\x00' * (4800*1920)
def rect(x,y,w,h,color):
    row = struct.pack('<I', color) * w
    for yy in range(y, y+h):
        off = yy*4800 + x*4
        m[off:off+w*4] = row
rect(0,0,150,150,0x0000FF00)        # green top-left
rect(450,810,300,300,0x00FF0000)    # red center
rect(1050,1770,150,150,0x000000FF)  # blue bottom-right
m.flush()
m.close(); os.close(fd)
print('drawn')
