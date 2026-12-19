#!/usr/bin/env python3
"""vmsup.py - run the Win98 build VM (86Box) as OUR child, so that when its
Voodoo 2 emulation stops on a bad command-FIFO packet we can read the
emulator's memory and keep the evidence.

Why: 86Box's Voodoo 2 parses the CMDFIFO itself and calls fatal() on a header
it does not understand ("Bad CMDFIFO packet <header> <read pointer>"), which
pauses the whole emulator. The guest freezes, so nothing the guest was about
to write reaches its disk - but the FIFO the emulator was reading is still in
the paused process. Yama's ptrace_scope=1 lets only an ANCESTOR read another
process's memory, and the systemd unit that normally runs the VM is not ours,
so this script starts run-98.sh itself.

    python3 vmsup.py <outdir>          # start the VM, wait
    touch <outdir>/stop                # kill the VM and exit

On "Bad CMDFIFO packet H RP" it stops 86Box with SIGSTOP at once (fatal()
goes on to shut the emulator down), then writes into <outdir>:
    fbmem.bin    the Voodoo 2's 4 MB frame-buffer memory, which holds the
                 CMDFIFO; found through voodoo_t's own fields (find_voodoo),
                 not through glibc chunk headers, which were tried first and
                 found the wrong blocks (a 4 MB mmap chunk's size word here is
                 0x400ff2)
    fbmem.json   the CMDFIFO pointers (base, end, read pointer, depths)
    fault.json   the header, the read pointer, the pointers and the word
                 that is still in memory at the read pointer
and leaves the stopped VM alone until <outdir>/stop appears. Being frozen in
the middle of fatal()'s NVR and config saves, a VM killed after a fault gets
its NVR and 86box.cfg back as they were when this script started it. A <outdir>/cmd.py
written meanwhile is run inside this process (globals pid, outdir) with its
output in cmd.out - the way to read more of the stopped emulator. Touching
<outdir>/snap before any fault freezes 86Box just long enough to save
snapN.bin (the frame-buffer memory) and snapN.json (the CMDFIFO pointers).

Parse the dump with fifoparse.py. Nothing here writes to the guest.
"""
import json
import os
import re
import signal
import struct
import subprocess
import sys
import threading
import time

FB_SIZE = 4 * 1024 * 1024
RUN = os.path.expanduser(os.environ.get('W98_RUN', '~/retro-vm/86box/run-98.sh'))
VMDIR = os.path.expanduser(os.environ.get('W98_VMDIR', '~/retro-vm/86box/vm98'))


def vm_state_files():
    """The files 86Box's fatal() rewrites on its way down: nvr_save() and
    config_save(). Frozen inside them, then killed, they are left truncated -
    and the next boot stops at "CMOS checksum error - Defaults loaded"."""
    out = [os.path.join(VMDIR, '86box.cfg')]
    nvr = os.path.join(VMDIR, 'nvr')
    if os.path.isdir(nvr):
        out += [os.path.join(nvr, n) for n in sorted(os.listdir(nvr))]
    return [f for f in out if os.path.isfile(f)]
BAD = re.compile(r'Bad CMDFIFO(?: packet)? ([0-9a-fA-F]+)(?: ([0-9a-fA-F]+))?')


def descendants(pid):
    """Every process below pid (by walking /proc/*/stat ppid fields)."""
    kids = {}
    for d in os.listdir('/proc'):
        if not d.isdigit():
            continue
        try:
            with open(f'/proc/{d}/stat') as f:
                st = f.read()
            ppid = int(st[st.rindex(')') + 2:].split()[1])
        except (OSError, ValueError):
            continue
        kids.setdefault(ppid, []).append(int(d))
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        for c in kids.get(p, []):
            out.append(c)
            todo.append(c)
    return out


def find_86box(root):
    for p in descendants(root):
        try:
            with open(f'/proc/{p}/comm') as f:
                if f.read().strip() == '86Box':
                    return p
        except OSError:
            pass
    return None


