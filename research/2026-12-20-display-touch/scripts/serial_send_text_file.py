#!/usr/bin/env python3
import os, sys, time, re
dev='/dev/cu.usbmodem14301'
log='<workspace>/artifacts/logs/linux-boot-serial.log'
local, remote = sys.argv[1], sys.argv[2]
timeout=float(sys.argv[3]) if len(sys.argv)>3 else 60.0
tag='__XFER_%d__' % (int(time.time()*1000)%1000000)
lines=open(local,'r').read().splitlines()
payload=["cat > %s <<'EZEOF'" % remote] + lines + ["EZEOF", "echo %s $?" % tag]
start=os.path.getsize(log)
fd=os.open(dev, os.O_WRONLY|os.O_NOCTTY|os.O_NONBLOCK)
for ln in payload:
    data=(ln+'\n').encode()
    off=0
    while off < len(data):
        try:
            off += os.write(fd, data[off:])
        except BlockingIOError:
            time.sleep(0.002)
    # pace roughly at serial line rate (115200 ~ 11.5 kB/s)
    time.sleep(max(0.002, len(data)/9000.0))
os.close(fd)
end=time.time()+timeout
buf=b''
while time.time()<end:
    cur=os.path.getsize(log)
    if cur>start:
        with open(log,'rb') as f:
            f.seek(start); buf += f.read(cur-start)
        start=cur
        m=re.search((tag+r' (\d+)').encode(), buf)
        if m:
            print('xfer remote rc', m.group(1).decode())
            sys.exit(0 if m.group(1)==b'0' else 1)
    time.sleep(0.1)
print('xfer timeout waiting for', tag)
sys.exit(2)
