#!/usr/bin/env python3
"""Push a file to the EZpad M10 serial console (ttyGS0), verified, no BROM.

Usage: ezpad_push.py LOCAL REMOTE [--no-gzip]

The file is gzip-compressed and split into 1 MiB compressed chunks.  Each chunk
is sent as raw base64 through a raw-mode ttyGS0 (`head -c N | base64 -d`) and
verified by sha256 on the device; a failed chunk is retried.  Chunks are then
concatenated, decompressed to REMOTE, and the final sha256 is checked.

This is slower than a USB mass-storage gadget (roughly 80-90 KB/s, so ~4-5 min
for a 64 MiB boot image) but uses the existing serial console only and is
resilient to the occasional dropped byte on the gadget TTY.
"""
import base64
import gzip
import hashlib
import os
import re
import select
import sys
import termios
import time

DEV = os.environ.get('EZSER', '/dev/cu.usbmodem14301')
CHUNK = 512
DELAY = 0.007
PART_SIZE = 1024 * 1024
RETRIES = 6


def open_raw():
    fd = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    a = termios.tcgetattr(fd)
    iflag, oflag, cflag, lflag = a[0], a[1], a[2], a[3]
    iflag &= ~(termios.IGNBRK | termios.BRKINT | termios.PARMRK |
               termios.ISTRIP | termios.INLCR | termios.IGNCR |
               termios.ICRNL | termios.IXON | termios.IXOFF | termios.IXANY)
    oflag &= ~termios.OPOST
    lflag &= ~(termios.ECHO | termios.ECHONL | termios.ICANON |
               termios.ISIG | termios.IEXTEN)
    cflag &= ~(termios.CSIZE | termios.PARENB | termios.CRTSCTS)
    cflag |= termios.CS8 | termios.CREAD | termios.CLOCAL
    a[0], a[1], a[2], a[3] = iflag, oflag, cflag, lflag
    a[4] = a[5] = termios.B115200
    termios.tcsetattr(fd, termios.TCSANOW, a)
    time.sleep(0.1)
    drain(fd, 0.05)
    return fd


def drain(fd, wait):
    end = time.time() + wait
    out = b''
    while True:
        r, _, _ = select.select([fd], [], [], 0.02)
        if not r:
            if time.time() >= end:
                break
            continue
        try:
            d = os.read(fd, 65536)
        except OSError:
            break
        if d:
            out += d
            if b'__EZPAD_SYNC__' in out or b'__PART_' in out:
                break
    return out


def send_paced(fd, data):
    for i in range(0, len(data), CHUNK):
        b = data[i:i + CHUNK]
        while True:
            try:
                os.write(fd, b)
                break
            except BlockingIOError:
                select.select([], [fd], [], 0.05)
        time.sleep(DELAY)


def run_cmd(fd, cmd, timeout=20.0):
    os.write(fd, cmd.encode() + b'\n')
    time.sleep(0.1)
    out = b''
    end = time.time() + timeout
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.02)
        if not r:
            continue
        try:
            d = os.read(fd, 65536)
        except OSError:
            break
        if not d:
            continue
        out += d
        # command is echoed once; wait for the marker to appear at least twice
        if out.count(b'__EZPAD_SYNC__') >= 2:
            time.sleep(0.1)
            break
    return out.decode('utf-8', 'replace')


