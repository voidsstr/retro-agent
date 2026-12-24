#!/bin/bash
# CC wrapper for the pgo-host bisection experiments (build/cand-pgo/experiments only; pgo_build.sh is untouched).
#  CCW_NOPROF_RE : extended regex; a compile whose source path matches gets no -fprofile-use* / -fprofile-partial-training
#  CCW_ADD_RE + CCW_ADD : a compile whose source path matches gets the extra flags in CCW_ADD
src=""
for a in "$@"; do case "$a" in *.c) src="$a";; esac; done
args=("$@")
if [ -n "$src" ] && [ -n "${CCW_NOPROF_RE:-}" ] && [[ "$src" =~ $CCW_NOPROF_RE ]]; then
  args=()
  for a in "$@"; do case "$a" in -fprofile-use*|-fprofile-partial-training|-fprofile-correction) ;; *) args+=("$a");; esac; done
  echo "ccwrap: no profile for $src" >> "${CCW_LOG:-/dev/null}"
fi
if [ -n "$src" ] && [ -n "${CCW_ADD_RE:-}" ] && [[ "$src" =~ $CCW_ADD_RE ]]; then
  args+=( ${CCW_ADD} )
  echo "ccwrap: $CCW_ADD for $src" >> "${CCW_LOG:-/dev/null}"
fi
exec i686-w64-mingw32-gcc "${args[@]}"
