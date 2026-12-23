#!/bin/bash
# wine_test.sh - run the two box tools under 32-bit Wine in a throwaway container (cswarm-<n>, --network
# none, removed by --rm), host only: no box, no share. Builds the test fixture hl.exe (wine_sleeper.c)
# in a scratch folder, copies the exes run_cswarm.sh names (CPU_EXE, TRIM_EXE) there under the names they
# get on the box (cswarm_cpuloop.exe, cswarm_memtrim.exe), runs them, writes wine_test.log here and checks:
#   cpuloop (loop): rc 0; "ctr v2 at=start", one "cpuloop v2" line with same=1 and "ctr v2 at=end"; the
#            SAME chk on two runs (a fixed workload); sppi=1 with cpu_kern = gst_kern within two clock
#            ticks (class 8 against GetSystemTimes); spi=1 with avail_pages * 4 = gms_avail_kb within 4 MB
#            in the FIRST counter read of each process (Wine fills AvailablePages at the NT 5.1 offset the
#            tool reads and computes GlobalMemoryStatusEx from it: a check of the layout's start; Wine
#            also caches GlobalMemoryStatusEx for about a second, so the at=end read is not compared);
#            an iteration count below 1000000, above 400000000 or not a number -> usage, rc 2
#   cpuloop ctr: rc 0, one "ctr v2 at=only" line and no loop line; "ctr x" -> usage, rc 2
#   memtrim: no argument -> usage, rc 2; list -> rc 0; trim -> rc 0, refused=0; trim AND list while a
#            process named hl.exe runs -> rc 3, refused=1 game=hl.exe; trim after it ended -> rc 0
# Wine's EmptyWorkingSet changes no working set, and Wine fills only some class-2 fields (the paging
# counts stay 0 there), so this tests the tools' logic (privilege, open, skip list, refusal, bounds,
# output, the struct sizes the kernel accepts), not what a trim does to XP's memory or XP's own numbers.
# Usage: bash wine_test.sh [container name, default cswarm-4]   (prints WINE TEST OK, or WINE TEST
# FAILED and exits 1). Scratch: $TMPDIR when set, else .tmp/ here (gitignored).
set -u
H=$(cd "$(dirname "$0")" && pwd)
NAME=${1:-cswarm-4}
CPU=$(sed -n 's/^CPU_EXE=\$E\///p' $H/run_cswarm.sh)
TRIM=$(sed -n 's/^TRIM_EXE=\$E\///p' $H/run_cswarm.sh)
[ -f "$H/$CPU" ] && [ -f "$H/$TRIM" ] || { echo "WINE TEST FAILED: run_cswarm.sh names '$CPU' / '$TRIM', not both here"; exit 1; }
T0=${TMPDIR:-$H/.tmp}
mkdir -p "$T0" || exit 1
T=$(mktemp -d "$T0/cswarm-wine.XXXXXX") || exit 1
trap 'rm -rf "$T"' EXIT
i686-w64-mingw32-gcc -O2 -o $T/hl.exe $H/wine_sleeper.c -s || { echo "WINE TEST FAILED: fixture build"; exit 1; }
cp $H/$CPU $T/cswarm_cpuloop.exe && cp $H/$TRIM $T/cswarm_memtrim.exe || exit 1
cat > $T/run.sh <<'IN'
#!/bin/sh
export WINEDEBUG=-all WINEPREFIX=/w/.wp32 WINEARCH=win32 HOME=/w    # Wine wants a prefix in a folder it owns
cd /w
wineboot -i > /dev/null 2>&1
echo "== wine: $(wine --version)"
r() { echo "== $*"; wine "$@"; echo "rc=$?"; }
r cswarm_cpuloop.exe
r cswarm_cpuloop.exe
r cswarm_cpuloop.exe 1000000
r cswarm_cpuloop.exe 5
r cswarm_cpuloop.exe 999999999999
r cswarm_cpuloop.exe 12x
r cswarm_cpuloop.exe ctr
r cswarm_cpuloop.exe ctr x
r cswarm_memtrim.exe
r cswarm_memtrim.exe list
r cswarm_memtrim.exe trim
echo "== (hl.exe started)"
wine hl.exe & HLPID=$!
sleep 4
r cswarm_memtrim.exe trim
r cswarm_memtrim.exe list
kill $HLPID 2> /dev/null; wait $HLPID 2> /dev/null
echo "== (hl.exe ended)"
r cswarm_memtrim.exe trim
wineserver -k
IN
echo "== exes: $CPU $(md5sum < $H/$CPU | cut -c1-32), $TRIM $(md5sum < $H/$TRIM | cut -c1-32); container $NAME" > $H/wine_test.log
docker run --rm --name "$NAME" --network none --user "$(id -u):$(id -g)" -v $T:/w retro-wine:bookworm sh /w/run.sh \
  >> $H/wine_test.log 2>&1
