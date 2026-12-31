#!/usr/bin/env bash
# Install the retro chat brain's idea builder as a systemd --user unit
# (scripts/retro-brain-idea-builder.service -> scripts/retro_idea_builder.py).
#
#   bash scripts/install-idea-builder.sh             # check, install + enable; does NOT start it
#   bash scripts/install-idea-builder.sh --start     # ...and (re)start it now
#   bash scripts/install-idea-builder.sh --uninstall # stop, disable, remove the unit
#
# The unit runs the main checkout (/home/voidsstr/development/retro-agent), never
# a worktree. The workshop ~/retro-idea-workshop/ is left in place on uninstall.
set -euo pipefail

UNIT=retro-brain-idea-builder
MAIN=/home/voidsstr/development/retro-agent
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
START=0 UNINSTALL=0
for a in "$@"; do
  case "$a" in
    --start) START=1 ;;
    --uninstall) UNINSTALL=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown option: $a (see --help)" >&2; exit 2 ;;
  esac
done

if [ "$UNINSTALL" = 1 ]; then
  systemctl --user disable --now "$UNIT" 2>/dev/null || true
  rm -f "$UNIT_DIR/$UNIT.service"
  systemctl --user daemon-reload
  echo "Removed $UNIT (the workshop folder is kept)."
  exit 0
fi

[ -f "$MAIN/scripts/retro_idea_builder.py" ] || { echo "$MAIN has no scripts/retro_idea_builder.py: merge the branch first" >&2; exit 2; }
command -v bwrap >/dev/null || echo "WARNING: bubblewrap (bwrap) is missing: the model's run actions will be refused" >&2
/usr/bin/python3 "$MAIN/scripts/retro_idea_builder.py" --check || { echo "the check failed: not installing" >&2; exit 1; }
mkdir -p "$UNIT_DIR"
install -m 0644 "$MAIN/scripts/$UNIT.service" "$UNIT_DIR/$UNIT.service"
systemctl --user daemon-reload
systemctl --user enable "$UNIT" >/dev/null
echo "Installed and enabled $UNIT."
if [ "$START" = 1 ]; then
  systemctl --user restart "$UNIT"
  sleep 3
  systemctl --user --no-pager --lines=5 status "$UNIT" || true
else
  echo "Not started: run again with --start."
fi
