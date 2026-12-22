#!/usr/bin/env python3
# Minimal Trusty TIPC client for the Unisoc kernelbootcp TA.
import fcntl, os, select, struct, sys

DEV = '/dev/trusty-ipc-dev0'
PORT = b'com.android.trusty.kernelbootcp\0'
TIPC_IOC_CONNECT = 0x40087280  # _IOW('r', 0x80, char *)

def connect():
    fd = os.open(DEV, os.O_RDWR)
    fcntl.ioctl(fd, TIPC_IOC_CONNECT, PORT)
    return fd

def call(fd, cmd, payload=b'', timeout=10.0):
    msg = struct.pack('<I', cmd) + payload
    os.write(fd, msg)
    r, _, _ = select.select([fd], [], [], timeout)
    if not r:
        raise TimeoutError('no response from TA cmd %d' % cmd)
    resp = os.read(fd, 4096)
    return resp

def make_table(entries, flags=0, is_packed=0):
    t = bytearray(0x240)
    for i, (addr, length, maplen) in enumerate(entries):
        off = i * 0x70
        struct.pack_into('<QII', t, off, addr, length, maplen)
    struct.pack_into('<II', t, 0x230, flags, is_packed)
    return bytes(t)

DEFAULT_ENTRIES = [
    (0x8b000000, 0x1380000, 0x1380000),  # modem
    (0x89aa8000, 0x0b00000, 0x0b00000),  # ldsp
    (0x89620000, 0x0440000, 0x0440000),  # gdsp
    (0x88040000, 0x0200000, 0x0200000),  # pm_sys
    (0x8dc00000, 0x0100000, 0x0100000),  # cdsp
]

def dump(name, resp):
    print('%s: len=%d' % (name, len(resp)))
    print(resp[:64].hex(' '))
    if len(resp) >= 8:
        vals = struct.unpack_from('<%dI' % (len(resp) // 4), resp, 0)
        print('u32:', [hex(x) for x in vals[:8]])

def main():
    if len(sys.argv) < 2:
        print('usage: tipc_kbc.py probe | verify [flags is_packed] | unlock [flags is_packed] | cmd <n> [hexpayload]')
        return 1
    cmd = sys.argv[1]
    fd = connect()
    print('connected to port')
    if cmd == 'probe':
        print('connect ok')
    elif cmd in ('verify', 'unlock'):
        n = 0 if cmd == 'verify' else 2
        if len(sys.argv) > 2 and os.path.exists(sys.argv[2]):
            t = open(sys.argv[2], 'rb').read()
        else:
            flags = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0
            is_packed = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0
            t = make_table(DEFAULT_ENTRIES, flags, is_packed)
        resp = call(fd, n, t)
        dump(cmd, resp)
    elif cmd == 'cmd':
        n = int(sys.argv[2], 0)
        payload = bytes.fromhex(sys.argv[3]) if len(sys.argv) > 3 else b''
        resp = call(fd, n, payload)
        dump('cmd%d' % n, resp)
    else:
        print('unknown command')
        return 1
    os.close(fd)
    return 0

if __name__ == '__main__':
    sys.exit(main())