echo "docker rc=$?" >> $H/wine_test.log
# the verdict goes to the terminal AND to the end of the log, so the kept log says what it proved
python3 - $H/wine_test.log > $T/verdict.txt <<'PY'
import re, sys
txt = open(sys.argv[1]).read()
blocks = [b for b in re.split(r"^== ", txt, flags=re.M)[1:]
          if not b.startswith(("exes:", "wine:"))]        # the header lines are not runs
res = [(b.splitlines()[0], b) for b in blocks]
def rc(b):
    m = re.findall(r"^rc=(\d+)", b, re.M)
    return int(m[-1]) if m else None
def kv(line):
    return dict(t.split("=", 1) for t in line.split()[2:] if "=" in t)
bad = []
def want(i, cmd, code, *must):
    c, b = res[i]
    if c.strip() != cmd:
        bad.append(f"block {i}: {c!r} is not {cmd!r}"); return None
    if rc(b) != code:
        bad.append(f"{cmd}: rc {rc(b)}, not {code}")
    for m in must:
        if not re.search(m, b, re.M):
            bad.append(f"{cmd}: no {m!r}")
    return b
try:
    for i in (0, 1):
        b = want(i, "cswarm_cpuloop.exe", 0, r"^ctr v2 at=start ", r"^cpuloop v2 .* same=1$", r"^ctr v2 at=end ")
        if b:
            for ln in b.splitlines():
                if ln.startswith("ctr v2 "):
                    d = kv(ln)
                    if d.get("sppi") != "1" or d.get("spi") != "1":
                        bad.append(f"{ln[:40]}: sppi={d.get('sppi')} spi={d.get('spi')} (status {d.get('spi_status')})")
                        continue
                    if abs(int(d["cpu_kern"]) - int(d["gst_kern"])) > 312500:
                        bad.append(f"class 8 kern {d['cpu_kern']} against GetSystemTimes {d['gst_kern']}")
                    if d.get("at") in ("start", "only") and abs(int(d["avail_pages"]) * 4 - int(d["gms_avail_kb"])) > 4096:
                        bad.append(f"avail_pages {d['avail_pages']} x 4 KB against GlobalMemoryStatus {d['gms_avail_kb']} KB")
    c1 = re.search(r"chk=(\S+)", res[0][1]).group(1); c2 = re.search(r"chk=(\S+)", res[1][1]).group(1)
    if c1 != c2: bad.append(f"cpuloop: chk {c1} then {c2} - not a fixed workload")
    want(2, "cswarm_cpuloop.exe 1000000", 0, r"^cpuloop v2 iters=1000000 ")
    for i, a in ((3, "5"), (4, "999999999999"), (5, "12x")):
        want(i, f"cswarm_cpuloop.exe {a}", 2, r"usage")
    b = want(6, "cswarm_cpuloop.exe ctr", 0, r"^ctr v2 at=only .* spi=1 ")
    if b and re.search(r"^cpuloop v2 ", b, re.M):
        bad.append("cpuloop ctr: it ran the loop too")
    if b:
        d = kv(re.search(r"^ctr v2 at=only .*$", b, re.M).group(0))
        if abs(int(d["avail_pages"]) * 4 - int(d["gms_avail_kb"])) > 4096:
            bad.append(f"ctr: avail_pages {d['avail_pages']} x 4 KB against GlobalMemoryStatusEx {d['gms_avail_kb']} KB")
    want(7, "cswarm_cpuloop.exe ctr x", 2, r"usage")
    want(8, "cswarm_memtrim.exe", 2, r"usage")
    want(9, "cswarm_memtrim.exe list", 0, r"^memtrim v1 mode=list refused=0 ")
    want(10, "cswarm_memtrim.exe trim", 0, r"^memtrim v1 mode=trim refused=0 how=EmptyWorkingSet debugpriv=1 ", r"trimmed=[1-9]")
    want(12, "cswarm_memtrim.exe trim", 3, r"^memtrim v1 mode=trim refused=1 why=game-running game=hl\.exe ")
    want(13, "cswarm_memtrim.exe list", 3, r"^memtrim v1 mode=list refused=1 why=game-running game=hl\.exe ")
    want(15, "cswarm_memtrim.exe trim", 0, r"^memtrim v1 mode=trim refused=0 ")
    if "result=skipped" not in res[10][1] or "name=cswarm_memtrim.exe result=skipped" not in res[10][1]:
        bad.append("memtrim trim: it did not skip itself")
except (IndexError, AttributeError, KeyError, ValueError) as e:
    bad.append(f"the log is not the expected shape: {type(e).__name__}: {e}")
if "docker rc=0" not in txt:
    bad.append("docker did not exit 0")
for b in bad:
    print("  !!!", b)
print("WINE TEST OK" if not bad else "WINE TEST FAILED")
sys.exit(1 if bad else 0)
PY
vrc=$?
cat $T/verdict.txt
{ echo "== verdict (the checks above, run on this log)"; cat $T/verdict.txt; } >> $H/wine_test.log
exit $vrc
