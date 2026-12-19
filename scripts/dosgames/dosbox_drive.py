#!/usr/bin/env python3
"""Drive the host's DOSBox 0.74 headlessly: mount dirs, run a command, type
keys, take screenshots - the prep bench for a Win9x DOS title (its setup run
with .243's Sound Blaster, its menu and gameplay proven, its icon art captured).

    python3 scripts/dosgames/dosbox_drive.py <dir-as-C> <out-prefix> "<script>"

script: ';'-separated steps; the FIRST is 'run CMD[,CMD...]' (DOS commands after
mounting, e.g. 'run cd DARK,DARK'). Then any of:
    wait N            sleep N seconds
    key A+B+C         press keys one after another (X keysym names: Return,
                      Escape, Down, F1, y, ...)
    chord A+B         hold them together (Control_L+F5 = DOSBox's own screenshot)
    type TEXT         type characters
    shot NAME         grab the X screen to <out>-NAME.png (for looking only:
                      DOSBox's X output fringes colours - use 'cap' for art)
    cap               DOSBox's own capture (Ctrl+F5) - exact pixels, saved in
                      <out>-cap/. THE GAME SEES THE CTRL: in Keen it fired and
                      picked menu items - use 'shot' while driving such menus
    mouse X,Y         move the pointer to X,Y inside the DOSBox window
    click [N]         click mouse button N (default 1)
    hold KEY,MS       hold one key down for MS milliseconds (walking, firing)
env:
    DBX_DISPLAY  X display, default :78 - give each parallel run its own
                 (a private Xvfb is started; never a real session display)
    CYCLES       DOSBox cycles (default max; a speed-sensitive setup probe may
                 want 20000)
    EMS=1        EMS and UMBs on. OFF by default: .243's Win98 DOS box has
                 HIMEM only (EMS is its boot menu's entry 2 - a real_dos title)
    EXTRA        extra autoexec lines before the command, '|'-separated
                 ("mount d /path/to/cd -t cdrom|mount e /path")
    SBIRQ        Sound Blaster IRQ (default 5, .243's)
    CPUTYPE      DOSBox cputype (pentium_slow = a Pentium's CPUID: a title that
                 fails in the Win98 VM may fail on every Pentium, not on 86Box)
    MEMSIZE      DOSBox memsize in MB (default 16; the Win98 VM and .243 have more)
    JOY          DOSBox joysticktype (default auto; none hides a stick a
                 game would otherwise wait on)
The Sound Blaster is .243's: SB16 A220 I5 D1 H5. usescancodes is off: with it
on, Down sometimes arrived as Enter in Keen. Mouse/hold/SBIRQ/JOY came from the
ranks 10-17 prep (2026-12-15).
"""
import ctypes
import os
import struct
import subprocess
import sys
import time

DISP = os.environ.get("DBX_DISPLAY", ":78")
CONF = """[sdl]
output=surface
autolock=false
usescancodes=false
[dosbox]
captures=%s
[render]
scaler=none
aspect=false
[cpu]
core=dynamic
cycles=%s
[sblaster]
sbtype=sb16
sbbase=220
irq=%s
dma=1
hdma=5
[joystick]
joysticktype=%s
[dos]
ems=%s
xms=true
umb=%s
[autoexec]
"""
NAMES = {" ": "space", ".": "period", "\\": "backslash", ":": "colon", "-": "minus",
         "/": "slash", "_": "underscore", ",": "comma", "=": "equal"}


def conf_text():
    """CONF with the optional CPUTYPE / MEMSIZE overrides applied."""
    c = CONF
    if os.environ.get("CPUTYPE"):
        c = c.replace("core=dynamic\n", "core=dynamic\ncputype=%s\n" % os.environ["CPUTYPE"], 1)
    if os.environ.get("MEMSIZE"):
        c = c.replace("captures=%s\n", "captures=%s\nmemsize=" + str(int(os.environ["MEMSIZE"])) + "\n", 1)
    return c


def xwd_to_png(raw, png):
    from PIL import Image
    b = open(raw, "rb").read()
    h = struct.unpack(">25I", b[:100])
    hsize, w, ht, bpl, ncolors = h[0], h[4], h[5], h[12], h[19]
    off = hsize + ncolors * 12
    img = Image.frombuffer("RGBX", (w, ht), b[off:off + bpl * ht], "raw", "BGRX", bpl, 1).convert("RGB")
    bbox = img.convert("L").point(lambda v: 255 if v else 0).getbbox()
    (img.crop(bbox) if bbox else img).save(png)


