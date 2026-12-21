#!/usr/bin/env python3
"""Minimal off-mode charging screen for the EZpad M10 (charger.target)."""
import fcntl
import glob
import mmap
import os
import select
import struct
import subprocess
import time

W, H = 1200, 1920
PS = "/sys/class/power_supply"
FGU = PS + "/sc27xx-fgu"
TCPM = PS + "/tcpm-source-psy-sc2730-pd.6.auto"
BQ = PS + "/bq256xx-charger"
BACKLIGHT = "/sys/class/backlight/backlight/brightness"
BRIGHTNESS_ON = 1800
SCREEN_ON_SECONDS = 15.0
LONG_PRESS_SECONDS = 2.0
EVDEV = "/dev/input/event2"
KEY_POWER = 116

GLYPHS = {
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "%": ("11001", "11010", "00100", "00100", "01000", "01011", "10011"),
}


def col(r, g, b):
    return struct.pack("<I", (r << 16) | (g << 8) | b)


BG = col(6, 10, 18)
INNER = col(18, 24, 34)
WHITE = col(228, 234, 242)
GRAY = col(110, 118, 130)
GREEN = col(46, 204, 113)
AMBER = col(240, 180, 60)


def readf(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def writef(path, val):
    try:
        with open(path, "w") as f:
            f.write(str(val))
    except OSError:
        pass


def kmsg(msg):
    try:
        with open("/dev/kmsg", "w") as f:
            f.write("ezpad-charger: %s\n" % msg)
    except OSError:
        pass


def main():
    writef("/sys/class/graphics/fb0/blank", 0)
    writef(BACKLIGHT, BRIGHTNESS_ON)
    for vc in glob.glob("/sys/class/vtconsole/vtcon*"):
        name = readf(vc + "/name") or ""
        if "frame buffer" in name.lower():
            writef(vc + "/bind", 0)

    fd = os.open("/dev/fb0", os.O_RDWR)
    mm = mmap.mmap(fd, W * H * 4, access=mmap.ACCESS_WRITE)

    def fill(x, y, w, h, color):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(W, x + w), min(H, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row = color * (x1 - x0)
        for yy in range(y0, y1):
            off = (yy * W + x0) * 4
            mm[off:off + len(row)] = row

    def text(s, cx, y, scale, color):
        tw = (len(s) * 5 + (len(s) - 1)) * scale
        x = cx - tw // 2
        for ch in s:
            g = GLYPHS.get(ch)
            if g:
                for gy, line in enumerate(g):
                    for gx, bit in enumerate(line):
                        if bit == "1":
                            fill(x + gx * scale, y + gy * scale, scale, scale, color)
            x += 6 * scale

    def draw(cap, charging, online):
        mm[:] = BG * (W * H)
        edge = WHITE if online else GRAY
        bx, by, bw, bh = 300, 620, 600, 700
        cap_w, cap_h = 220, 46
        fill(bx, by, bw, bh, edge)
        fill(bx + 16, by + 16, bw - 32, bh - 32, INNER)
        fill(bx + (bw - cap_w) // 2, by - cap_h + 4, cap_w, cap_h, edge)
        ix, iy, iw, ih = bx + 40, by + 40, bw - 80, bh - 80
        pct = max(0, min(100, cap))
        fh = ih * pct // 100
        if fh:
            fill_col = GREEN if charging else (WHITE if online else AMBER)
            fill(ix, iy + ih - fh, iw, fh, fill_col)
        text("%d%%" % cap, W // 2, by + bh + 170, 30, edge)

    ev = None
    if os.path.exists(EVDEV):
        try:
            ev = open(EVDEV, "rb", buffering=0)
            # Keep systemd-logind from acting on KEY_POWER (default
            # HandlePowerKey=poweroff) while the charging screen runs.
            fcntl.ioctl(ev.fileno(), 0x40044590, struct.pack("i", 1))
        except OSError as e:
            kmsg("input grab failed: %s" % e)
            ev = None

    screen_on = True
    screen_on_since = time.time()
    key_down = False
    press_start = None
    long_fired = False
    prev_online = True
    last_state = None
    offline_since = None
    esize = struct.calcsize("@llHHi")

    def turn_screen(on):
        if on:
            writef("/sys/class/graphics/fb0/blank", 0)
            writef(BACKLIGHT, BRIGHTNESS_ON)
        else:
            writef(BACKLIGHT, 0)

    kmsg("UI started (screen timeout %.0fs, long press %.1fs)" %
         (SCREEN_ON_SECONDS, LONG_PRESS_SECONDS))

    while True:
        cap_s = readf(FGU + "/capacity")
        cap = int(cap_s) if cap_s and cap_s.isdigit() else 0
        status = readf(FGU + "/status") or ""
        online = readf(TCPM + "/online") == "1"
        if not online:
            bq_status = readf(BQ + "/status") or ""
            if bq_status in ("Charging", "Full"):
                online = True
        charging = online and status == "Charging"

        if online and not prev_online:
            screen_on = True
            screen_on_since = time.time()
            last_state = None
            turn_screen(True)
            kmsg("charger reconnected, screen on")
        prev_online = online

        state = (cap, charging, online)
        if state != last_state:
            kmsg("%d%% status=%s online=%d" % (cap, status or "?", 1 if online else 0))
            last_state = state
        if screen_on:
            draw_state = (cap, charging, online)
            if locals().get("last_drawn") != draw_state:
                draw(cap, charging, online)
                last_drawn = draw_state
            if time.time() - screen_on_since >= SCREEN_ON_SECONDS:
                screen_on = False
                turn_screen(False)
                kmsg("screen off (timeout)")

        if online:
            offline_since = None
        else:
            if offline_since is None:
                offline_since = time.time()
            elif time.time() - offline_since > 3.0:
                kmsg("charger removed, powering off")
                subprocess.run(["systemctl", "--no-block", "poweroff"], timeout=15)
                time.sleep(5)
                return

        if ev is not None:
            r, _, _ = select.select([ev], [], [], 0.1)
            if r:
                data = ev.read(esize * 32)
                for off in range(0, len(data) - esize + 1, esize):
                    _, _, etype, code, value = struct.unpack_from("@llHHi", data, off)
                    if etype != 1 or code != KEY_POWER:
                        continue
                    if value == 1:
                        key_down = True
                        press_start = time.time()
                        long_fired = False
                    elif value == 0:
                        if key_down and not long_fired:
                            if not screen_on:
                                screen_on = True
                                screen_on_since = time.time()
                                last_drawn = None
                                turn_screen(True)
                                kmsg("power key short: screen on")
                            else:
                                screen_on = False
                                turn_screen(False)
                                last_drawn = None
                                kmsg("power key short: screen off")
                        key_down = False
                        press_start = None
        else:
            time.sleep(0.1)

        if (key_down and press_start is not None and not long_fired and
                time.time() - press_start >= LONG_PRESS_SECONDS):
            long_fired = True
            kmsg("power key long press: booting system")
            for vc in glob.glob("/sys/class/vtconsole/vtcon*"):
                name = readf(vc + "/name") or ""
                if "frame buffer" in name.lower():
                    writef(vc + "/bind", 1)
            writef(BACKLIGHT, BRIGHTNESS_ON)
            subprocess.run(["systemctl", "--no-block", "isolate", "graphical.target"], timeout=10)
            return


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
