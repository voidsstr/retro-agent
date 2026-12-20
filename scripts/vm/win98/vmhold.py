#!/usr/bin/env python3
"""vmhold.py KEY SECONDS [--display :22] [--shot PREFIX] [--every 0.7]

Hold ONE key down in the 86Box window (XTEST) for SECONDS, photographing the
emulated display while it is held. A tap cannot test SCROLLING: a side-scroller
only pans its screen while a direction key STAYS down, and the panning frames
are exactly where a display artifact lives. 86box-key.py taps, so this exists.

The key is always released, including on an exception, so a stuck arrow key
cannot leave the guest walking into a wall.
"""
import ctypes
import os
import subprocess
import sys
import time

disp = ':22'
shot = None
every = 0.7
args = []
it = iter(sys.argv[1:])
for a in it:
    if a == '--display':
        disp = next(it)
    elif a == '--shot':
        shot = next(it)
    elif a == '--every':
        every = float(next(it))
    else:
        args.append(a)
if len(args) != 2:
    sys.exit(__doc__)
sym, secs = args[0], float(args[1])

X = ctypes.CDLL('libX11.so.6')
T = ctypes.CDLL('libXtst.so.6')
X.XOpenDisplay.restype = ctypes.c_void_p
X.XOpenDisplay.argtypes = [ctypes.c_char_p]
X.XStringToKeysym.restype = ctypes.c_ulong
X.XStringToKeysym.argtypes = [ctypes.c_char_p]
X.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
X.XFlush.argtypes = [ctypes.c_void_p]
T.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
T.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_ulong]
d = X.XOpenDisplay(disp.encode())
if not d:
    sys.exit('cannot open display ' + disp)
kc = X.XKeysymToKeycode(d, X.XStringToKeysym(sym.encode()))
if not kc:
    sys.exit('no keycode for ' + sym)
T.XTestFakeMotionEvent(d, -1, 250, 250, 0)
X.XFlush(d)
time.sleep(0.2)

SHOT = os.path.expanduser('~/retro-vm/86box/86box-shot.py')
n = 0
T.XTestFakeKeyEvent(d, kc, 1, 0)
X.XFlush(d)
try:
    t0 = time.time()
    while time.time() - t0 < secs:
        time.sleep(every)
        if shot:
            n += 1
            subprocess.run([sys.executable, SHOT, '%s%02d.png' % (shot, n),
                            '--display', disp],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
finally:
    T.XTestFakeKeyEvent(d, kc, 0, 0)
    X.XFlush(d)
print('held %s for %.1fs, %d frame(s)' % (sym, secs, n))
