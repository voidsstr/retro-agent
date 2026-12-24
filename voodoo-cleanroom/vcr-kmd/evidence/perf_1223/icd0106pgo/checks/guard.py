"""Run a Python script with every way out of this process blocked: a network connect or name lookup,
a child process, an exec. Anything blocked is printed and makes the run exit 99 - the dry run is then
STOPPED, not trusted."""
# [copied unchanged from perf_1223/icd0106/checks/guard.py for the ICD 0.1.106 PGO step's dry run
#  (perf_1223/icd0106pgo, 2026-12-23).]
# [copied unchanged from perf_1221/glide094j_copyplan/checks/guard.py for the ICD 0.1.106-quality
#  gate's dry run, 2026-12-22. Talks to nothing outside this host.]
# [copied from the session's scratch tools into the 094j evidence folder, 2026-12-21; the
#  worktree is found from this file's place (parents[6]) and scratch output goes to
#  $COPYPLAN_WORK or a new temp dir. Talks to nothing outside this host.]

import os, runpy, sys
BLOCK = ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr",
         "socket.sendto", "socket.sendmsg", "socket.bind", "subprocess.Popen", "os.system", "os.exec",
         "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty", "os.startfile", "urllib.Request",
         "http.client.connect", "ftplib.connect", "smtplib.connect", "pty.spawn")
hits = []
def hook(event, args):
    if event in BLOCK:
        hits.append((event, repr(args)[:200]))
        sys.stderr.write(f"GUARD BLOCKED {event} {repr(args)[:200]}\n")
        raise PermissionError(f"guard: {event} blocked in a dry run")
sys.addaudithook(hook)
script = sys.argv[1]
sys.argv = sys.argv[1:]
rc = 0
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as e:
    rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
finally:
    sys.stdout.flush(); sys.stderr.flush()
    if hits:
        sys.stderr.write(f"GUARD: {len(hits)} blocked attempt(s) - the dry run was STOPPED\n")
        os._exit(99)
sys.stderr.write(f"GUARD: nothing tried to leave the process (rc {rc})\n")
sys.stdout.flush(); sys.stderr.flush()
os._exit(rc)
