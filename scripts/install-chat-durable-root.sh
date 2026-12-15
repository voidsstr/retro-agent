#!/usr/bin/env bash
# Make the retro chat's state survive a HOST REBOOT (2026-12-15).
#
# /tmp is tmpfs here, and /tmp/retro-chat holds every prompt waiting for the
# brain, the one it is running and the answers held for a box that is off. This
# moves it to ~/.retro-fleet/chat and leaves /tmp/retro-chat as a symlink, so
# every tool keeps its path. A user tmpfiles.d line re-creates the link at each
# boot (the user manager runs it before basic.target, i.e. before the chat
# services - linger starts that manager at boot). Idempotent.
set -euo pipefail
LINK=/tmp/retro-chat
DURABLE="${RETRO_CHAT_DURABLE_ROOT:-$HOME/.retro-fleet/chat}"
UNITS="retro-brain-web-bridge retro-chat-brain retro-chat-daemon"

mkdir -p "$DURABLE" "$HOME/.config/user-tmpfiles.d"
printf 'L %s - - - - %s\n' "$LINK" "$DURABLE" > "$HOME/.config/user-tmpfiles.d/retro-chat.conf"

if [ -L "$LINK" ] && [ "$(readlink "$LINK")" = "$DURABLE" ]; then
    echo "already durable: $LINK -> $DURABLE"
    exit 0
fi

echo "stopping the chat services to move live state"
systemctl --user stop $UNITS
if [ -d "$LINK" ] && [ ! -L "$LINK" ]; then
    # merge, never overwrite what is already in the durable dir
    cp -a --update=none "$LINK"/. "$DURABLE"/
    n_src=$(find "$LINK" -type f | wc -l)
    n_dst=$(find "$DURABLE" -type f | wc -l)
    if [ "$n_dst" -lt "$n_src" ]; then
        echo "COPY SHORT ($n_dst < $n_src files) - leaving $LINK in place" >&2
        systemctl --user start $UNITS
        exit 1
    fi
    mv "$LINK" "$LINK.pre-durable.$$"
fi
ln -sfn "$DURABLE" "$LINK"
systemctl --user start $UNITS
readlink "$LINK"
echo "done; the old tmpfs copy (if any) is $LINK.pre-durable.$$ - delete it once satisfied"