def send_raw_cmd(fd, cmd, b64, rdymark, timeout=40.0):
    """Wait for rdymark (printed after stty raw), then send exactly len(b64) bytes."""
    os.write(fd, cmd.encode() + b'\n')
    out = b''
    end = time.time() + 10.0
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.05)
        if not r:
            continue
        try:
            d = os.read(fd, 65536)
        except OSError:
            break
        if d:
            out += d
            if out.count(rdymark.encode()) >= 2:
                break
    else:
        return out.decode('utf-8', 'replace')
    send_paced(fd, b64)
    out += drain(fd, timeout)
    return out.decode('utf-8', 'replace')


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    local, remote = sys.argv[1], sys.argv[2]
    use_gzip = '--no-gzip' not in sys.argv
    resume = '--resume' in sys.argv
    raw = open(local, 'rb').read()
    want = hashlib.sha256(raw).hexdigest()
    comp = gzip.compress(raw, compresslevel=6) if use_gzip else raw
    parts = [comp[i:i + PART_SIZE] for i in range(0, len(comp), PART_SIZE)]
    tag = hashlib.sha1(remote.encode()).hexdigest()[:8]
    work = '/tmp/.ezpush-' + tag
    fd = open_raw()
    try:
        have = {}
        if resume:
            out = run_cmd(fd, "sha256sum '%s'/p* 2>/dev/null; echo __EZPAD_SYNC__" % work)
            for h, p in re.findall(r'([0-9a-f]{64})\s+%s/p(\d+)' % re.escape(work), out):
                have[int(p)] = h
        else:
            run_cmd(fd, "rm -rf '%s'; mkdir -p '%s'" % (work, work))
        t0 = time.time()
        for idx, part in enumerate(parts):
            want_p = hashlib.sha256(part).hexdigest()
            if have.get(idx) == want_p:
                print('chunk %d/%d already present, skipping' % (idx + 1, len(parts)),
                      flush=True)
                continue
            b64 = base64.b64encode(part)
            pfile = '%s/p%d' % (work, idx)
            marker = '__PART_%d__' % idx
            ok = False
            for attempt in range(RETRIES):
                if attempt:
                    drain(fd, 0.3)
                rdy = '__RDY_%d_%d__' % (idx, attempt)
                # min 0 time 10: make a short read timeout abort a byte-starved
                # head instead of leaving it alive to eat the next command.
                cmd = ("stty raw -echo min 0 time 10; echo %s; "
                       "head -c %d | base64 -d > '%s'; "
                       "stty sane; sha256sum '%s'; echo %s" %
                       (rdy, len(b64), pfile, pfile, marker))
                out = send_raw_cmd(fd, cmd, b64, rdy)
                m = re.search(r'([0-9a-f]{64})\s+' + re.escape(pfile), out)
                got = m.group(1) if m else ''
                if got == want_p:
                    ok = True
                    break
                # drain anything left from a partially consumed pipeline
                time.sleep(0.2)
                drain(fd, 0.5)
            if not ok:
                raise SystemExit('chunk %d/%d failed after %d attempts' %
                                 (idx + 1, len(parts), RETRIES))
            print('chunk %d/%d ok (%d bytes, %.1fs elapsed)' %
                  (idx + 1, len(parts), len(part), time.time() - t0), flush=True)
        cat_files = ' '.join("'%s/p%d'" % (work, i) for i in range(len(parts)))
        if use_gzip:
            finish = ("cat %s > '%s/gz'; "
                      "gzip -dc '%s/gz' > '%s.tmp' && mv '%s.tmp' '%s'; "
                      "rm -rf '%s'; sync; sha256sum '%s'; echo __EZPAD_SYNC__" %
                      (cat_files, work, work, remote, remote, remote, work,
                       remote))
        else:
            finish = ("cat %s > '%s.tmp' && mv '%s.tmp' '%s'; "
                      "rm -rf '%s'; sync; sha256sum '%s'; echo __EZPAD_SYNC__" %
                      (cat_files, remote, remote, remote, work, remote))
        out = run_cmd(fd, finish, timeout=30.0)
        hashes = re.findall(r'\b([0-9a-f]{64})\b\s+' + re.escape(remote), out)
        got = hashes[-1] if hashes else ''
        print('sent %d bytes (%d compressed, %d chunks) in %.1fs; '
              'sha256 local=%s remote=%s' %
              (len(raw), len(comp), len(parts), time.time() - t0, want,
               got or '<missing>'))
        if got != want:
            raise SystemExit(1)
    finally:
        os.close(fd)


if __name__ == '__main__':
    main()
