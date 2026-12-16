#!/usr/bin/env bash
# Rollout steps 3-5 of scripts/knowledge/DESIGN.md §11.6 (scripts/README-knowledge.md
# has the whole runbook). Idempotent.
#
#   bash scripts/knowledge/install.sh [--dry-run] [--repo DIR] [--allow-worktree]
#
#   3. setup-venv.sh: venv, model, private home
#   4. the private override (+ private eval) from the host runbook repo
#      (~/development/host-standup/config/retro-knowledge/ -> ~/.config/retro-knowledge/,
#      0600, only when different), then `retro_knowledge.py mirrors --fix-remotes`
#      and `--clone-missing`
#   5. the systemd --user unit installed with this checkout's path, enabled and
#      started; waits until status.json leaves phase "starting"; restarts
#      retro-gameservers-watch (its HOST_USER_SERVICES now lists retro-knowledge)
#
# NOT done here (operator steps in the runbook): restarting retro-chat-brain
# (only when its inbox processing/ dir is empty) and `sudo bash dashboard/install.sh`.
set -euo pipefail

UNIT=retro-knowledge
UNIT_SRC_REPO=/home/voidsstr/development/retro-agent    # the path written in the unit file
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
PRIVATE="${HOST_STANDUP_DIR:-$HOME/development/host-standup}/config/retro-knowledge"
CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/retro-knowledge"
KHOME="${RETRO_KNOWLEDGE_HOME:-$HOME/.retro-fleet/knowledge}"
VPY="$KHOME/venv/bin/python"
DRY=0 ALLOW_WT=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --allow-worktree) ALLOW_WT=1 ;;
    --repo) shift; REPO="$(cd "${1:?--repo needs a directory}" && pwd)" ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done
run() { if [ "$DRY" = 1 ]; then echo "would run: $*"; else "$@"; fi; }

case "$REPO/" in
  */.claude/worktrees/*)
    if [ "$ALLOW_WT" != 1 ]; then
      echo "REFUSING: $REPO is a worktree - the unit would run code from a directory that is" >&2
      echo "removed when its topic is finished. Land on master and run this from the main tree." >&2
      exit 1
    fi ;;
esac
for f in "$REPO/scripts/retro_knowledge.py" "$REPO/scripts/knowledge/service.py" "$REPO/scripts/$UNIT.service"; do
  [ -f "$f" ] || { echo "REFUSING: $f does not exist (is the knowledge service on this checkout?)" >&2; exit 1; }
done

echo "== step 3: venv, model, private home"
if [ "$DRY" = 1 ]; then bash "$REPO/scripts/knowledge/setup-venv.sh" --dry-run
else bash "$REPO/scripts/knowledge/setup-venv.sh"; fi

echo "== step 4: private override config"
run mkdir -p "$CFG_DIR"
run chmod 0700 "$CFG_DIR"
for f in config.json eval-private.json; do
  src="$PRIVATE/$f" dst="$CFG_DIR/$f"
  if [ ! -f "$src" ]; then
    echo "  $f: not in $PRIVATE - public sources only (the safe default)"
    continue
  fi
  if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
    echo "  $f: current"
  else
    run install -m 0600 "$src" "$dst"
    echo "  $f: installed"
  fi
done
"$VPY" -I -c 'import json,sys; json.load(open(sys.argv[1]))' "$CFG_DIR/config.json" 2>/dev/null \
  || [ ! -f "$CFG_DIR/config.json" ] || { echo "REFUSING: $CFG_DIR/config.json is not valid JSON" >&2; exit 1; }
run "$VPY" "$REPO/scripts/retro_knowledge.py" mirrors --clone-missing || echo "NOTE: some mirrors could not be cloned (see above)"
run "$VPY" "$REPO/scripts/retro_knowledge.py" mirrors --fix-remotes

echo "== step 5: the unit"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT_FILE="$UNIT_DIR/$UNIT.service"
run mkdir -p "$UNIT_DIR"
if [ "$DRY" = 1 ]; then
  echo "would write $UNIT_FILE with repo $REPO"
else
  tmp="$(mktemp "$UNIT_DIR/.$UNIT.XXXXXX")"
  REPO_ESC=$(printf '%s' "$REPO" | sed 's/[&|\\]/\\&/g')
  sed -e "s|$UNIT_SRC_REPO|$REPO_ESC|g" "$REPO/scripts/$UNIT.service" > "$tmp"
  chmod 0644 "$tmp"
  if [ -f "$UNIT_FILE" ] && cmp -s "$tmp" "$UNIT_FILE"; then rm -f "$tmp"; echo "  unit: current"
  else mv -f "$tmp" "$UNIT_FILE"; echo "  unit: installed"; fi
  grep -qF "$REPO/scripts/retro_knowledge.py serve" "$UNIT_FILE" \
    || { echo "REFUSING: the written unit does not run $REPO/scripts/retro_knowledge.py" >&2; exit 1; }
fi
run systemctl --user daemon-reload
run systemctl --user enable "$UNIT"
if systemctl --user is-active --quiet "$UNIT"; then run systemctl --user restart "$UNIT"
else run systemctl --user start "$UNIT"; fi

if [ "$DRY" != 1 ]; then
  STATUS="${RETRO_KNOWLEDGE_STATUS:-${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/retro-knowledge/status.json}"
  echo "waiting for $STATUS to leave phase 'starting' (up to 120 s)"
  phase=""
  for _ in $(seq 1 60); do
    phase="$("$VPY" -I -c 'import json,sys,time
try:
    d = json.load(open(sys.argv[1]))
    print(d.get("phase") if time.time() - float(d.get("ts", 0)) < 180 else "stale")
except Exception:
    print("absent")' "$STATUS")"
    case "$phase" in ready|degraded|paused) break ;; esac
    sleep 2
  done
  echo "  phase: $phase"
  case "$phase" in
    ready|degraded) ;;
    paused) echo "WARNING: chat ingestion is PAUSED (a redaction literal source failed) - see retro_knowledge.py status" ;;
    *) echo "WARNING: the service did not report in - journalctl --user -u $UNIT" ;;
  esac
fi
if systemctl --user is-active --quiet retro-gameservers-watch; then
  run systemctl --user restart retro-gameservers-watch
  echo "  retro-gameservers-watch restarted (it now watches $UNIT)"
fi
echo "install: done. Next (runbook): restart retro-chat-brain when its inbox processing/ is empty;"
echo "         operator: sudo bash dashboard/install.sh"
