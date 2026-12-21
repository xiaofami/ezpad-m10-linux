#!/usr/bin/env python3
import os, sys, time, re, select, termios

dev = os.environ.get('EZSER', '/dev/cu.usbmodem14301')
cmd = sys.argv[1]
timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
marker = '__EZPAD_DONE_%d__' % int(time.time() * 1000 % 1000000)
fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
attrs = termios.tcgetattr(fd)
iflag, oflag, cflag, lflag = attrs[0], attrs[1], attrs[2], attrs[3]
iflag &= ~(termios.IGNBRK | termios.BRKINT | termios.PARMRK | termios.ISTRIP |
           termios.INLCR | termios.IGNCR | termios.ICRNL | termios.IXON |
           termios.IXOFF | termios.IXANY)
oflag &= ~termios.OPOST
lflag &= ~(termios.ECHO | termios.ECHONL | termios.ICANON | termios.ISIG | termios.IEXTEN)
cflag &= ~(termios.CSIZE | termios.PARENB | termios.CRTSCTS)
cflag |= termios.CS8 | termios.CREAD | termios.CLOCAL
attrs[0], attrs[1], attrs[2], attrs[3] = iflag, oflag, cflag, lflag
attrs[4] = attrs[5] = termios.B115200
termios.tcsetattr(fd, termios.TCSANOW, attrs)
# drain
end = time.time() + 0.3
while time.time() < end:
    r, _, _ = select.select([fd], [], [], 0.05)
    if r:
        try: os.read(fd, 65536)
        except OSError: pass
payload = cmd + '; echo %s $?\n' % marker
for ch in payload.encode():
    os.write(fd, bytes([ch])); time.sleep(0.004)
buf = b''
end = time.time() + timeout
done = None
while time.time() < end:
    r, _, _ = select.select([fd], [], [], 0.1)
    if not r: continue
    try: d = os.read(fd, 65536)
    except OSError: continue
    if not d: continue
    buf += d
    m = re.search(rb'__EZPAD_DONE_\d+__ (\d+)', buf)
    if m:
        done = int(m.group(1))
        time.sleep(0.15)
        while True:
            r, _, _ = select.select([fd], [], [], 0.05)
            if not r: break
            try:
                d = os.read(fd, 65536)
                if d: buf += d
            except OSError: break
        break
os.close(fd)
text = buf.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n')
text = re.sub(r'\x1b\[[0-9;?]*[ -/]*[@-~]', '', text)
text = re.sub(r'\x1b\][^\x07]*\x07', '', text)
lines = [l for l in text.split('\n') if '__EZPAD_DONE_' not in l]
if lines and lines[0].strip().endswith(cmd.strip()):
    lines = lines[1:]
print('\n'.join(lines).strip('\n'))
if done is None:
    print('[timeout: marker not found]')
elif done != 0:
    print('[exit code %d]' % done)