def read_region(mem, lo, hi, log):
    """Yield (address, bytes) for a region, skipping pages that cannot be
    read - a thread stack's MADV_GUARD_INSTALL page sits inside an rw VMA."""
    at = lo
    while at < hi:
        n = min(64 << 20, hi - at)
        try:
            mem.seek(at)
            yield at, mem.read(n)
            at += n
            continue
        except OSError:
            pass
        for page in range(at, at + n, 4096):     # slow path: page by page
            try:
                mem.seek(page)
                yield page, mem.read(4096)
            except OSError:
                pass
        at += n


# voodoo_t holds `int fb_size; uint32_t fb_mask; int texture_size; int
# texture_mask` back to back, and earlier `uint8_t *fb_mem, *tex_mem[2];
# uint16_t *tex_mem_w[2]` - the last two repeat tex_mem. Found that way the
# frame-buffer memory needs no allocator knowledge (this 86Box's glibc writes
# a size word of 0x400ff2 on its 4 MB mmap() chunks).
# The CMDFIFO state (base, end, ?, rp, ret_addr, in_sub, ?, depth_rd,
# depth_wr) sits at a fixed distance from fb_size in one 86Box build: measured
# 0x1ee064 on the AppImage in ~/retro-vm/86box (Qt 5.15.2), 2026-12-19.
CMDFIFO_OFF = 0x1ee064


def rw_regions(pid):
    out = []
    for line in open(f'/proc/{pid}/maps'):
        p = line.split()
        lo, hi = (int(x, 16) for x in p[0].split('-'))
        path = p[5] if len(p) > 5 else ''
        if p[1].startswith('rw') and (not path or path.startswith('[')):
            out.append((lo, hi))
    return out


def find_voodoo(pid, log):
    """Return (fb_size field address, fb_mem pointer) or (None, None)."""
    regions = rw_regions(pid)
    inrw = lambda a, n: any(lo <= a and a + n <= hi for lo, hi in regions)
    pats = [struct.pack('<IIII', 4, 0x3fffff, ts, (ts << 20) - 1) for ts in (1, 2, 4, 8, 12, 16)]
    with open(f'/proc/{pid}/mem', 'rb', 0) as mem:
        for lo, hi in regions:
            for at, data in read_region(mem, lo, hi, log):
                for pat in pats:
                    i = data.find(pat)
                    while i >= 0:
                        h = at + i
                        ts = struct.unpack_from('<I', pat, 8)[0]
                        try:
                            mem.seek(h - 0x40000)
                            below = mem.read(0x40000)
                        except OSError:
                            below = b''
                        for off in range(len(below) - 40, -1, -8):
                            q = struct.unpack_from('<5Q', below, off)
                            if (q[3] == q[1] and q[4] == q[2] and q[1] != q[2] and q[0]
                                    and inrw(q[0], FB_SIZE) and inrw(q[1], ts << 20) and inrw(q[2], ts << 20)):
                                return h, q[0]
                        i = data.find(pat, i + 1)
    return None, None


def cmdfifo_state(mem, h):
    mem.seek(h + CMDFIFO_OFF)
    v = struct.unpack('<9I', mem.read(36))
    st = {'base': v[0], 'end': v[1], 'rp': v[3], 'ret_addr': v[4], 'in_sub': v[5],
          'depth_rd': v[7], 'depth_wr': v[8]}
    st['plausible'] = (st['base'] % 4096 == 0 and st['base'] < FB_SIZE
                       and st['base'] <= st['rp'] < st['base'] + 0x100000)
    return st


def snapshot(pid, outdir, name, log, stop=True):
    """Freeze 86Box, save the frame-buffer memory and the CMDFIFO state, resume."""
    if stop:
        os.kill(pid, signal.SIGSTOP)
    try:
        h, fb = snapshot.cache.get(pid) or find_voodoo(pid, log)
        if not fb:
            log(f'{name}: voodoo_t not found')
            return None
        snapshot.cache[pid] = (h, fb)
        with open(f'/proc/{pid}/mem', 'rb', 0) as mem:
            st = cmdfifo_state(mem, h)
            mem.seek(fb)
            data = mem.read(FB_SIZE)
        with open(os.path.join(outdir, name + '.bin'), 'wb') as f:
            f.write(data)
        st.update({'voodoo_t': hex(h), 'fb_mem': hex(fb), 'when': time.strftime('%H:%M:%S')})
        with open(os.path.join(outdir, name + '.json'), 'w') as f:
            json.dump(st, f, indent=2)
        log(f'{name}: ' + json.dumps(st))
        return st
    finally:
        if stop:
            os.kill(pid, signal.SIGCONT)


