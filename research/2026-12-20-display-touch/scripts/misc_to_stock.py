import os,hashlib
DEV="/dev/mmcblk3p3"
assert "PARTNAME=misc" in open("/sys/class/block/mmcblk3p3/uevent").read()
assert int(open("/sys/class/block/mmcblk3p3/size").read())==2048
fd=os.open(DEV,os.O_RDWR)
os.lseek(fd,0x800,os.SEEK_SET)
assert os.write(fd,bytes.fromhex("5f6100004243414201020000ff000f0000000000000000000000000096b18d84"))==32
os.fsync(fd)
os.lseek(fd,0,os.SEEK_SET)
d=os.read(fd,1048576)
os.close(fd)
got=hashlib.sha256(d).hexdigest()
print("misc sha256:",got)
print("EXPECTED:", "53921b77dcd7c2431ed334895ed8664c6e4d54b6660757a47d9f3f737ffe9477")
print("MISC_STOCK_OK" if got=="53921b77dcd7c2431ed334895ed8664c6e4d54b6660757a47d9f3f737ffe9477" else "MISC_STOCK_MISMATCH")
