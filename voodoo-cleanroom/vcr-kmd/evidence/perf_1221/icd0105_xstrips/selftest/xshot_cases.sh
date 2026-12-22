#!/bin/bash
# xshot.py's offline cases (part of run_selftest.sh): fake_trishot.py runs v56k_bench.graceful_kill
# against a fake box and a fake clock, so nothing here touches the network or waits in real time.
#   xshot_cases.sh            XSHOT=<path> tests another copy of xshot.py (the mutation check's)
S=$(dirname "$(readlink -f "$0")")
W=$(git -C "$S" rev-parse --show-toplevel) || exit 2
X=${XSHOT:-$S/../xshot.py}
export FAKE_REPO=$W
fail=0
n=0
chk() { n=$((n + 1)); if eval "$2"; then echo "  ok: $1"; else echo "  FAIL: $1"; fail=1; fi; }
echo "== 1. through xshot: a game that never closes is forced only after 60 s, args and exit status pass through"
out=$(FAKE_RC=3 python3 "$X" "$S/fake_trishot.py" q3x32 --title quake3 --depth 32 2>&1); rc=$?
echo "$out" | sed 's/^/    /'
chk "exit status is trishot's (3)" '[ $rc = 3 ]'
chk "the banner names the wait" 'echo "$out" | grep -q "^xshot: fake_trishot.py with graceful_kill waiting up to 60 s"'
chk "30 polls, 60 s, then forced" 'echo "$out" | grep -q "fake: polls 30 forced True result False waited 60 s"'
chk "trishot gets its own arguments" "echo \"\$out\" | grep -q \"argv \\['q3x32', '--title', 'quake3', '--depth', '32'\\]\""
echo "== 2. run directly (the default this replaces): forced after 10 s"
out=$(python3 "$S/fake_trishot.py" q3x32 2>&1); rc=$?
echo "$out" | sed 's/^/    /'
chk "5 polls, 10 s, then forced" 'echo "$out" | grep -q "fake: polls 5 forced True result False waited 10 s"'
echo "== 3. through xshot, a game that closes at once is not waited for"
out=$(FAKE_GONE_AFTER=1 python3 "$X" "$S/fake_trishot.py" lab 2>&1); rc=$?
echo "$out" | sed 's/^/    /'
chk "closed gracefully at the second poll" 'echo "$out" | grep -q "fake: polls 2 forced False result True waited 2 s"'
chk "exit status 0" '[ $rc = 0 ]'
echo "== 4. xshot with no script, or a missing one, refuses"
python3 "$X" > /dev/null 2>&1; r1=$?
python3 "$X" "$S/nothing_here.py" > /dev/null 2>&1; r2=$?
chk "no script: non-zero" '[ $r1 != 0 ]'
chk "missing script: non-zero" '[ $r2 != 0 ]'
echo "== $n check(s), $([ $fail = 0 ] && echo "all as expected" || echo "SOME NOT AS EXPECTED")"
exit $fail
