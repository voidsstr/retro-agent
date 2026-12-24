#!/bin/bash
# CC wrapper for one experiment: every compile as given, plus -fno-tree-vectorize for drivers/glide/fxvb.c only
for a in "$@"; do
  case "$a" in *drivers/glide/fxvb.c) exec i686-w64-mingw32-gcc "$@" -fno-tree-vectorize;; esac
done
exec i686-w64-mingw32-gcc "$@"
