#!/bin/sh
# Build d3noq.dll: every export of the image's own opengl32.dll (Wine 8.0, i386) forwarded to it,
# glDrawElements wrapped (d3noq.c). Run from this folder; needs docker (retro-wine-gl:bookworm) and
# mingw-w64 (i686-w64-mingw32-gcc). --no-insert-timestamp makes the build reproducible.
set -e
docker run --rm --network none -v "$PWD":/o retro-wine-gl:bookworm sh -c \
  'cp /usr/lib/i386-linux-gnu/wine/i386-windows/opengl32.dll /o/wine_opengl32.dll; chown 1000:1000 /o/wine_opengl32.dll'
i686-w64-mingw32-objdump -p wine_opengl32.dll |
  awk '/Ordinal\/Name Pointer\] Table/{f=1;next} f&&/^\t\[/{print $NF;next} f&&!/^\t/{if(n++>0)f=0}' > d3noq_exports.txt
{ echo "LIBRARY d3noq.dll"; echo "EXPORTS"
  while read n; do
    if [ "$n" = glDrawElements ]; then echo "    glDrawElements=noq_glDrawElements@16"; else echo "    $n=opengl32.$n"; fi
  done < d3noq_exports.txt; } > d3noq.def
rm -f wine_opengl32.dll d3noq_exports.txt
i686-w64-mingw32-gcc -O2 -Wall -Werror -shared -Wl,--no-insert-timestamp -o d3noq.dll d3noq.c d3noq.def -lopengl32 -static-libgcc
echo "$(grep -c '=opengl32\.' d3noq.def) forwarded, $(i686-w64-mingw32-objdump -p d3noq.dll | grep -c 'glDrawElements') glDrawElements lines; md5 $(md5sum d3noq.dll | cut -d' ' -f1)"
