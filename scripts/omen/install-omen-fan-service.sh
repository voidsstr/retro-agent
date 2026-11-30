#!/usr/bin/env bash
# Install, upgrade or remove the retro OMEN fan service (a root system unit).
#
#   sudo bash scripts/omen/install-omen-fan-service.sh [--group NAME] [--expect-sha256 HEX]
#   sudo bash scripts/omen/install-omen-fan-service.sh --uninstall
#        bash scripts/omen/install-omen-fan-service.sh --dry-run [...]   # no root: print the plan
#
# Install does, printing each action as it does it ("+ ..." = ran it):
#   1. copies omen_fan_service.py to /opt/retro-omen-fan/ (root:root, dir 0755, file 0644)
#   2. copies retro-omen-fan.service to /etc/systemd/system/ (root:root 0644)
#   3. writes /etc/retro-omen-fan/omen-fan.env (RETRO_OMEN_FAN_GROUP=<group>, default voidsstr)
#   4. systemctl daemon-reload, enable, start - and restart ONLY if a file changed
#   5. asks the running service for its status, through the installed copy
# --uninstall first asks the service for AUTO (or, if it is not running, sends
# AUTO once through the installed copy), then stops, disables and removes it all.
#
# Root never runs code from this checkout: the files are COPIED (to root-owned
# 0600 temp files, checked there, then made 0644 and moved into place), and the
# only Python run as root is the root-owned copy in /opt. The service itself
# refuses to run as root from any path a non-root user could change. This
# script is in the checkout too, so read it (and the diff) before you sudo it;
# --expect-sha256 pins the exact service file you reviewed.
#
# Re-running is safe: unchanged files are left alone and a running service is
# NOT restarted (a restart would end a MAX hold: it sends AUTO going down and
# again coming up).
set -euo pipefail
umask 022
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C

UNIT=retro-omen-fan.service
DEST=/opt/retro-omen-fan
SVC=omen_fan_service.py
UNIT_PATH=/etc/systemd/system/$UNIT
ENV_DIR=/etc/retro-omen-fan
ENV_FILE=$ENV_DIR/omen-fan.env
SOCK=/run/retro-omen-fan/omen.sock
PY=/usr/bin/python3
EXEC_LINE="ExecStart=/usr/bin/python3 -I -S -B /opt/retro-omen-fan/omen_fan_service.py"
MARKER="# retro-omen-fan-service: runs as root from /opt/retro-omen-fan (see install-omen-fan-service.sh)"
MAX_SOURCE_BYTES=262144

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
SELF="$HERE/$(basename "${BASH_SOURCE[0]}")"

die()  { echo "error: $*" >&2; exit 1; }
say()  { echo "  $*"; }
# run CMD...: print it, then run it - or, with --dry-run, only print it.
run()  { if [ "$DRY" = 1 ]; then echo "  would: $*"; else echo "  + $*"; "$@"; fi; }
sha()  { sha256sum -- "$1" | cut -c1-64; }

MODE=install
GROUP=voidsstr
EXPECT=""
DRY=0
while [ $# -gt 0 ]; do
    case "$1" in
        --uninstall)       MODE=uninstall ;;
        --group)           [ $# -ge 2 ] || die "--group needs a name"; GROUP="$2"; shift ;;
        --group=*)         GROUP="${1#*=}" ;;
        --expect-sha256)   [ $# -ge 2 ] || die "--expect-sha256 needs a hash"; EXPECT="$2"; shift ;;
        --expect-sha256=*) EXPECT="${1#*=}" ;;
        --dry-run)         DRY=1 ;;
        -h|--help)         sed -n '2,27p' "$SELF"; exit 0 ;;
        *)                 die "unknown argument: $1 (see --help)" ;;
    esac
    shift
done
[[ "$GROUP" =~ ^[A-Za-z_][A-Za-z0-9_.-]{0,31}$ ]] || die "not a group name: $GROUP"
[ -z "$EXPECT" ] || [[ "$EXPECT" =~ ^[0-9a-f]{64}$ ]] || die "--expect-sha256 wants 64 lowercase hex digits"
if [ "$DRY" = 0 ] && [ "$(id -u)" -ne 0 ]; then
    die "run with sudo (or add --dry-run to print the plan without changing anything)"
fi
[ "$DRY" = 1 ] && echo "DRY RUN: nothing will be changed"

