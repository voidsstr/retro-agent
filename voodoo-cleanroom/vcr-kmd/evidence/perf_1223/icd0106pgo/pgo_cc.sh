#!/bin/bash
# pgo_cc.sh - the compiler pgo_build.sh use runs when PGO_NOPROF names source files (paths relative to
# src/mesa, as make passes them, e.g. tnl/t_vb_texgen.c). A compile of one of those files loses
# -fprofile-use=*, -fprofile-partial-training and -fprofile-correction and is otherwise unchanged; every
# other command goes to i686-w64-mingw32-gcc exactly as given. Each changed compile is logged to
# PGO_CC_LOG as "noprof <file>", which pgo_build.sh counts. Why a file would want this: README.md
# ("Equivalence"): t_vb_texgen.c's profile makes gcc keep an exact 1/sqrtf in build_f3, plain uses rsqrtss.
# Our own code (MIT, as the ICD).
set -u
src=""
for a in "$@"; do case "$a" in *.c) src="$a";; esac; done
if [ -n "$src" ]; then
  for f in ${PGO_NOPROF:-}; do
    if [ "$src" = "$f" ]; then
      args=()
      for a in "$@"; do
        case "$a" in -fprofile-use=*|-fprofile-partial-training|-fprofile-correction) ;; *) args+=("$a");; esac
      done
      echo "noprof $src" >> "${PGO_CC_LOG:?pgo_cc.sh: PGO_CC_LOG is not set}" || exit 1
      exec i686-w64-mingw32-gcc "${args[@]}"
    fi
  done
fi
exec i686-w64-mingw32-gcc "$@"
