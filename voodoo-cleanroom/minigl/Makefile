# SPDX-License-Identifier: MIT
# mglx - an open MiniGL for the Voodoo 2 (plan section 5.2). MIT licence: see README.md.
#
#   make                 bump .buildnum, build out/mglx.dll (every module of plan 5.1 must exist)
#   make PARTIAL=1       the same; modules not written yet are loud stubs
#   make SKELETON=1      the same with dll.c, log.c and mem.c only: every GL/wgl export a stub
#   make dll             build without bumping (BUILDNUM= and OUT= may be given; the tests do)
#   make audit           audit.py on out/mglx.dll
#   make check           tests/python/test_minigl_build.py
#   make clean           remove what the build wrote into OUT
#
# The DLL is audited before it replaces out/mglx.dll: a build that fails audit.py leaves
# no DLL behind. out/ is gitignored (voodoo-cleanroom/.gitignore: out/).

CROSS   ?= i686-w64-mingw32-
CC      := $(CROSS)gcc
STRIP   := $(CROSS)strip
DLLTOOL := $(CROSS)dlltool
WINDRES := $(CROSS)windres
OBJDUMP := $(CROSS)objdump
PYTHON  ?= python3
OUT     ?= out
SKELETON ?=
PARTIAL  ?=

VERSION_STR := $(strip $(shell cat VERSION))
MAJOR := $(word 1,$(subst ., ,$(VERSION_STR)))
MINOR := $(word 2,$(subst ., ,$(VERSION_STR)))
BUILDNUM ?= $(strip $(shell cat .buildnum))
MGLX_VER := mglx $(MAJOR).$(MINOR).$(BUILDNUM)
# the source the DLL came from: HEAD's short hash, "+" when minigl/ has changes not in HEAD,
# and HEAD's commit date (so that two builds of one tree are byte-identical)
GIT_HASH := $(shell git rev-parse --short=8 HEAD 2>/dev/null || echo nogit)
GIT_DIRTY := $(shell test -n "$$(git status --porcelain -- . 2>/dev/null)" && echo +)
BUILD_DATE ?= $(shell git log -1 --format=%cs 2>/dev/null || echo nodate)

CFLAGS := -std=gnu11 -O2 -march=pentium -mtune=pentium -mfpmath=387 -mno-mmx -mno-sse \
          -mno-sse2 -mno-3dnow -ffreestanding -fno-builtin -fno-stack-protector \
          -fno-asynchronous-unwind-tables -fno-ident -Wall -Wextra \
          -Werror=frame-larger-than=2048 -ffile-prefix-map=$(CURDIR)/= \
          -ffile-prefix-map=$(abspath $(OUT))/=out/
DEFS := -DMGLX_VERSION='"$(MGLX_VER)"' -DMGLX_GIT='"$(GIT_HASH)$(GIT_DIRTY)"' \
        -DMGLX_DATE='"$(BUILD_DATE)"'
LDFLAGS := -shared -nostdlib -e _DllMain@12 -Wl,--no-insert-timestamp \
           -Wl,--image-base,0x6C800000

WP0_SRC := src/dll.c src/log.c src/mem.c
ifeq ($(SKELETON),1)
  MODE := skeleton
  SRC  := $(WP0_SRC)
