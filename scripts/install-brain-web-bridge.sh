#!/usr/bin/env bash
# Install the fleet brain's web bridge as a systemd --user unit
# (scripts/retro-brain-web-bridge.service -> scripts/retro_brain_web_bridge.py).
#
#   bash scripts/install-brain-web-bridge.sh             # install + enable; does NOT start it
#   bash scripts/install-brain-web-bridge.sh --start     # ...and (re)start it now
#   bash scripts/install-brain-web-bridge.sh --uninstall # stop, disable, remove the unit
#
# Options:
#   --repo DIR        the checkout the unit runs (default: the one this script is in)
#   --allow-worktree  allow --repo to be a .claude/worktrees/ checkout (it is removed
#                     when its topic is done, and the unit would then run nothing)
#   --dry-run         say what would be done; change nothing
#
# It enables the unit so it comes back after a reboot (with linger on), but it
# never STARTS it unless asked: start it only once retro-chat-brain runs the
# web-aware brain, or the old brain answers web chats as if they were retro PCs.
#
# It never prints the token: it reports only whether the bridge can find
# LANPARTY_BRAIN_BRIDGE_TOKEN where the unit will look (~/.reusable-agents/secrets.env -
# the unit does not inherit this shell's environment).
set -euo pipefail

UNIT=retro-brain-web-bridge
UNIT_SRC_REPO=/home/voidsstr/development/retro-agent   # the path written in the unit file
PY="${BRIDGE_PYTHON:-/usr/bin/python3}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
START=0 UNINSTALL=0 DRY=0 ALLOW_WT=0

while [ $# -gt 0 ]; do
  case "$1" in
    --start) START=1 ;;
    --uninstall) UNINSTALL=1 ;;
    --dry-run) DRY=1 ;;
    --allow-worktree) ALLOW_WT=1 ;;
    --repo) shift; [ $# -gt 0 ] || { echo "--repo needs a directory" >&2; exit 2; }
            REPO="$(cd "$1" 2>/dev/null && pwd)" || { echo "no such directory: $1" >&2; exit 2; } ;;
    -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done

UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT_FILE="$UNIT_DIR/$UNIT.service"
run() {
  if [ "$DRY" = 1 ]; then echo "would run: $*"; else "$@"; fi
}

if [ "$UNINSTALL" = 1 ]; then
  echo "Removing $UNIT"
  run systemctl --user disable --now "$UNIT" 2>/dev/null || true
  if [ -e "$UNIT_FILE" ]; then run rm -f "$UNIT_FILE"; fi
  run systemctl --user daemon-reload
  echo "Removed. (Its job file ~/.retro-fleet/brain-web-bridge/ is left in place.)"
  exit 0
fi

SCRIPT="$REPO/scripts/retro_brain_web_bridge.py"
SRC_UNIT="$REPO/scripts/$UNIT.service"
case "$REPO/" in
  */.claude/worktrees/*)
    if [ "$ALLOW_WT" != 1 ]; then
      echo "REFUSING: $REPO is a worktree - the unit would run code from a directory that is" >&2
      echo "removed when its topic is finished. Land the bridge on master and run this from the" >&2
      echo "main tree, or pass --repo <main tree> (or --allow-worktree if you really mean it)." >&2
      exit 1
    fi ;;
esac
for f in "$SCRIPT" "$SRC_UNIT" "$REPO/scripts/retro_brain_backends.py"; do
  [ -f "$f" ] || { echo "REFUSING: $f does not exist (is the bridge on this checkout yet?)" >&2; exit 1; }
done
[ -x "$PY" ] || { echo "REFUSING: $PY is not an executable python" >&2; exit 1; }
"$PY" -I -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())' "$SCRIPT" \
  || { echo "REFUSING: $SCRIPT does not parse" >&2; exit 1; }

echo "Installing $UNIT -> $UNIT_FILE (runs $SCRIPT)"
run mkdir -p "$UNIT_DIR"
if [ "$DRY" = 1 ]; then
  echo "would write the unit with repo $REPO and python $PY"
else
  tmp="$(mktemp "$UNIT_DIR/.$UNIT.XXXXXX")"
  REPO_ESC=$(printf '%s' "$REPO" | sed 's/[&|\\]/\\&/g')
  PY_ESC=$(printf '%s' "$PY" | sed 's/[&|\\]/\\&/g')
  sed -e "s|$UNIT_SRC_REPO|$REPO_ESC|g" -e "s|/usr/bin/python3|$PY_ESC|g" "$SRC_UNIT" > "$tmp"
  chmod 0644 "$tmp"
  mv -f "$tmp" "$UNIT_FILE"
  grep -qxF "ExecStart=$PY -I $SCRIPT" "$UNIT_FILE" \
    || { echo "REFUSING: the written unit does not run $SCRIPT - check $UNIT_FILE" >&2; exit 1; }
fi
run systemctl --user daemon-reload
run systemctl --user enable "$UNIT"

# What the unit will see: no LANPARTY_* from this shell, only the secrets file.
echo "--- configuration as the unit will see it (the token itself is never shown)"
env -i HOME="$HOME" PATH=/usr/bin:/bin "$PY" -I "$SCRIPT" --check || \
  echo "NOTE: the bridge has no usable token yet - it will run but stay offline until" \
       "LANPARTY_BRAIN_BRIDGE_TOKEN is in ~/.reusable-agents/secrets.env (vault:" \
       "fleet-lanparty-brain-bridge-token)."

linger="$(loginctl show-user "${USER:-$(id -un)}" -p Linger 2>/dev/null || true)"
if [ "$linger" != "Linger=yes" ]; then
  echo "NOTE: linger is not on ('$linger'): no --user unit starts until somebody logs in."
  echo "      Fix once with: loginctl enable-linger ${USER:-$(id -un)}"
fi

if [ "$START" = 1 ]; then
  echo "Starting $UNIT"
  run systemctl --user restart "$UNIT"
  [ "$DRY" = 1 ] || systemctl --user --no-pager status "$UNIT" 2>/dev/null | grep -E 'Loaded:|Active:' || true
else
  echo "Enabled but NOT started. Start it with: systemctl --user start $UNIT"
  echo "(only once retro-chat-brain runs the web-aware brain)"
fi
echo "Logs:   journalctl --user -u $UNIT -f"
echo "Health: python3 scripts/fleet/host-duties.py   (probe: fleet brain web bridge reaches the site)"
