#!/usr/bin/env bash
# Build (or refresh) the knowledge service's venv, put its embedding model in
# the knowledge home, and make the home private - rollout step 3 of
# scripts/knowledge/DESIGN.md §11.6. Idempotent: a second run changes nothing.
#
#   bash scripts/knowledge/setup-venv.sh [--dry-run]
#
# * venv:  $RETRO_KNOWLEDGE_HOME/venv (default ~/.retro-fleet/knowledge/venv),
#          built from the system python3, pinned by requirements.txt.
# * model: fastembed's cache in <home>/models - never /tmp (tmpfs: gone at the
#          next boot). The unit runs with HF_HUB_OFFLINE=1, so the model MUST
#          be here before the service starts; this script proves an offline
#          load works.
# * privacy: the home directory tree inherits default ACLs granting another
#          local user access; every ACL is stripped and group/other bits are
#          cleared (DESIGN.md §3.1: home 0700, no extended ACL entries).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
KHOME="${RETRO_KNOWLEDGE_HOME:-$HOME/.retro-fleet/knowledge}"
VENV="$KHOME/venv"
PY="${KNOWLEDGE_BASE_PYTHON:-/usr/bin/python3}"
DRY=0
case "${1:-}" in
  --dry-run) DRY=1 ;;
  -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
  "") ;;
  *) echo "unknown option: $1" >&2; exit 2 ;;
esac
run() { if [ "$DRY" = 1 ]; then echo "would run: $*"; else "$@"; fi; }

umask 077
run mkdir -p "$KHOME" "$KHOME/models"

if [ ! -x "$VENV/bin/python" ]; then
  echo "creating the venv at $VENV"
  run "$PY" -m venv "$VENV"
fi
echo "installing requirements (pinned) into $VENV"
run "$VENV/bin/python" -m pip install --quiet --disable-pip-version-check -r "$HERE/requirements.txt"

MODEL="$("$PY" -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["embed"]["model"])' "$HERE/sources.json")"
echo "embedding model: $MODEL (cache $KHOME/models)"
if [ "$DRY" != 1 ]; then
  # Download when missing (network allowed here), then prove the OFFLINE load
  # the unit will do actually works.
  "$VENV/bin/python" -I -c '
import sys
from fastembed import TextEmbedding
TextEmbedding(model_name=sys.argv[1], cache_dir=sys.argv[2], threads=1)
' "$MODEL" "$KHOME/models"
  HF_HUB_OFFLINE=1 "$VENV/bin/python" -I -c '
import sys
from fastembed import TextEmbedding
te = TextEmbedding(model_name=sys.argv[1], cache_dir=sys.argv[2], threads=1, local_files_only=True)
v = list(te.embed(["offline load check"]))[0]
print(f"offline model load OK (dim {len(v)})")
' "$MODEL" "$KHOME/models"
fi

echo "making $KHOME private (ACLs stripped, group/other bits cleared)"
if command -v setfacl >/dev/null 2>&1; then
  run setfacl -R -b -k "$KHOME"
else
  echo "NOTE: setfacl not found - stripping ACLs with python"
  run "$PY" -I -c '
import os, sys
for root, dirs, files in os.walk(sys.argv[1]):
    for p in [root] + [os.path.join(root, f) for f in files]:
        for n in ("system.posix_acl_access", "system.posix_acl_default"):
            try:
                os.removexattr(p, n, follow_symlinks=False)
            except OSError:
                pass
' "$KHOME"
fi
run chmod -R go-rwx "$KHOME"
if [ "$DRY" != 1 ]; then
  "$PY" -I -c '
import os, stat, sys
bad = 0
for root, dirs, files in os.walk(sys.argv[1]):
    for p in [root] + [os.path.join(root, f) for f in files]:
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if stat.S_ISLNK(st.st_mode):
            continue
        acl = False
        for n in ("system.posix_acl_access", "system.posix_acl_default"):
            try:
                os.getxattr(p, n, follow_symlinks=False)
                acl = True
            except OSError:
                pass
        if acl or (stat.S_IMODE(st.st_mode) & 0o077):
            bad += 1
print("home private: OK" if not bad else f"home private: {bad} path(s) still group/other-accessible or ACLed")
sys.exit(1 if bad else 0)
' "$KHOME"
fi
echo "setup-venv: done"