else ifeq ($(PARTIAL),1)
  MODE := partial
  SRC  := $(sort $(wildcard src/*.c) $(wildcard src/*.S))
else
  MODE := normal
  SRC  := $(sort $(wildcard src/*.c) $(wildcard src/*.S))
endif

OBJDIR := $(OUT)/obj
OBJ := $(patsubst src/%,$(OBJDIR)/%.o,$(SRC)) $(OBJDIR)/stubs.c.o $(OBJDIR)/mglx.rc.o

.PHONY: all dll audit check clean FORCE
.DELETE_ON_ERROR:

all:
	@n=$$(( $$(cat .buildnum) + 1 )) && echo $$n > .buildnum && \
	  $(MAKE) --no-print-directory dll BUILDNUM=$$n

dll: $(OUT)/mglx.dll

$(OBJDIR):
	mkdir -p $@

# regenerated on every build (the set of built modules decides its content); the file is
# rewritten only when that content changes
$(OUT)/stubs.c $(OUT)/mglx.def &: FORCE | $(OBJDIR)
	@$(PYTHON) gen_exports.py --mode $(MODE) --out $(OUT) --built $(notdir $(SRC))

$(OUT)/libglide2x.a: glide2x.def | $(OBJDIR)
	cd $(OUT) && $(DLLTOOL) -m i386 -d $(CURDIR)/glide2x.def -l libglide2x.a

$(OBJDIR)/%.c.o: src/%.c | $(OBJDIR)
	$(CC) $(CFLAGS) $(DEFS) -Isrc -MMD -MP -c $< -o $@

$(OBJDIR)/%.S.o: src/%.S | $(OBJDIR)
	$(CC) $(CFLAGS) -x assembler-with-cpp -Isrc -MMD -MP -c $< -o $@

$(OBJDIR)/stubs.c.o: $(OUT)/stubs.c
	$(CC) $(CFLAGS) -Wno-unused-parameter -Isrc -MMD -MP -c $< -o $@

$(OBJDIR)/mglx.rc.o: mglx.rc VERSION FORCE | $(OBJDIR)
	$(WINDRES) -DMGLX_MAJOR=$(MAJOR) -DMGLX_MINOR=$(MINOR) -DMGLX_BUILDNUM=$(BUILDNUM) \
	  -O coff -i mglx.rc -o $@

# step C's asm bodies (WP8, src/mgl_pkt.h): emit_pkt.c calls mgl_pkt_x87_7/_9 only when it is
# compiled with MGL_EMIT_X87=1, which it is when src/emit_x87.S is built; the stamp rebuilds
# emit_pkt.c when that changes (without it a new emit_x87.S would link and never be called)
EMIT_X87 := $(if $(filter src/emit_x87.S,$(SRC)),1,0)
$(OBJDIR)/emit_pkt.c.o: DEFS += -DMGL_EMIT_X87=$(EMIT_X87)
$(OBJDIR)/emit_pkt.c.o: $(OUT)/emitx87.stamp
$(OUT)/emitx87.stamp: FORCE | $(OBJDIR)
	@echo '$(EMIT_X87)' > $@.tmp; \
	  if cmp -s $@.tmp $@; then rm -f $@.tmp; else mv -f $@.tmp $@; fi
# plan F7: emit_x87u.S's opt-in bodies for the unpacked colour layouts (MGLX_EMIT=asmu), the
# same way - MGL_EMIT_X87U=1 when src/emit_x87u.S is built, its own stamp
EMIT_X87U := $(if $(filter src/emit_x87u.S,$(SRC)),1,0)
$(OBJDIR)/emit_pkt.c.o: DEFS += -DMGL_EMIT_X87U=$(EMIT_X87U)
$(OBJDIR)/emit_pkt.c.o: $(OUT)/emitx87u.stamp
$(OUT)/emitx87u.stamp: FORCE | $(OBJDIR)
	@echo '$(EMIT_X87U)' > $@.tmp; \
	  if cmp -s $@.tmp $@; then rm -f $@.tmp; else mv -f $@.tmp $@; fi

# the C files take the version from the command line: rebuild log.c when it changes
$(OBJDIR)/log.c.o: $(OUT)/version.stamp
$(OUT)/version.stamp: FORCE | $(OBJDIR)
	@echo '$(MGLX_VER) $(GIT_HASH)$(GIT_DIRTY) $(BUILD_DATE)' > $@.tmp; \
	  if cmp -s $@.tmp $@; then rm -f $@.tmp; else mv -f $@.tmp $@; fi

# linked from inside OUT, with the glide2x import library named relatively: ld orders the
# import directory by the import libraries' PATHS (SORT on .idata$*), so a library under
# /tmp sorted before mingw's /usr/.../libkernel32.a and one under out/ after it - the same
# tree gave two md5s, depending on OUT alone
$(OUT)/mglx.dll: $(OBJ) $(OUT)/mglx.def $(OUT)/libglide2x.a audit.py exports.txt
	cd $(OUT) && $(CC) $(LDFLAGS) -o mglx.dll.full $(abspath $(OBJ)) mglx.def -lgcc \
	  -lkernel32 -luser32 libglide2x.a
	SOURCE_DATE_EPOCH=0 $(STRIP) -s -o $(OUT)/mglx.dll.new $(OUT)/mglx.dll.full
	$(PYTHON) audit.py --dll $(OUT)/mglx.dll.new --full $(OUT)/mglx.dll.full \
	  --version '$(MGLX_VER)' --objdump $(OBJDUMP) || { rm -f $(OUT)/mglx.dll.new; exit 1; }
	mv -f $(OUT)/mglx.dll.new $@
	@echo "built $@ ($(MGLX_VER), $(MODE))"

audit:
	$(PYTHON) audit.py --dll $(OUT)/mglx.dll --full $(OUT)/mglx.dll.full --objdump $(OBJDUMP)

check:
	cd ../.. && $(PYTHON) -m pytest -q -p no:cacheprovider tests/python/test_minigl_build.py

clean:
	rm -rf $(OBJDIR)
	rm -f $(OUT)/mglx.dll $(OUT)/mglx.dll.full $(OUT)/mglx.dll.new $(OUT)/mglx.def \
	  $(OUT)/stubs.c $(OUT)/libglide2x.a $(OUT)/version.stamp $(OUT)/emitx87.stamp \
	  $(OUT)/emitx87u.stamp

FORCE:

-include $(wildcard $(OBJDIR)/*.d)
