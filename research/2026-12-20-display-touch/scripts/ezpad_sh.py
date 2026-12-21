#!/usr/bin/env python3
import os, sys, time, re, select

dev = '/dev/cu.usbmodem14301'
log = '<workspace>/artifacts/logs/linux-boot-serial.log'
cmd = sys.argv[1]
timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 15.0
marker = '__EZPAD_DONE_%d__' % int(time.time() * 1000 % 1000000)
start = os.path.getsize(log)

fd = os.open(dev, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
os.write(fd, (b'\r' if False else b''))
payload = cmd + '; echo %s $?\n' % marker
# send in small chunks so the gadget serial RX buffer does not drop bytes
for ch in payload.encode():
    os.write(fd, bytes([ch]))
    time.sleep(0.003)
end = time.time() + timeout
buf = b''
while time.time() < end:
    cur = os.path.getsize(log)
    if cur > start:
        with open(log, 'rb') as f:
            f.seek(start)
            buf += f.read(cur - start)
        start = cur
        if marker.encode() in buf:
            # wait a moment for trailing prompt, then read again
            time.sleep(0.15)
            cur = os.path.getsize(log)
            if cur > start:
                with open(log, 'rb') as f:
                    f.seek(start)
                    buf += f.read(cur - start)
                start = cur
            break
    time.sleep(0.05)
else:
    pass
os.close(fd)

text = buf.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n')
# strip ANSI CSI / OSC sequences
text = re.sub(r'\x1b\[[0-9;?]*[ -/]*[@-~]', '', text)
text = re.sub(r'\x1b\][^\x07]*\x07', '', text)
lines_out = []
done_code = None
for ln in text.split('\n'):
    m = re.search(r'^__EZPAD_DONE_\d+__ (\d+)\s*$', ln.strip())
    if m:
        done_code = int(m.group(1))
        break
    lines_out.append(ln)
# remove echoed command line(s) containing marker
lines_out = [ln for ln in lines_out if not ('echo __EZPAD_DONE_' in ln)]
if lines_out and lines_out[0].strip().endswith(cmd.strip()):
    lines_out = lines_out[1:]
s = '\n'.join(lines_out).strip('\n')
if done_code is None:
    s += '\n[helper: marker not found / timeout]'
elif done_code != 0:
    s += '\n[helper: remote exit code %d]' % done_code
sys.stdout.write(s + '\n')
