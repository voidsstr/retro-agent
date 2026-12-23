#!/usr/bin/env python3
"""Host-side record of every TCP connection from this host to one box (no traffic of its own).
Samples `ss -tnpi` every 0.5 s and writes a line whenever a connection appears, changes its
data-segment counters, or disappears; a thread timestamps `ss -E` destroy events as well."""
import json, re, subprocess, sys, threading, time

BOX = sys.argv[1]
OUT = sys.argv[2]
lock = threading.Lock()
fh = open(OUT, "a")

def emit(rec):
    with lock:
        fh.write(json.dumps(rec) + "\n")
        fh.flush()

def events():
    p = subprocess.Popen(["stdbuf", "-oL", "ss", "-E", "-tniH", "dst", BOX], stdout=subprocess.PIPE, text=True)
    for line in p.stdout:
        emit({"t": round(time.time(), 3), "ev": line.rstrip("\n")})

threading.Thread(target=events, daemon=True).start()
CONN_RE = re.compile(r"^(\S+)\s+\d+\s+\d+\s+(\S+):(\d+)\s+(\S+):(\d+)(.*)$")
KEYS = ("bytes_sent", "bytes_received", "data_segs_out", "data_segs_in", "segs_out", "segs_in")
prev = {}
last_hb = 0
while True:
    t = time.time()
    r = subprocess.run(["ss", "-tnpiH", "dst", BOX], capture_output=True, text=True)
    lines = r.stdout.splitlines()
    cur = {}
    i = 0
    while i < len(lines):
        m = CONN_RE.match(lines[i])
        if not m:
            i += 1
            continue
        state, lip, lport, rip, rport, rest = m.groups()
        info = lines[i + 1] if i + 1 < len(lines) and lines[i + 1].startswith(("\t", " ")) else ""
        if info:
            i += 1
        i += 1
        proc = re.search(r'users:\(\("([^"]+)",pid=(\d+)', rest)
        c = {k: int(v) for k, v in re.findall(r"\b(%s):(\d+)" % "|".join(KEYS), info)}
        key = "%s:%s" % (lport, rport)
        c.update(state=state, proc=("%s/%s" % proc.groups()) if proc else None)
        cur[key] = c
    for k, c in cur.items():
        p = prev.get(k)
        if p is None or any(p.get(x) != c.get(x) for x in ("data_segs_out", "data_segs_in", "state")):
            emit({"t": round(t, 3), "conn": k, **c, "new": p is None})
    for k in prev:
        if k not in cur:
            emit({"t": round(t, 3), "conn": k, "gone": True, "proc": prev[k].get("proc")})
    prev = cur
    if t - last_hb > 30:
        emit({"t": round(t, 3), "hb": len(cur)})
        last_hb = t
    time.sleep(max(0.05, 0.5 - (time.time() - t)))
