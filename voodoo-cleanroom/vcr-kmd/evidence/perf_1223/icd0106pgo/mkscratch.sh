#!/bin/bash
# mkscratch.sh - the scratch tree run_step.sh's DRY RUN builds B in (ICD 0.1.106 PGO step, clean-room
# lane, 2026-12-23). Host only: talks to nothing, and writes only under the <work> directory it is
# given, which must be a NEW directory directly under build/cand-pgo/dryrun/.
#
#     mkscratch.sh <work>
#
# It makes, under <work>, a copy of exactly what pgo_build.sh needs, at the same relative places:
#   voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/   pgo_build.sh, pgo_cc.sh, pgocheck.py (copies)
#   voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/      the reference opengl32_retail_v0.1.106_8b5f1da7.dll (a copy)
#   voodoo-cleanroom/build/cand-pgo/                          CAND_PGO_TREE naming the scratch folder; copies of
#                                                             glide-implib/ and out/sdk/include/; build/retro3dfx-gl =
#                                                             `git clone --branch retro3dfx-0106-pgo` of the real clone
#   tests/, scripts/, voodoo-cleanroom/tools/                 symlinks to this checkout's (pgocheck.py reads them)
# and extracts the fixture profile (fixture_profile/host-train.tar.xz, its md5 checked first, every member
# a plain file under host-train/) into <work>/profile/host-train, every file checked against
# fixture_profile/MD5SUMS.files. Then it prints
#     SCRATCH <the scratch copy of this folder>
#     PROFILE <the extracted profile>
# and "MKSCRATCH OK", exit 0. Anything else: "MKSCRATCH FAILED: <why>", exit 1. The caller (run_step.sh's
# dry run) runs <SCRATCH>/pgo_build.sh there - the same build_b() the real step runs - and deletes <work>.
# Why a scratch copy: pgo_build.sh writes its DLL, MD5SUMS and builds/<name>.txt into the folder it sits
# in and builds in the clone beside it; the dry run must leave this folder and the real clone as they are.
set -euo pipefail
die() { echo "MKSCRATCH FAILED: $*" >&2; exit 1; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
case "$HERE" in
  */voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo) ;;
  *) die "this script must sit in voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo (it is in $HERE)";;
esac
VC="${HERE%/vcr-kmd/evidence/perf_1223/icd0106pgo}"
REPO="${VC%/voodoo-cleanroom}"
CAND="$VC/build/cand-pgo"
DRYROOT="$CAND/dryrun"
WORK="${1:-}"
[ -n "$WORK" ] || die "give the work directory (a new directory under $DRYROOT)"
mkdir -p "$DRYROOT"
[ "$(cd "$DRYROOT" && pwd -P)" = "$DRYROOT" ] || die "$DRYROOT is reached through a symlink"
[ ! -e "$WORK" ] || die "$WORK exists - the scratch tree is always new"
[ "$(cd "$(dirname "$WORK")" 2>/dev/null && pwd -P)" = "$DRYROOT" ] || die "$WORK is not directly under $DRYROOT"
case "$(basename "$WORK")" in *[!A-Za-z0-9._-]*|.*|"") die "$WORK: the name must be [A-Za-z0-9._-] and not start with a dot";; esac
mkdir "$WORK"
WORK="$(cd "$WORK" && pwd -P)"

FIX="$HERE/fixture_profile"
for f in pgo_build.sh pgo_cc.sh pgocheck.py; do [ -f "$HERE/$f" ] || die "no $HERE/$f"; done
for f in host-train.tar.xz MD5SUMS.tarball MD5SUMS.files; do [ -f "$FIX/$f" ] || die "no $FIX/$f"; done
REF="$VC/vcr-kmd/evidence/perf_1223/icd0106/opengl32_retail_v0.1.106_8b5f1da7.dll"
[ -f "$REF" ] || die "no reference DLL $REF"
GLREAL="$CAND/build/retro3dfx-gl"
[ -d "$GLREAL/.git" ] || die "no clone $GLREAL"
BRANCH_HEAD="$(git -C "$GLREAL" rev-parse --verify -q refs/heads/retro3dfx-0106-pgo)" || die "the clone has no branch retro3dfx-0106-pgo"

S="$WORK/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo"
SC="$WORK/voodoo-cleanroom/build/cand-pgo"
mkdir -p "$S" "$WORK/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106" "$SC/build" "$SC/out/sdk" "$WORK/profile"
cp -p "$HERE/pgo_build.sh" "$HERE/pgo_cc.sh" "$HERE/pgocheck.py" "$S/"
cp -p "$REF" "$WORK/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/"
cp -pr "$CAND/glide-implib" "$SC/glide-implib"
cp -pr "$CAND/out/sdk/include" "$SC/out/sdk/include"
echo "cand-pgo for $S" > "$SC/CAND_PGO_TREE"
echo "(the DRY RUN's scratch copy of build/cand-pgo, made by mkscratch.sh $(date -u +%Y-%m-%dT%H:%M:%SZ); deleted by run_step.sh)" >> "$SC/CAND_PGO_TREE"
git clone --quiet --branch retro3dfx-0106-pgo "$GLREAL" "$SC/build/retro3dfx-gl" || die "git clone of $GLREAL failed"
[ "$(git -C "$SC/build/retro3dfx-gl" rev-parse HEAD)" = "$BRANCH_HEAD" ] || die "the scratch clone is not at the branch's head $BRANCH_HEAD"
ln -s "$REPO/tests" "$WORK/tests"
ln -s "$REPO/scripts" "$WORK/scripts"
ln -s "$VC/tools" "$WORK/voodoo-cleanroom/tools"

# the fixture: the tarball's md5, then its member list (plain files under host-train/, no '..', no
# absolute path, no link), then every extracted file's md5
( cd "$FIX" && md5sum -c --quiet MD5SUMS.tarball ) || die "fixture_profile/host-train.tar.xz is not the one MD5SUMS.tarball names"
bad="$(tar -tvJf "$FIX/host-train.tar.xz" | awk '{ t = substr($1, 1, 1); n = $6; if (!((t == "-" && n ~ /^host-train\/[A-Za-z0-9_#.+-]+$/) || (t == "d" && n == "host-train/"))) print }')"
[ -z "$bad" ] || die "the fixture holds a member that is not a plain file under host-train/: $bad"
tar -xJf "$FIX/host-train.tar.xz" -C "$WORK/profile" --no-same-owner --no-same-permissions
P="$WORK/profile/host-train"
( cd "$P" && md5sum -c --quiet "$FIX/MD5SUMS.files" ) || die "the extracted fixture differs from MD5SUMS.files"
n_list=$(wc -l < "$FIX/MD5SUMS.files")
n_have=$(find "$P" -maxdepth 1 -type f | wc -l)
[ "$n_list" = "$n_have" ] || die "the extracted fixture has $n_have files, MD5SUMS.files lists $n_list"
n_gcda=$(find "$P" -maxdepth 1 -type f -name '*.gcda' | wc -l)
bytes=$(find "$P" -maxdepth 1 -type f -name '*.gcda' -printf '%s\n' | awk '{s += $1} END {print s + 0}')
echo "fixture: $n_gcda .gcda ($bytes bytes) + pgo_status.txt, every file as MD5SUMS.files lists it"
echo "SCRATCH $S"
echo "PROFILE $P"
echo "MKSCRATCH OK"
