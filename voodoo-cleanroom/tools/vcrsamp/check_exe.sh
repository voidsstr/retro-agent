#!/bin/sh
# check_exe.sh <vcrsamp.exe> - what the build promises, read off the binary:
#  * it imports KERNEL32, PSAPI and WINMM and nothing else (no C runtime, no
#    ntdll, no advapi32 - those two are reached through GetProcAddress);
#  * no K32* entry points (kernel32 grew those in Windows 7; XP has none, and one
#    unresolved import stops the exe before its first instruction);
#  * no SSE2 instruction (.124 is an Athlon XP; -march=pentium3 allows SSE1);
#  * a console subsystem with subsystem version 5.1 or lower, which XP loads.
# Exit 1 with a reason on any failure. tests/python/test_vcrsamp_format.py runs it.
set -u
EXE="$1"
OBJDUMP="${OBJDUMP:-i686-w64-mingw32-objdump}"
fail=0
hdr=$("$OBJDUMP" -p "$EXE") || { echo "check_exe: cannot read $EXE" >&2; exit 1; }
dlls=$(printf '%s\n' "$hdr" | awk '/DLL Name:/ {print toupper($3)}' | sort -u | tr '\n' ' ')
for d in $dlls; do
    case "$d" in
        KERNEL32.DLL|PSAPI.DLL|WINMM.DLL) ;;
        *) echo "check_exe: FAIL $EXE imports $d (only KERNEL32, PSAPI, WINMM)" >&2; fail=1 ;;
    esac
done
[ -n "$dlls" ] || { echo "check_exe: FAIL no import table read" >&2; fail=1; }
funcs=$(printf '%s\n' "$hdr" | awk '/DLL Name:/ {inimp=1; next}
    inimp && /^\t[0-9a-f]+ +<none> +[0-9a-f]+ +/ {print $4}' | sort -u)
k32=$(printf '%s\n' "$funcs" | grep '^K32' || true)
[ -z "$k32" ] || { echo "check_exe: FAIL K32 imports (not on XP): $k32" >&2; fail=1; }
sse2=$("$OBJDUMP" -d --no-show-raw-insn "$EXE" | grep -cE '\b(movdq[au]|movq +%xmm|movq +[^,]*,%xmm|movd +[^,]*,%xmm|movd +%xmm|padd[bwdq] +[^,]*,%xmm|psub[bwdq] +[^,]*,%xmm|pxor +[^,]*,%xmm|pand +[^,]*,%xmm|por +[^,]*,%xmm|punpck[a-z]* +[^,]*,%xmm|pshuf[dhlw]|[a-z]+sd +|cvt[a-z0-9]*sd|cvtsd|cvttsd|cvtdq|cvtpd|cvttpd|cvtps2pd|cvtpd2ps|movapd|movupd|andpd|orpd|xorpd|ucomisd|comisd|maskmovdqu|movntdq|movnti|clflush|lfence|mfence|pause)\b' || true)
[ "$sse2" -eq 0 ] || { echo "check_exe: FAIL $sse2 SSE2 instruction(s)" >&2; fail=1; }
sub=$(printf '%s\n' "$hdr" | awk '/^Subsystem/ {print $2}')
ssv=$(printf '%s\n' "$hdr" | awk '/^MajorSubsystemVersion/ {maj=$2} /^MinorSubsystemVersion/ {min=$2} END {print maj"."min}')
case "$sub" in 00000003) ;; *) echo "check_exe: FAIL subsystem $sub, not console (3)" >&2; fail=1 ;; esac
case "$ssv" in 4.*|5.0|5.1) ;; *) echo "check_exe: FAIL subsystem version $ssv (XP loads 5.1 at most)" >&2; fail=1 ;; esac
[ "$fail" = 0 ] || exit 1
echo "check_exe: $EXE ok - imports $dlls; $(printf '%s\n' "$funcs" | grep -c .) functions; no K32, no SSE2; console $ssv; $(wc -c < "$EXE") bytes"