snapshot.cache = {}


def main():
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    logf = open(os.path.join(outdir, 'sup.log'), 'a', buffering=1)

    def log(msg):
        logf.write(time.strftime('%H:%M:%S ') + msg + '\n')

    saved = {f: open(f, 'rb').read() for f in vm_state_files()}
    log('saved ' + ', '.join(f'{os.path.basename(f)} ({len(b)} B)' for f, b in saved.items()))
    proc = subprocess.Popen([RUN], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            start_new_session=True)
    log(f'started {RUN} pid {proc.pid}')
    faults = []
    box = [None]

    def reader():
        for raw in proc.stdout:
            line = raw.decode('utf-8', 'replace').rstrip()
            log('86box: ' + line)
            m = BAD.search(line)
            if m and not faults:
                pid = box[0] or find_86box(proc.pid)
                if pid:
                    try:
                        os.kill(pid, signal.SIGSTOP)   # before fatal() tears anything down
                    except OSError as e:
                        log(f'SIGSTOP {pid} failed: {e}')
                header = int(m.group(1), 16)
                rp = int(m.group(2), 16) if m.group(2) else None
                faults.append((header, rp, line, pid))

    threading.Thread(target=reader, daemon=True).start()
    stop = os.path.join(outdir, 'stop')
    dumped = False
    try:
        while proc.poll() is None and not os.path.exists(stop):
            if box[0] is None:
                box[0] = find_86box(proc.pid)
                if box[0]:
                    log(f'86Box is pid {box[0]}')
            if faults and not dumped:
                dumped = True
                header, rp, line, pid = faults[0]
                info = {'line': line, 'header': f'{header:08x}',
                        'rp': None if rp is None else f'{rp:08x}', '86box_pid': pid,
                        'when': time.strftime('%Y-%m-%d %H:%M:%S')}
                if pid and rp is not None:
                    try:
                        st = snapshot(pid, outdir, 'fbmem', log, stop=False)
                        if st:
                            info['cmdfifo'] = st
                            with open(os.path.join(outdir, 'fbmem.bin'), 'rb') as f:
                                f.seek((rp - 4) & (FB_SIZE - 1))
                                info['word_at_rp_minus_4'] = f.read(4)[::-1].hex()
                    except OSError as e:
                        info['dump_error'] = str(e)
                        log(f'dump failed: {e}')
                with open(os.path.join(outdir, 'fault.json'), 'w') as f:
                    json.dump(info, f, indent=2)
                log('fault recorded: ' + json.dumps(info))
            snap = os.path.join(outdir, 'snap')
            if os.path.exists(snap) and box[0] and not faults:
                os.unlink(snap)
                nsnap = sum(1 for n in os.listdir(outdir) if n.startswith('snap') and n.endswith('.json'))
                snapshot(box[0], outdir, f'snap{nsnap}', log)
            cmd = os.path.join(outdir, 'cmd.py')
            if os.path.exists(cmd) and (faults or box[0]):
                # Follow-up reads while 86Box is stopped: only an ancestor may
                # read its memory, so the reading has to happen in here.
                import contextlib, io, traceback
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    try:
                        exec(open(cmd).read(), {'pid': faults[0][3] if faults else box[0], 'outdir': outdir,
                                                'struct': struct, 'os': os})
                    except Exception:
                        traceback.print_exc(file=buf)
                with open(os.path.join(outdir, 'cmd.out'), 'w') as f:
                    f.write(buf.getvalue())
                os.replace(cmd, cmd + '.done')
            time.sleep(0.2)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
        log(f'VM ended (rc {proc.returncode})')
        if faults:
            # it died frozen inside fatal()'s nvr_save()/config_save(): put back
            # what the VM started with, and check it landed
            for f, b in saved.items():
                with open(f, 'wb') as fh:
                    fh.write(b)
                with open(f, 'rb') as fh:
                    ok = fh.read() == b
                log(f'restored {f}: {"ok" if ok else "MISMATCH"}')


if __name__ == '__main__':
    main()