# place SRC DST MODE CHECK: copy SRC to DST as root:root MODE, via a root-owned
# 0600 temp file that CHECK validates first. Sets PLACED=1 when DST changed.
place() {
    local src="$1" dst="$2" mode="$3" check="$4" tmp
    if [ "$DRY" = 1 ]; then
        if [ -f "$dst" ] && cmp -s -- "$src" "$dst"; then
            say "unchanged: $dst (sha256 $(sha "$src"))"
        else
            echo "  would: install -o root -g root -m $mode $src $dst (sha256 $(sha "$src"))"
            PLACED=1
        fi
        return 0
    fi
    tmp="$(dirname "$dst")/.$(basename "$dst").new.$$"
    rm -f -- "$tmp"
    install -o root -g root -m 0600 -- "$src" "$tmp"
    if ! "$check" "$tmp"; then
        rm -f -- "$tmp"
        die "$src failed its check (see above); nothing was replaced"
    fi
    if [ -f "$dst" ] && cmp -s -- "$tmp" "$dst"; then
        rm -f -- "$tmp"
        say "unchanged: $dst (sha256 $(sha "$dst"))"
        return 0
    fi
    chmod "$mode" -- "$tmp"
    mv -f -- "$tmp" "$dst"
    echo "  + installed $dst (root:root $mode, sha256 $(sha "$dst"))"
    PLACED=1
}

# Checks run on the root-owned temp copy, never on the checkout file.
check_service() {
    local f="$1" got
    if [ "$(sed -n 2p -- "$f")" != "$MARKER" ]; then
        echo "  $SVC does not carry the service marker on line 2" >&2
        return 1
    fi
    if [ -n "$EXPECT" ]; then
        got="$(sha "$f")"
        if [ "$got" != "$EXPECT" ]; then
            echo "  sha256 $got is not the expected $EXPECT" >&2
            return 1
        fi
        say "sha256 matches --expect-sha256"
    fi
    # Parse (not run) the copy with the system interpreter, isolated.
    "$PY" -I -S -B -c 'import ast, sys; ast.parse(open(sys.argv[1], "rb").read(), sys.argv[1])' "$f"
}

check_unit() {
    local f="$1" execs
    execs="$(grep -E '^[[:space:]]*Exec' -- "$f" || true)"
    if [ "$execs" != "$EXEC_LINE" ]; then
        echo "  $UNIT must have exactly one Exec line: $EXEC_LINE" >&2
        echo "  it has: ${execs:-none}" >&2
        return 1
    fi
}

check_sources() {
    local f sz
    for f in "$HERE/$SVC" "$HERE/$UNIT"; do
        [ -f "$f" ] && [ ! -L "$f" ] || die "$f is missing or not a regular file"
        sz="$(stat -c %s -- "$f")"
        [ "$sz" -le "$MAX_SOURCE_BYTES" ] || die "$f is $sz bytes - not the file this installer expects"
    done
    if [ "$DRY" = 1 ] && [ -n "$EXPECT" ]; then
        if [ "$(sha "$HERE/$SVC")" = "$EXPECT" ]; then say "sha256 of $SVC matches --expect-sha256"
        else die "sha256 of $HERE/$SVC is $(sha "$HERE/$SVC"), not $EXPECT"; fi
    fi
}

