# vcrsamp.exe - a cross-process sampling profiler for Windows XP (README.md).
#
#   make            build vcrsamp.exe here and check it (check_exe.sh)
#   make target     build test/vstarget.exe, the known target the Wine and XP checks sample
#   make clean
#
# No C runtime (-nostdlib): the imports are KERNEL32, PSAPI and WINMM only, and
# ntdll / advapi32 are reached through GetProcAddress. -march=pentium3 with no
# SSE2: .124 is an Athlon XP. _WIN32_WINNT 0x0501 + PSAPI_VERSION 1 keep the
# module calls on psapi.dll (the K32* kernel32 forms do not exist on XP).
# --no-insert-timestamp makes the build reproducible, so README.md's md5 holds
# for a rebuild with the same toolchain.
CC       = i686-w64-mingw32-gcc
OUT      = vcrsamp.exe
CFLAGS   = -O2 -march=pentium3 -mtune=pentium3 -mno-sse2 -mfpmath=387 \
           -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns \
           -fno-stack-protector -fno-asynchronous-unwind-tables \
           -Wall -Wextra -Wno-unused-parameter -Wno-cast-function-type \
           -D_WIN32_WINNT=0x0501 -DPSAPI_VERSION=1
LDFLAGS  = -nostdlib -nostartfiles -Wl,-e,_vs_entry -Wl,--subsystem,console:5.01 \
           -Wl,--major-os-version,5 -Wl,--minor-os-version,1 -Wl,--no-insert-timestamp
LIBS     = -lpsapi -lwinmm -lkernel32 -lgcc

all: $(OUT)

$(OUT): vcrsamp.c vcrsamp.h check_exe.sh
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ vcrsamp.c $(LIBS)
	sh ./check_exe.sh $@

target: test/vstarget.exe

# the target keeps its symbols and frame pointers: icdprof names spin_leaf,
# level2, level1 and main, and the EBP chain climbs back to main
test/vstarget.exe: test/vstarget.c
	$(CC) -O2 -march=pentium3 -mtune=pentium3 -mno-sse2 -fno-omit-frame-pointer \
	      -fno-optimize-sibling-calls -fno-inline -Wall -static-libgcc -o $@ $<

clean:
	rm -f vcrsamp.exe test/vstarget.exe

.PHONY: all target clean
