#!/usr/bin/env python3
import os, sys, termios, time, select, argparse
ap=argparse.ArgumentParser()
ap.add_argument('--dev', default='/dev/cu.usbmodem14101')
ap.add_argument('--send', default='')
ap.add_argument('--wait', type=float, default=3.0)
ap.add_argument('--raw', action='store_true')
a=ap.parse_args()
fd=os.open(a.dev, os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
attrs=termios.tcgetattr(fd)
# raw settings
iflag, oflag, cflag, lflag = attrs[0],attrs[1],attrs[2],attrs[3]
iflag &= ~(termios.IGNBRK|termios.BRKINT|termios.PARMRK|termios.ISTRIP|termios.INLCR|termios.IGNCR|termios.ICRNL|termios.IXON|termios.IXOFF|termios.IXANY)
oflag &= ~termios.OPOST
lflag &= ~(termios.ECHO|termios.ECHONL|termios.ICANON|termios.ISIG|termios.IEXTEN)
cflag &= ~(termios.CSIZE|termios.PARENB|termios.CRTSCTS)
cflag |= termios.CS8|termios.CREAD|termios.CLOCAL
attrs[0],attrs[1],attrs[2],attrs[3]=iflag,oflag,cflag,lflag
attrs[4]=attrs[5]=termios.B115200
termios.tcsetattr(fd, termios.TCSANOW, attrs)
# drain
time.sleep(0.2)
while True:
 r,_,_=select.select([fd],[],[],0)
 if not r: break
 try: os.read(fd,4096)
 except OSError: break
if a.send:
 data=a.send.encode().decode('unicode_escape').encode()
 os.write(fd,data)
end=time.time()+a.wait
buf=b''
while time.time()<end:
 r,_,_=select.select([fd],[],[],0.2)
 if r:
  try:
   chunk=os.read(fd,4096)
   if not chunk: break
   buf+=chunk
  except OSError: break
os.close(fd)
if a.raw:
 sys.stdout.buffer.write(buf)
else:
 sys.stdout.write(buf.decode('utf-8','replace'))
