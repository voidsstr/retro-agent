# ddglide - an SS2-scope DirectDraw / Direct3D (DX6) -> Glide 3 translator for the
# Voodoo 5 6000 on .124. Builds ddraw.dll (placed beside the game exe; it loads
# our h5 glide3x.dll and forwards Glide's own DirectDraw calls to the system ddraw).
#   make          -> out/ddraw.dll
#   make check    -> host tests (tests/python/test_ddglide.py)
CROSS   ?= i686-w64-mingw32-
CC      := $(CROSS)gcc
OUT     := out
# the Glide 3 h5 headers (types and constants only; every function is resolved at
# run time from glide3x.dll). The fork lives in the main checkout's build tree.
GLIDEINC ?= $(firstword $(wildcard ../build/retro3dfx-glide/glide3x/h5/glide3/src \
            $(HOME)/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src))
GLIDEINC2 := $(GLIDEINC)/../../incsrc
GLIDEINC3 := $(GLIDEINC)/../../../../swlibs/fxmisc
FOGDIR  := ../vcr-kmd
CFLAGS  := -O2 -march=i686 -mtune=athlon-xp -Wall -Wextra -Wno-unused-parameter \
           -Wno-missing-field-initializers -Wno-cast-function-type -fno-strict-aliasing \
           -D__WIN32__ -DH3 -DHAVE_STDINT_H -I. -I$(GLIDEINC) -I$(GLIDEINC2) -I$(GLIDEINC3) -I$(FOGDIR)/include
LDFLAGS := -shared -s -static-libgcc -Wl,--enable-stdcall-fixup -Wl,--kill-at
SRC     := ddg_main.c ddg_fwd.c ddg_trace.c ddg_glide.c ddg_dd.c ddg_surf.c ddg_dev.c $(FOGDIR)/common/vcr_fog.c

all: $(OUT)/ddraw.dll

$(OUT):
	mkdir -p $(OUT)

$(OUT)/ddraw.dll: $(SRC) ddg.h ddglide.def | $(OUT)
	$(CC) $(CFLAGS) $(SRC) ddglide.def -o $@ $(LDFLAGS) -luser32 -lgdi32 -ldxguid -luuid

check: all
	cd ../.. && python3 -m pytest -q tests/python/test_ddglide.py

clean:
	rm -rf $(OUT)

.PHONY: all check clean

# tools/winsnoop.exe: prints a window's children and their text (an error dialog
# behind a fullscreen Glide session) - see README "Diagnostics"
tools/winsnoop.exe: tools/winsnoop.c
	$(CC) -O2 -s -o $@ tools/winsnoop.c
