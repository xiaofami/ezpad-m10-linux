import os
W,H=1200,1920
bands=[(0,0,0,0),(255,255,255,0),(128,128,128,0),(64,64,64,0),(192,192,192,0),(0,0,255,0),(0,255,0,0),(255,0,0,0)]
f=open('/dev/fb0','r+b',buffering=0)
bh=H//len(bands)
for c in bands:
    f.write(bytes(c)*(W*bh))
f.close()
