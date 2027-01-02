#!/usr/bin/env bash
# Install the retro chat brain's idea builder as systemd --user units:
#   retro-brain-idea-builder  scripts/retro_idea_builder.py (builds approved LAN party ideas)
#   retro-ideas-http          scripts/retro_ideas_http.py (serves their web pages on :8182)
#
#   bash scripts/install-idea-builder.sh             # check, install + enable; does NOT start it
#   bash scripts/install-idea-builder.sh --start     # ...and (re)start it now
#   bash scripts/install-idea-builder.sh --uninstall # stop, disable, remove the unit
#
# The unit runs the main checkout (/home/voidsstr/development/retro-agent), never
# a worktree. The workshop ~/retro-idea-workshop/ is left in place on uninstall.
set -euo pipefail

UNIT=retro-brain-idea-builder
HTTP=retro-ideas-http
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
  systemctl --user disable --now "$UNIT" "$HTTP" 2>/dev/null || true
  rm -f "$UNIT_DIR/$UNIT.service" "$UNIT_DIR/$HTTP.service"
  systemctl --user daemon-reload
  echo "Removed $UNIT and $HTTP (the workshop and ~/retro-ideas-serve are kept)."
  exit 0
fi

[ -f "$MAIN/scripts/retro_idea_builder.py" ] || { echo "$MAIN has no scripts/retro_idea_builder.py: merge the branch first" >&2; exit 2; }
command -v bwrap >/dev/null || echo "WARNING: bubblewrap (bwrap) is missing: the model's run actions will be refused" >&2
/usr/bin/python3 "$MAIN/scripts/retro_idea_builder.py" --check || { echo "the check failed: not installing" >&2; exit 1; }
mkdir -p "$UNIT_DIR"
install -m 0644 "$MAIN/scripts/$UNIT.service" "$UNIT_DIR/$UNIT.service"
install -m 0644 "$MAIN/scripts/$HTTP.service" "$UNIT_DIR/$HTTP.service"
mkdir -p "$HOME/retro-ideas-serve"
systemctl --user daemon-reload
systemctl --user enable "$UNIT" "$HTTP" >/dev/null
echo "Installed and enabled $UNIT and $HTTP."
if [ "$START" = 1 ]; then
  systemctl --user restart "$HTTP" "$UNIT"
  sleep 3
  systemctl --user --no-pager --lines=5 status "$HTTP" "$UNIT" || true
else
  echo "Not started: run again with --start."
fi
