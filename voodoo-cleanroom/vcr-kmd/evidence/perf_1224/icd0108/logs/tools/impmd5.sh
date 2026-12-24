#!/usr/bin/env bash
# impmd5.sh DLL...: the md5 of the DLL's named imports as S5 reported it (8a3216ff for S4's 26623b36 and
# S5's f4cc1a6b): objdump -p's import rows "<dll> <name>", sorted in the en_US.UTF-8 collation.
for f in "$@"; do
  printf '%s  %s (%s names)\n' \
    "$(i686-w64-mingw32-objdump -p "$f" | awk '/DLL Name:/{d=$3} $2=="<none>"{print d, $4}' | LC_ALL=en_US.UTF-8 sort | md5sum | cut -c1-32)" \
    "$(basename "$f")" \
    "$(i686-w64-mingw32-objdump -p "$f" | awk '$2=="<none>"' | wc -l)"
done
