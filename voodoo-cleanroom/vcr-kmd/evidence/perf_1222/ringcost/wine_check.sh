#!/bin/bash
# wine_check.sh - the exe that ringcost.md5 names, run on Windows before it goes near .124: Wine 8 in the
# local retro-wine:bookworm image (no network: docker --network none), on the dev host's own CPU.
# It proves the program, not .124's numbers: it starts, measures every row, writes JSON lines that
# rcstep.py read accepts, exits 2 on a bad argument and on an output it cannot open - and
# rcstep.py read --expect-cpu AuthenticAMD:6:8 REFUSES its file (an Intel CPU's numbers are not
# .124's). Wine ignores PAGE_NOCACHE and drops PAGE_WRITECOMBINE: the run must say so (skipped lines),
# never measure them as if granted.
#   bash wine_check.sh      (about 90 s; writes wine_check/; exit 0 = every check holds)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
read -r EXEMD5 EXENAME < "$HERE/ringcost.md5"
[ "$(md5sum < "$HERE/$EXENAME" | cut -c1-32)" = "$EXEMD5" ] || { echo "!!! $EXENAME is not $EXEMD5 (bash build.sh)"; exit 1; }
O=$HERE/wine_check
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
cp "$HERE/$EXENAME" "$W/ringcost.exe"
cat > "$W/run.sh" <<'EOS'
#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" WINEPREFIX=/tmp/wpr
cd /w
timeout 600 wine ringcost.exe --out 'Z:\w\wine.jsonl' > wine.out 2> wine.err; echo "rc=$?" >> wine.out
timeout 600 wine ringcost.exe --quick --reps 3 --out 'Z:\w\wineq.jsonl' >> wine.out 2>> wine.err; echo "rc=$?" >> wine.out
timeout 60 wine ringcost.exe --bogus >> wine.out 2>&1; echo "rc=$?" >> wine.out
timeout 60 wine ringcost.exe --reps 2 >> wine.out 2>&1; echo "rc=$?" >> wine.out
timeout 60 wine ringcost.exe --out 'Z:\nonexistent\dir\x.jsonl' >> wine.out 2>&1; echo "rc=$?" >> wine.out
EOS
chmod +x "$W/run.sh"
timeout 1200 docker run --rm --init --network none -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" \
  -v "$W:/w" retro-wine:bookworm /w/run.sh || { echo "!!! docker run failed"; exit 1; }
mkdir -p "$O"
cp "$W/wine.jsonl" "$W/wineq.jsonl" "$W/wine.out" "$O/" 2>/dev/null
BAD=0
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; BAD=1; fi; }
{
  echo "# wine_check.sh on $EXENAME (md5 $EXEMD5), $(date '+%Y-%m-%d %H:%M'), Wine in retro-wine:bookworm on $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | sed 's/^ //')"
  cat "$O/wine.out"
  check "the full run ends rc 0 with its summary line" "grep -q '^ringcost 1: .* lines in Z:.w.wine.jsonl' '$O/wine.out' && sed -n 2p '$O/wine.out' | grep -qx 'rc=0'"
  check "the quick run ends rc 0" "sed -n 4p '$O/wine.out' | grep -qx 'rc=0'"
  check "a bad argument is exit 2" "grep -A1 -- 'unknown argument --bogus' '$O/wine.out' | grep -qx 'rc=2'"
  check "--reps 2 is exit 2" "grep -A1 -- '--reps 3..64' '$O/wine.out' | grep -qx 'rc=2'"
  check "an output it cannot open is exit 2" "grep -A1 -- 'cannot open' '$O/wine.out' | grep -qx 'rc=2'"
  check "rcstep.py read accepts both files" "python3 -B '$HERE/rcstep.py' read '$O/wine.jsonl' > '$W/r1.txt' && python3 -B '$HERE/rcstep.py' read '$O/wineq.jsonl' > '$W/r2.txt'"
  check "rcstep.py read --expect-cpu AuthenticAMD:6:8 REFUSES them (not .124's CPU)" "! python3 -B '$HERE/rcstep.py' read '$O/wine.jsonl' --expect-cpu AuthenticAMD:6:8 > '$W/r3.txt' && grep -q 'not that machine' '$W/r3.txt'"
  check "PAGE_NOCACHE and PAGE_WRITECOMBINE, not in force under Wine, are reported skipped, never measured" "grep -q '\"what\":\"copy to uncached_64k\"' '$O/wine.jsonl' && grep -q '\"what\":\"copy to wc_64k\"' '$O/wine.jsonl' && ! grep -q '\"type\":\"copy\",\"dst\":\"wc_64k\"' '$O/wine.jsonl'"
  check "the header names these sources (exe_check.txt's sources md5)" "grep -q \"sources md5 \$(grep -o 'sources md5 [0-9a-f]*' '$HERE/exe_check.txt' | cut -d' ' -f3)\" '$O/wine.jsonl'"
  echo "WINE CHECK: $([ $BAD = 0 ] && echo PASS || echo FAIL)"
} > "$O/result.txt" 2>&1
cat "$O/result.txt"
cp "$W/r1.txt" "$O/read_wine.txt" 2>/dev/null
exit $BAD