do_install() {
    local board changed=0 unit_changed=0 want
    echo "retro-omen-fan: install from $HERE"
    board="$(cat /sys/class/dmi/id/board_name 2>/dev/null || echo unknown)"
    say "board: $board"
    [ "$board" = 8D2C ] || echo "  WARNING: board $board is not 8D2C - the service will run, report status and refuse fan control" >&2
    getent group "$GROUP" >/dev/null || die "group $GROUP does not exist (create it, or pass --group)"
    say "socket group: $GROUP - every user whose primary group it is, plus listed members:" \
        "$(getent group "$GROUP" | cut -d: -f4 | sed 's/^$/none/')"
    check_sources

    # 1. the service, copied - never run from the checkout
    if [ -d "$DEST" ] && [ "$(stat -c '%U:%G %a' "$DEST")" = "root:root 755" ]; then
        say "exists: $DEST (root:root 755)"
    else
        run install -d -o root -g root -m 0755 "$DEST"
    fi
    PLACED=0; place "$HERE/$SVC" "$DEST/$SVC" 0644 check_service
    [ "$PLACED" = 1 ] && changed=1

    # 2. the unit
    PLACED=0; place "$HERE/$UNIT" "$UNIT_PATH" 0644 check_unit
    [ "$PLACED" = 1 ] && { changed=1; unit_changed=1; }

    # 3. the socket group
    want="RETRO_OMEN_FAN_GROUP=$GROUP"
    if [ -f "$ENV_FILE" ] && [ "$(cat -- "$ENV_FILE")" = "$want" ]; then
        say "unchanged: $ENV_FILE ($want)"
    elif [ "$DRY" = 1 ]; then
        echo "  would: write $ENV_FILE ($want)"
        changed=1
    else
        install -d -o root -g root -m 0755 "$ENV_DIR"
        printf '%s\n' "$want" > "$ENV_FILE.new.$$"
        chown root:root "$ENV_FILE.new.$$"; chmod 0644 "$ENV_FILE.new.$$"
        mv -f "$ENV_FILE.new.$$" "$ENV_FILE"
        echo "  + wrote $ENV_FILE ($want)"
        changed=1
    fi

    # 4. systemd
    [ "$unit_changed" = 1 ] && run systemctl daemon-reload
    if systemctl is-enabled --quiet "$UNIT" 2>/dev/null; then
        say "already enabled: $UNIT"
    else
        run systemctl enable "$UNIT"
    fi
    if systemctl is-active --quiet "$UNIT" 2>/dev/null; then
        if [ "$changed" = 1 ]; then
            say "files changed: restarting (this ends a MAX hold, if any: AUTO going down and coming up)"
            run systemctl restart "$UNIT"
        else
            say "running and unchanged: left running (a restart would end a MAX hold)"
        fi
    else
        run systemctl start "$UNIT"
    fi

    # 5. ask it, through the installed root-owned copy
    if [ "$DRY" = 0 ]; then
        local i
        for i in $(seq 1 20); do [ -S "$SOCK" ] && break; sleep 0.5; done
        if [ -S "$SOCK" ]; then
            say "socket: $SOCK ($(stat -c '%U:%G %a' "$SOCK"))"
            say "status:"
            "$PY" -I -S -B "$DEST/$SVC" --status --socket "$SOCK" | sed 's/^/    /' || true
        else
            echo "  WARNING: no socket at $SOCK after 10 s - see: journalctl -u $UNIT -n 50" >&2
        fi
    fi
    local head="Done."
    [ "$DRY" = 1 ] && head="Dry run: nothing was changed. With sudo and without --dry-run it does the above; then:"
    cat <<EOF

$head
  service   systemctl status $UNIT
  journal   journalctl -u $UNIT -f
  status    python3 $DEST/$SVC --status          (as a member of group $GROUP)
  check     sudo python3 -I -S -B $DEST/$SVC --check   (read-only, sends nothing)
  remove    sudo bash $SELF --uninstall
EOF
}

do_uninstall() {
    local active=0
    echo "retro-omen-fan: uninstall"
    systemctl is-active --quiet "$UNIT" 2>/dev/null && active=1
    if [ "$active" = 1 ] && [ -S "$SOCK" ] && [ -f "$DEST/$SVC" ]; then
        say "asking the running service to hand the fans back to BIOS auto first:"
        run "$PY" -I -S -B "$DEST/$SVC" --set auto --socket "$SOCK" \
            --requested-by "installer (uninstall)" --reason "the fan service is being removed" \
            || echo "  (no confirmed AUTO - see above; continuing: stopping the service sends AUTO if it held MAX)" >&2
    fi
    if [ -f "$UNIT_PATH" ] || systemctl is-enabled --quiet "$UNIT" 2>/dev/null; then
        run systemctl disable --now "$UNIT"
    else
        say "absent: $UNIT"
    fi
    if [ "$active" = 0 ] && [ -f "$DEST/$SVC" ]; then
        say "the service was not running: AUTO once through the installed copy (it does nothing if"
        say "acpi_call is not loaded or an omenfan TUI is in control):"
        run "$PY" -I -S -B "$DEST/$SVC" --release || echo "  (--release did not confirm AUTO - see above)" >&2
    fi
    if [ -f "$UNIT_PATH" ]; then
        run rm -f "$UNIT_PATH"
        run systemctl daemon-reload
    else
        say "absent: $UNIT_PATH"
    fi
    if [ -e "$DEST" ]; then run rm -rf "$DEST"; else say "absent: $DEST"; fi
    if [ -e "$ENV_DIR" ]; then run rm -rf "$ENV_DIR"; else say "absent: $ENV_DIR"; fi
    say "acpi_call stays loaded until the next boot (sudo modprobe -r acpi_call removes it -"
    say "only when no omenfan TUI is running)."
    echo "Done."
}

if [ "$MODE" = uninstall ]; then do_uninstall; else do_install; fi
