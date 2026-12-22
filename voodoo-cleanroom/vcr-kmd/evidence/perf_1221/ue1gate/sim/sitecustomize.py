# ue1gate/sim guards (2026-12-22), loaded by every Python process of a simulated run through PYTHONPATH:
# no socket may connect (so nothing can reach .124 or any other box), nothing under /mnt is read (the NAS),
# and asyncio sleeps are cut to 20 ms so a two-hour step runs in seconds. Bytecode is never written.
import asyncio
import pathlib
import socket
import sys

sys.dont_write_bytecode = True


def _refuse(self, addr, *a, **k):
    raise OSError(f"SIM GUARD: connect to {addr!r} refused")


socket.socket.connect = _refuse
socket.socket.connect_ex = _refuse
socket.create_connection = lambda addr, *a, **k: _refuse(None, addr)

for _m in ("is_dir", "is_file", "exists", "iterdir", "read_bytes", "stat"):
    _o = getattr(pathlib.Path, _m)

    def _g(self, *a, _o=_o, _m=_m, **k):
        if str(self).startswith("/mnt/"):
            if _m in ("is_dir", "is_file", "exists"):
                return False
            raise OSError("SIM GUARD: /mnt is not read in the simulation")
        return _o(self, *a, **k)
    setattr(pathlib.Path, _m, _g)

_sleep = asyncio.sleep


async def _fast(delay, result=None):
    return await _sleep(min(delay, 0.02), result)

asyncio.sleep = _fast