def main():
    cdir, out, script = sys.argv[1], sys.argv[2], sys.argv[3]
    os.environ["DISPLAY"] = DISP
    sock = "/tmp/.X11-unix/X" + DISP.lstrip(":")
    if not os.path.exists(sock):
        subprocess.Popen(["Xvfb", DISP, "-screen", "0", "1024x768x24"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
    x11 = ctypes.CDLL("libX11.so.6")
    xt = ctypes.CDLL("libXtst.so.6")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XStringToKeysym.restype = ctypes.c_ulong
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    xt.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
    x11.XFlush.argtypes = [ctypes.c_void_p]
    xt.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
    xt.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]

    steps = [s.strip() for s in script.split(";") if s.strip()]
    if not steps or not steps[0].startswith("run "):
        raise SystemExit("the first step must be 'run CMD[,CMD...]'")
    cap = os.path.abspath(out) + "-cap"
    os.makedirs(cap, exist_ok=True)
    conf = out + ".conf"
    with open(conf, "w") as fh:
        ems = "true" if os.environ.get("EMS") == "1" else "false"
        fh.write(conf_text() % (cap, os.environ.get("CYCLES", "max"), os.environ.get("SBIRQ", "5"), os.environ.get("JOY", "auto"), ems, ems) + "mount c %s\n" % cdir +
                 os.environ.get("EXTRA", "").replace("|", "\n") + "\nc:\n" +
                 "\n".join(steps[0][4:].split(",")) + "\n")
    p = subprocess.Popen(["dosbox", "-conf", conf], stdout=open(out + ".log", "w"),
                         stderr=subprocess.STDOUT)
    time.sleep(3)
    d = x11.XOpenDisplay(DISP.encode())

    def kc(name):
        return x11.XKeysymToKeycode(d, x11.XStringToKeysym(name.encode()))

    def press(name):
        shift = len(name) == 1 and (name.isupper() or name in '!@#$%^&*()_+:"<>?')
        if shift:
            xt.XTestFakeKeyEvent(d, kc("Shift_L"), 1, 0)
        xt.XTestFakeKeyEvent(d, kc(name), 1, 0); x11.XFlush(d); time.sleep(0.08)
        xt.XTestFakeKeyEvent(d, kc(name), 0, 0)
        if shift:
            xt.XTestFakeKeyEvent(d, kc("Shift_L"), 0, 0)
        x11.XFlush(d); time.sleep(0.12)

    def chord(names):
        ks = [kc(n) for n in names]
        for k in ks:
            xt.XTestFakeKeyEvent(d, k, 1, 0); x11.XFlush(d); time.sleep(0.05)
        time.sleep(0.1)
        for k in reversed(ks):
            xt.XTestFakeKeyEvent(d, k, 0, 0); x11.XFlush(d); time.sleep(0.05)

    try:
        for s in steps[1:]:
            if p.poll() is not None:
                print("dosbox exited")
                break
            op, _, arg = s.partition(" ")
            if op == "wait":
                time.sleep(float(arg))
            elif op == "key":
                for k in arg.split("+"):
                    press(k)
            elif op == "chord":
                chord(arg.split("+"))
            elif op == "mouse":
                x, y = [int(v) for v in arg.split(",")]
                import re as _re
                g = subprocess.run(["xwininfo", "-root", "-tree", "-display", DISP], capture_output=True, text=True).stdout
                m = _re.search(r'"DOSBox[^\n]*?(\d+)x(\d+)\+(\d+)\+(\d+)', g)
                if m:
                    x += int(m.group(3)); y += int(m.group(4))
                xt.XTestFakeMotionEvent(d, -1, x, y, 0); x11.XFlush(d); time.sleep(0.3)
            elif op == "click":
                b = int(arg or 1)
                xt.XTestFakeButtonEvent(d, b, 1, 0); x11.XFlush(d); time.sleep(0.1)
                xt.XTestFakeButtonEvent(d, b, 0, 0); x11.XFlush(d); time.sleep(0.2)
            elif op == "hold":
                nm, ms = arg.split(",")
                xt.XTestFakeKeyEvent(d, kc(nm), 1, 0); x11.XFlush(d); time.sleep(int(ms) / 1000.0)
                xt.XTestFakeKeyEvent(d, kc(nm), 0, 0); x11.XFlush(d); time.sleep(0.2)
            elif op == "cap":
                chord(["Control_L", "F5"])
                time.sleep(0.5)
            elif op == "type":
                for ch in arg:
                    press(NAMES.get(ch, ch))
            elif op == "shot":
                raw = "%s-%s.xwd" % (out, arg)
                subprocess.run(["xwd", "-root", "-silent", "-display", DISP, "-out", raw])
                xwd_to_png(raw, "%s-%s.png" % (out, arg))
                os.unlink(raw)
                print("shot %s-%s.png" % (out, arg))
            else:
                raise SystemExit("unknown step %r" % s)
    finally:
        p.kill()
        p.wait()


if __name__ == "__main__":
    main()
