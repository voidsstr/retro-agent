# F7 evidence: manifest (after the review)

What every file in this folder is, the md5 of every source and binary behind it, and the command
that rebuilds each file. Clean-room lane, mglx (`voodoo-cleanroom/minigl`), 2026-12-23, after the
review's changes. The manifest as it stood before the review is `before_review/MANIFEST.md`.

**No fleet box was contacted.** Everything here ran on the dev host: in Wine (docker) or as x87
code on the host CPU. The `.243` run is only planned (`plan_243.md`).

**No DLL or EXE is in this folder or in git.** The binaries stay in `minigl/out/pkttime_f7r/`,
which `voodoo-cleanroom/.gitignore` (`out/`) ignores. Each has a hard link named with the first 8
hex digits of its md5.

Paths are relative to `voodoo-cleanroom/` unless they start with `/`, `~` or `tests/`. `F` is this
folder, `voodoo2/results/f7_1223`. `B` is the build, `minigl/out/pkttime_f7r`.

## 1. Sources

At HEAD `410d521d`, with the working-tree changes F7 made. The last commit to touch `minigl/` is
`6650009b`, an ancestor of HEAD. `git status` shows no other change under `minigl/`.

| file | md5 | git |
|---|---|---|
| `minigl/src/emit_x87u.S` | `e2775e96866aa4645853246af9968c4e` | new: the three bodies |
| `minigl/src/emit_pkt.c` | `3bcf8f9b8299321f92a32766d148e917` | changed: dispatch, layout id, prep, `pk_tris_uniform` |
| `minigl/src/mgl_pkt.h` | `cc7994ee4681aaa61a5485ed18fc9455` | changed |
| `minigl/Makefile` | `182b8c0dccb5c1231e63fa1e9e6d7324` | changed: `MGL_EMIT_X87U` and its stamp |
| `minigl/audit.py` | `12dbeadb5cf84c7c3686b19d1ded7ba9` | changed |
| `minigl/tools/pkttime/pkttime.c` | `9d983628ae59a2d4034c89c1071ae761` | changed: pass UX, `checku`/`timeu`/`traceu` |
| `minigl/tools/pkttime/build.sh` | `e8289be69bf5b9daf86cc6845e0a51a4` | changed: links `emit_x87u.S.o` when built |
| `minigl/tools/pkttime/run243.py` | `cea1da527246e4f587aff5b33a784a09` | changed: `--ux`; chat left running; the hold kept on give-up |
| `minigl/tools/pktcost.py` | `0c3ca27bc6f45501763324b99fc55d0f` | changed: pass UX; `FifoStores` |
| `minigl/tools/p5model.py` | `ba87dcfe4829324aca30ffb6c8a2c3d1` | changed: calls the FIFO-store test's `reset()` and `see()` when it has them, so the test can follow state across instructions |
| `minigl/README.md` | see section 7 | changed: `MGLX_EMIT=asmu`, the bodies, the dated paragraph |
| `minigl/tools/README.md` | see section 7 | changed: the u modes, pass UX, `--ux`, the FIFO bus |
| `minigl/CHANGELOG.md` | see section 7 | changed: the F7 entry |
| `tests/python/test_mglx_f7_bodies.py` | `8a1bee739d6f8d66cf7f1d4b65b0133d` | new (the repo root's `tests/`) |
| `minigl/src/emit_x87.S` | `5eb502b85216916b884d375b05827bcf` | unchanged |
| `minigl/src/xform.c` | `ff60c1c193b442b75175098484c2c801` | unchanged |
| `minigl/src/mem.c` | `31d778bb7f5a0c2e8147786a9b324899` | unchanged |

`git diff --stat` over `minigl/`: `12 files changed, 519 insertions(+), 86 deletions(-)`.
`--ignore-cr-at-eol` gives the same, so there is no line-ending churn. The scratch rebuild in
section 2 came after the last edit to any of these files, the three Markdown files included, and
gave the same binaries.

## 2. Binaries (not in git)

Built by `sh tools/pkttime/build.sh out/pkttime_f7r` from `minigl/`, at 13:01 on 2026-12-23, after
`emit_x87u.S`'s last change. Every Wine run and every trace here used this build.

| file in `B` | hard link | bytes | md5 |
|---|---|---|---|
| `pkttime.exe` | `pkttime_f7r_ec926a6d.exe` | 53,248 | `ec926a6d80131d92818138f2199e274f` |
| `pkttime.full.exe` (symbols) | `pkttime_f7r_full_e6e7b7c4.exe` | 66,504 | `e6e7b7c4250b0512fbe1a8459002ae12` |
| `mglx/mglx.dll` (git `410d521d+`) | `mglx_f7r_d564843a.dll` | 145,408 | `d564843ab283cfe558da6f434961c45a` |
| `mglx/mglx.dll.full` | `mglx_f7r_full_b4f53c02.dll` | 193,593 | `b4f53c02169815f539b55ce4917d05ea` |
| `mglx_rec.dll` (recorder, Wine only) | `mglx_rec_f7r_194aa7d4.dll` | 148,992 | `194aa7d41fa41902b52b300e9fb34bf1` |
| `mglx_rec.dll.full` | `mglx_rec_f7r_full_c92b60ce.dll` | 197,944 | `c92b60ce77b8558b7e8e9fd190f10c2c` |
| `demo1.pktrec` (input, plan c's recording) | - | 8,134,648 | `e18f7e4a2d8376f62b61bed1e8691bc7` |
| `demo1u.trace` (`traceu`, every 50th call) | - | 20,433,272 | `851feb58d91578f7d28e9228a8190983` |
| `demo1u.trace.idx` | - | 61,440 | `d3254e95308e7ba04d75fa7422809c8f` |

Objects in `B/mglx/obj/`:

| object | md5 |
|---|---|
| `emit_x87u.S.o` | `4274bef0f49e6e16d6a3e1cfbe95524c` |
| `emit_pkt.c.o` | `ad340f2ef2b4e0417b57cffc0202cb19` (the same as before the review: only a comment changed) |
| `emit_x87.S.o` | `76baed79c65e1e7e7d04152436f79ce2` |
| `xform.c.o` | `430b541a93e2cce46c0a85741ee36797` |
| `mem.c.o` | `21450f2b7068b415859199c1055b9379` |

The build line is the Makefile's: `i686-w64-mingw32-gcc` with `-std=gnu11 -O2 -march=pentium
-mtune=pentium -mfpmath=387 -mno-mmx -mno-sse -mno-sse2 -mno-3dnow -ffreestanding -fno-builtin
-fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident -Wall -Wextra
-Werror=frame-larger-than=2048` plus the two `-ffile-prefix-map`s (`wine/build.txt` records them
with the three md5s). `tools/pkttime/build.sh` links pkttime.exe `-nostdlib -mconsole -e
_pkt_start@0 -Wl,--no-insert-timestamp` with subsystem and OS version 4.0, and strips it;
`objdump -p` reads 4.0 for both. `wine/make.txt` carries `audit.py`'s verdict: `ok - 368 exports,
imports KERNEL32.DLL 15, USER32.DLL 5, GLIDE2X.DLL 39, 27991 instructions checked`.

**Reproducible [M].** For this manifest, `build.sh` was run again into a scratch folder at the same
HEAD, after the last edit to any file in `minigl/`. All eleven files above that it builds (the six
binaries and the five objects) came out with the same md5s. Only `log.c` uses the git hash and the
commit date. mglx.dll and the recorder link it, so a build at another commit gives other md5s for
those two. pkttime.exe does not link it.

**Other builds still on the host, not used here:**
- `minigl/out/pkttime_f7`: the build as reviewed (pkttime.exe `fbfd85b2`). Its evidence is in
  `before_review/`. Do not time it.
- `minigl/out/pkttime3`: plan c's build, the one `.243` timed (pkttime.exe `08d9bc25`, trace
  `98a52116`, index `e7ef8dc7`). Only `model/icache_planc.txt` reads it.

## 3. Evidence files and how each was made

For this manifest the commands below were run again, all but the docker runs. The 23 files they
make in `model/`, `plan/` and `wine/` (the four pktcost files) matched the files here **byte for
byte**. In `host/`, the lines each entry names matched. The Wine reports were not run again: each
copy here was compared with its source in `B` and matched.

Inputs the model tools share. They are not kept:

    i686-w64-mingw32-objdump -d -M intel --insn-width=16 $PWD/$B/pkttime.full.exe > DIS
    i686-w64-mingw32-nm -n $B/pkttime.full.exe > NM_EXE
    i686-w64-mingw32-nm -n $B/mglx/mglx.dll.full > NM_DLL
    T=$B/demo1u.trace                                   # with its .idx beside it

Make `DIS` with the absolute path, as shown: the files here were made that way. All the tools
here but `frame.py` and `mutlines.py` take `minigl/tools` first and load the P5 model from it.

### model/

| file | command (from `voodoo-cleanroom/`) |
|---|---|
| `p5u.txt`, `p5u.json` | `python3 -B minigl/tools/pktcost.py p5 DIS $T --json $F/model/p5u.json > $F/model/p5u.txt` |
| `cost_p5u.txt`, `cost_p5u.json` | `python3 -B minigl/tools/pktcost.py cost voodoo2/results/pkttime1223/mix.json $F/model/p5u.json --twins $F/model/p5u.json --json $F/model/cost_p5u.json > $F/model/cost_p5u.txt` |
| `counts.json` | `python3 -B $F/tools/p5count.py minigl/tools DIS $T > $F/model/counts.json` (drain at its default, 7.56) |
| `fastpath.txt` | `python3 -B $F/tools/fastpath.py minigl/tools DIS $F/tools --list _mgl_pkt_x87_10` |
| `backtoback.txt` | `python3 -B $F/tools/backtoback.py minigl/tools DIS $F/tools` |
| `split.txt` | `python3 -B $F/tools/split.py minigl/tools DIS $T $B/demo1.pktrec $F/tools` |
| `reweight.txt` | `python3 -B $F/tools/reweight.py minigl/tools DIS $T $B/demo1.pktrec $F/tools voodoo2/results/mglx1223/pkttime/243_time.txt` |
| `icache.txt` | `python3 -B $F/tools/icache.py minigl/tools DIS $T NM_EXE NM_DLL` |
| `fillsearch.txt` | `python3 -B $F/tools/fillsearch.py minigl/tools DIS $T NM_EXE NM_DLL -3 4 -3 4` |
| `flush.txt` | `python3 -B $F/tools/flush.py minigl/tools DIS $T` |
| `prefix.txt` | `python3 -B $F/tools/prefix.py minigl/tools DIS $T` |
| `offpath.txt` | `python3 -B $F/tools/offpath.py minigl/tools DIS $T` |
| `branches.txt` | the loop below |
| `frame.txt` | `python3 -B $F/tools/frame.py voodoo2/results/mglx1223/pkttime/cost243.json $F/model/reweight.txt $F/model/p5u.txt` |
| `icache_planc.txt` | its first line (a comment naming plan c's build), then `icache.py` on `minigl/out/pkttime3`: its `DIS`, `NM_EXE` and `NM_DLL` made as above, and its trace `demo1.trace` |

`branches.txt`:

    BR="python3 -B $F/tools/branches.py minigl/tools DIS $T"
    { $BR UA 0x0000bc00 _pk_vok _pk_put _mgl_xform; echo
      for a in "UC 0x0002b800 _pk_put" "UA 0x0002b800 _mgl_pkt_x87_9" \
               "UX 0x0000bc00 _mgl_pkt_x87_10" "UX 0x0002b800 _mgl_pkt_x87_a9"; do
          $BR $a | grep -v '^  *[0-9a-f]\{6\} '
      done; } > $F/model/branches.txt

The last four sections keep only their totals and their distinct-branch counts.

`--twins voodoo2/results/pkttime1223/p5.json` in place of `--twins $F/model/p5u.json` gives the
same `cost_p5u` bytes.

### wine/

All runs used docker image `retro-wine-gl:bookworm`
(`sha256:d1b913d86a3cfaaa4f88aa1c3472453c417d750d352e40a2bae8a139bdfec8a1`), started from `B`
in this form:

    docker run --rm --name mglxf7-<n> --network none --user $(id -u):$(id -g) [--cpuset-cpus 6] \
        -v $PWD:/w retro-wine-gl:bookworm sh /w/<script>

Each script's own exit-code lines, and docker's, went to an `rc` file, copied here. The report
copies here are pkttime's files with their CRs removed (`tr -d '\r'`). For this manifest all 16
copies in `wine/` that have a source in `B` (the reports, the `rc` files, the three scripts,
`build.txt` and `make.txt`) were compared with it again: all the same.

| container | script (copy here) | pinned | evidence |
|---|---|---|---|
| `mglxf7-8` | `container.sh` | no | `check.txt`, `checku.txt`, `traceu.txt` (the `traceu` run's stdout), `unpinned/timeu.txt`, `rc.txt`; the trace `demo1u.trace` and its index |
| `mglxf7-9` | `container_time.sh` | `--cpuset-cpus 6` | `timeu_p6_0..2.txt`, `rc_time_p6.txt` |
| `mglxf7-10` | `container_time_plain.sh` | `--cpuset-cpus 6` | `time_p6.txt` (the plain `time` mode, for `test_minigl_pkttime.py`'s opt-in check), `rc_time_plain_p6.txt` |

Every exit code was 0. Later the same day, `checku` was run once more in a scratch folder (the
name `mglxf7-10` used again, after the first had exited): exit 0. Its report was not kept.
`mglxf7-1` to `-6` ran the build as reviewed (`before_review/`), and `mglxf7-7` an intermediate
scratch build that was not kept. No `mglxf7-*` container remains (`docker ps -a`).

| file | command (from `voodoo-cleanroom/`) |
|---|---|
| `tsc_wineu.txt`, `tsc_wineu.json` | `python3 -B minigl/tools/pktcost.py pkttime $F/wine/timeu_p6_1.txt --json $F/wine/tsc_wineu.json > $F/wine/tsc_wineu.txt` |
| `cost_wineu.txt`, `cost_wineu.json` | `python3 -B minigl/tools/pktcost.py cost voodoo2/results/pkttime1223/mix.json $F/wine/tsc_wineu.json --json $F/wine/cost_wineu.json > $F/wine/cost_wineu.txt` |
| `build.txt`, `make.txt` | `build.sh`'s own output. A rebuild prints its own paths. |

`cost_wineu` has no twins, so its "x87 bodies everywhere" line means nothing. These are host
clocks, not a P54C's (`WHY.md` section 6).

### host/

- **`harness.txt`.** Run the test with a known temporary folder, then run the harness it built:

      python3 -m pytest -p no:cacheprovider tests/python/test_mglx_f7_bodies.py --basetemp=BT
      cd BT/f70 && ./f7_real | grep -E '^(PASS|EDGE|ECOUNT|EBODY|ECOLOUR) '

  Below the comment line, that is the file. The 60 DISPATCH lines, the 48 PROBE lines and END are
  left out.
- **`mutants.txt`.** Its six `MUT` lines are `python3 -B $F/tools/mutlines.py BT/f70`, which runs
  `./f7_mut_<name>`. The `EDGE cases=3325` line is the EDGE line of
  `cd BT/f70/h1_before && ../f7_mut_h1_lim0` with a label in front: the edge cases without the 120
  TMU 1 cases. The last line is pytest's own summary of
  `-k 'a_body_that_writes_one_word_wrong or tmu1_against_tmu0s_limit'`.
- **`x87u0_vs_head.txt`.** `emit_pkt.c` is compiled with the Makefile's CFLAGS less the prefix maps
  and `-DMGLX_VERSION='"x"' -DMGLX_GIT='"x"' -DMGLX_DATE='"x"'`, from inside its own `src/`, in
  three ways:
  - this tree with `-DMGL_EMIT_X87=1 -DMGL_EMIT_X87U=0`;
  - this tree with `-DMGL_EMIT_X87=1` alone;
  - `git archive 410d521d voodoo-cleanroom/minigl/src` with `-DMGL_EMIT_X87=1`.

  All three objects have md5 `0ee5a8ffc99cbe746b5436da61be973b`, rerun for this manifest.

### plan/

- **`dryrun.txt`:** `python3 tools/pkttime/run243.py out/pkttime_f7r --ux --host 192.168.1.243
  --reps 5 --wait 150`, run from `minigl/`, exit 0. It contacts nothing.
- **`RUN_BAT.txt`:** `run243.run_bat(5, 8, ux=True)`, the batch it would upload: 187 bytes, CRLF
  line ends.

### The text files

- `README.md`: the overview and the review record.
- `WHY.md`: the analysis. Its figures come from the files above.
- `plan_243.md`: the `.243` run. Its C.3 commands were checked against plan c: with today's
  `pktcost.py`, they rebuild plan c's `tsc243.json`, `cost243.json` and `cost243.txt` byte for
  byte from plan c's `243_time.txt` (`tsc243.txt` differs only in the input path on line 1, as
  plan c's own README says).

### before_review/

The evidence as it was reviewed: 42 files, unchanged, and its `MANIFEST.md`, which is the old
manifest with a header in front saying what has changed since. Its model files cannot all be
rebuilt byte for byte with today's tools (the header says which tools changed).

## 4. Tools here (`tools/`, MIT, each with a usage line)

| tool | md5 | makes |
|---|---|---|
| `p5count.py` | `d745874ecc9e737a8f0ec0a2c6ba8fa6` | `model/counts.json`; `fastpath.py`, `backtoback.py`, `branches.py`, `split.py` and `reweight.py` load it |
| `fastpath.py` | `526f63cebd9d66f5b51cab305ce07955` | `model/fastpath.txt` |
| `backtoback.py` | `0b8856246f32985fa82deaae5686a77f` | `model/backtoback.txt` |
| `split.py` | `cf2529efc6f62d832e71f661dbc64c38` | `model/split.txt` |
| `reweight.py` | `e8fa1fd1662e4db12372fac6c211208c` | `model/reweight.txt` |
| `icache.py` | `87e91d11de612f6cd115d080a7df3b74` | `model/icache.txt`, `model/icache_planc.txt` |
| `fillsearch.py` | `bfca8bf144d9f8a8637e643c7ce25686` | `model/fillsearch.txt` |
| `flush.py` | `1cf0065d5472210a14705e7719bb8099` | `model/flush.txt` |
| `frame.py` | `cace05827ff4aae103719120de54fef4` | `model/frame.txt` |
| `prefix.py` | `fbb2b381eaed0768cdd411cb2ba92802` | `model/prefix.txt` |
| `offpath.py` | `22de9a9f367def4f3639f208c0276012` | `model/offpath.txt` |
| `branches.py` | `071ca24bee338bbf42de629906ba8619` | `model/branches.txt` |
| `mutlines.py` | `b5ad1ad8656c39a7bd34ff07aaa18a4e` | `host/mutants.txt`'s MUT lines |

## 5. Versions

- i686-w64-mingw32-gcc 13-win32
- GNU objdump 2.45.90.20260125 (mingw)
- host gcc 15.2.0, and GNU objcopy and ld 2.46, for the harness: its mingw objects turned into ELF
  (`objcopy -I pe-i386 -O elf32-i386`) and linked `ld -m elf_i386`
- Python 3.14.4
- Wine 8 in the docker image above
- The host CPU: Intel Core Ultra 9 285K, family 6 model 198. It is not a P5.

## 6. Tests

Run after the last change to any source; every one exited 0. The last lines:

| what | last line |
|---|---|
| `tests/python/test_mglx_f7_bodies.py` (15 tests, 19 items) | `19 passed in 4.20s` |
| every mglx Python test file (`test_minigl_build`, `_x87_emit`, `_x87_xform`, `_probe`, `_wine`, `_pkttime`, `test_mglx_f7_bodies`) | `177 passed, 6 skipped in 38.52s` (the six skips: the opt-in Wine and docker runs, each named) |
| `test_minigl_build.py` again, after the last edit to mglx's `README.md` and `CHANGELOG.md` (it reads both) | `52 passed in 7.49s` |
| `test_minigl_pkttime.py` and `test_mglx_f7_bodies.py` with `MGLX_PKTTIME_OUT=minigl/out/pkttime_f7r` | `40 passed in 6.86s` |
| 16 other Python test files that read mglx's files (listed in `README.md` section 8) | `943 passed, 2 skipped in 42.08s` (both skips: `test_voodoo2_fiforate.py`'s check of a `voodoo2/out` from another fork tree) |
| the 17 native tests `tests/native/test_minigl_*.c` and `test_g2rec_xport.c`, built as `tests/run_all.sh` builds them | all exit 0; e.g. `-- test_minigl_packet: 23/23 tests passed --`, `test_g2rec_xport: 79 passed, 0 failed` |

The whole `tests/run_all.sh` was not run here: other jobs have work in progress in this worktree.

## 7. md5 of every file here

Every file in this folder except this one, and the three Markdown sources in `minigl/` (relative to
`voodoo-cleanroom/`). Made last, with `md5sum`.


```
6a819404b40d9a607fea72318a2120e1  voodoo2/results/f7_1223/README.md
88563f2b3822f2490a19a58d26483c1a  voodoo2/results/f7_1223/WHY.md
7617b9ed9230496523a7e69fd309d71b  voodoo2/results/f7_1223/before_review/MANIFEST.md
64028a0dea509792f10b179356e0fc01  voodoo2/results/f7_1223/before_review/host/harness.txt
a0876192ff90eadec3bb199fa5554147  voodoo2/results/f7_1223/before_review/host/mutants.txt
8918e3b3abaf44c1c83d36c82fb59af6  voodoo2/results/f7_1223/before_review/host/x87u0_vs_head.txt
ae83e04fdd4e41186516352a1ee70bff  voodoo2/results/f7_1223/before_review/model/branches.txt
3995f1c34c720b0b54b1e076436fc3d6  voodoo2/results/f7_1223/before_review/model/cost_p5u.json
317e5c383508342af54bf7b888c4d77f  voodoo2/results/f7_1223/before_review/model/cost_p5u.txt
4368cd7205319fd0a70f6500228aca0e  voodoo2/results/f7_1223/before_review/model/counts.json
85d8a2ef29604ff51471526ab1d5478b  voodoo2/results/f7_1223/before_review/model/fastpath.txt
f1d06a705187f9313a97a05d89a8dfcd  voodoo2/results/f7_1223/before_review/model/icache.txt
aad5c8c62b6b717ce16e003f7755f2ff  voodoo2/results/f7_1223/before_review/model/icache_before_reorder.txt
eee686166524a3635c9d30c6fb25d094  voodoo2/results/f7_1223/before_review/model/offpath.txt
2a24c5aad55227022ecb27ff8c628fde  voodoo2/results/f7_1223/before_review/model/p5u.json
f79294f8c717b3514bd9b7dcfd82e94a  voodoo2/results/f7_1223/before_review/model/p5u.txt
4cd37d7de326923219e9dbe460a5aad9  voodoo2/results/f7_1223/before_review/model/prefix.txt
d908cda747241753828927493269aedf  voodoo2/results/f7_1223/before_review/model/reweight.txt
497695eab0fa3dd67f1887de4586edf6  voodoo2/results/f7_1223/before_review/model/split.txt
cce430c2a25cd917d6280ac56f4fe9f9  voodoo2/results/f7_1223/before_review/plan/RUN_BAT.txt
17f444506e220eb8b0a6c058c9070405  voodoo2/results/f7_1223/before_review/plan/dryrun.txt
70b321b85c1834e178ae0aceec5d132c  voodoo2/results/f7_1223/before_review/wine/build.txt
3bf687a7bca21519d0345e5f88a3dbd4  voodoo2/results/f7_1223/before_review/wine/check.txt
9db2fd3b4e8ea7b35d931a060d27cf16  voodoo2/results/f7_1223/before_review/wine/checku.txt
f5d4cc0f0a44fb7072cebf69458ad6a7  voodoo2/results/f7_1223/before_review/wine/container.sh
a5d507e261d829c38f5e8bf073a69d7f  voodoo2/results/f7_1223/before_review/wine/container_time.sh
84635a00a7e521801d95d9b7e31beb8e  voodoo2/results/f7_1223/before_review/wine/container_time_plain.sh
4a9951b891e2b82141461f09e5329b36  voodoo2/results/f7_1223/before_review/wine/cost_wineu.json
92ddaec3b48460e32ae924f96d923e4d  voodoo2/results/f7_1223/before_review/wine/cost_wineu.txt
73fdb665caa1383b9465b88ddf0fe4c4  voodoo2/results/f7_1223/before_review/wine/make.txt
a0485e2b2e2ecc70139c1085aa6ffbc1  voodoo2/results/f7_1223/before_review/wine/rc.txt
36066fad7e512f119e41840a1b3f30ac  voodoo2/results/f7_1223/before_review/wine/rc_time_p6.txt
be9ee810f7789d91f7022ec53b8619c1  voodoo2/results/f7_1223/before_review/wine/rc_time_plain_p6.txt
9187ebda258a10bb6b5402de89eff57e  voodoo2/results/f7_1223/before_review/wine/time_p6.txt
3040cb83276a082522b6e07d6381bd65  voodoo2/results/f7_1223/before_review/wine/timeu_p6_0.txt
e5a542680d8ee1936bf12c47f60b9cf0  voodoo2/results/f7_1223/before_review/wine/timeu_p6_1.txt
c5c38398a375c7aae6bf5962ed588f1b  voodoo2/results/f7_1223/before_review/wine/timeu_p6_2.txt
11f7e3715e6e855dc0c8f2c9a47d89a1  voodoo2/results/f7_1223/before_review/wine/traceu.txt
a8e7c1ca3eff76dc45ece7d64fe1f9d7  voodoo2/results/f7_1223/before_review/wine/tsc_wineu.json
d9a5c3c44b36983edd752deb3bc7f8cc  voodoo2/results/f7_1223/before_review/wine/tsc_wineu.txt
36066fad7e512f119e41840a1b3f30ac  voodoo2/results/f7_1223/before_review/wine/unpinned/rc.txt
c4576ba9541b07ae61b0235c67c8ed15  voodoo2/results/f7_1223/before_review/wine/unpinned/timeu_0.txt
444b53c88b887514753a0612e4f46524  voodoo2/results/f7_1223/before_review/wine/unpinned/timeu_1.txt
40579ae230253d63507ab5ca09943ec7  voodoo2/results/f7_1223/before_review/wine/unpinned/timeu_2.txt
a02f5116492f30baf037064baa25cfcf  voodoo2/results/f7_1223/before_review/wine/unpinned/timeu_with_load.txt
a40ff7deec60e9f9226a6744bb488e9c  voodoo2/results/f7_1223/host/harness.txt
85f65dd137c714750118a4ab0c38dff9  voodoo2/results/f7_1223/host/mutants.txt
48909c4552d070c8c92e152384ee66d5  voodoo2/results/f7_1223/host/x87u0_vs_head.txt
882acc33fed71cb0dc3ccffeb3a9a14f  voodoo2/results/f7_1223/model/backtoback.txt
8836d6ac6785f08de23f4eb1104e9697  voodoo2/results/f7_1223/model/branches.txt
9c47fc44e7527f124dd1027f80130ea5  voodoo2/results/f7_1223/model/cost_p5u.json
323944d0ef44cb24a93808d53928c103  voodoo2/results/f7_1223/model/cost_p5u.txt
4277d39697b68930ae2b4f43e190072c  voodoo2/results/f7_1223/model/counts.json
6ba94a72aa3db81e46d800c93e674f2c  voodoo2/results/f7_1223/model/fastpath.txt
fdcf7bc9f2c4319231fa6a5ce537e3cf  voodoo2/results/f7_1223/model/fillsearch.txt
5d1a147c99ded1c262993ea368ed7564  voodoo2/results/f7_1223/model/flush.txt
1731b4b36c7f059b8a9f2093990a2bb1  voodoo2/results/f7_1223/model/frame.txt
e6c0f1c7b6d614ccf9016ab2eba21bb2  voodoo2/results/f7_1223/model/icache.txt
0bd9d67f86c2f367e0f8c6fe0d630052  voodoo2/results/f7_1223/model/icache_planc.txt
ddd86cf5db617de4a77742a9103709a3  voodoo2/results/f7_1223/model/offpath.txt
b4baf7870e56a9212e88d85cc0f536f4  voodoo2/results/f7_1223/model/p5u.json
495cbcbd47d6704afa9050ef0328cb7f  voodoo2/results/f7_1223/model/p5u.txt
d8376cff218cfd955cc8d116589fb7f5  voodoo2/results/f7_1223/model/prefix.txt
e827d83777d55234739df62c4700c7ca  voodoo2/results/f7_1223/model/reweight.txt
4c7a8672a6775d4ab8d8217759f9b233  voodoo2/results/f7_1223/model/split.txt
cce430c2a25cd917d6280ac56f4fe9f9  voodoo2/results/f7_1223/plan/RUN_BAT.txt
150452cd5162c9fcf8fbe033a689e325  voodoo2/results/f7_1223/plan/dryrun.txt
0b4ccfe392e2f78bb960ceb97bcfc9f0  voodoo2/results/f7_1223/plan_243.md
0b8856246f32985fa82deaae5686a77f  voodoo2/results/f7_1223/tools/backtoback.py
071ca24bee338bbf42de629906ba8619  voodoo2/results/f7_1223/tools/branches.py
526f63cebd9d66f5b51cab305ce07955  voodoo2/results/f7_1223/tools/fastpath.py
bfca8bf144d9f8a8637e643c7ce25686  voodoo2/results/f7_1223/tools/fillsearch.py
1cf0065d5472210a14705e7719bb8099  voodoo2/results/f7_1223/tools/flush.py
cace05827ff4aae103719120de54fef4  voodoo2/results/f7_1223/tools/frame.py
87e91d11de612f6cd115d080a7df3b74  voodoo2/results/f7_1223/tools/icache.py
b5ad1ad8656c39a7bd34ff07aaa18a4e  voodoo2/results/f7_1223/tools/mutlines.py
22de9a9f367def4f3639f208c0276012  voodoo2/results/f7_1223/tools/offpath.py
d745874ecc9e737a8f0ec0a2c6ba8fa6  voodoo2/results/f7_1223/tools/p5count.py
fbb2b381eaed0768cdd411cb2ba92802  voodoo2/results/f7_1223/tools/prefix.py
e8fa1fd1662e4db12372fac6c211208c  voodoo2/results/f7_1223/tools/reweight.py
cf2529efc6f62d832e71f661dbc64c38  voodoo2/results/f7_1223/tools/split.py
63f46fa252f4e4b3120bdcf1cfc37b4e  voodoo2/results/f7_1223/wine/build.txt
d80cf7cec400481bfd9b6981c3a881d1  voodoo2/results/f7_1223/wine/check.txt
357dacf707e84e0aedd3f5542b578351  voodoo2/results/f7_1223/wine/checku.txt
f5d4cc0f0a44fb7072cebf69458ad6a7  voodoo2/results/f7_1223/wine/container.sh
a5d507e261d829c38f5e8bf073a69d7f  voodoo2/results/f7_1223/wine/container_time.sh
84635a00a7e521801d95d9b7e31beb8e  voodoo2/results/f7_1223/wine/container_time_plain.sh
e9e74aef05f9b54382bd6c88b13183d3  voodoo2/results/f7_1223/wine/cost_wineu.json
6bda41fcf0f7f0b461166deb5410da59  voodoo2/results/f7_1223/wine/cost_wineu.txt
25fd632cba544118be7bea32f7342f21  voodoo2/results/f7_1223/wine/make.txt
cb2b6b808c8ddb6bb19b52c7243a78fe  voodoo2/results/f7_1223/wine/rc.txt
36066fad7e512f119e41840a1b3f30ac  voodoo2/results/f7_1223/wine/rc_time_p6.txt
be9ee810f7789d91f7022ec53b8619c1  voodoo2/results/f7_1223/wine/rc_time_plain_p6.txt
dffd5d22fec1383416614037681a57bf  voodoo2/results/f7_1223/wine/time_p6.txt
3211b5acaba94e1d2e28f48b24f99931  voodoo2/results/f7_1223/wine/timeu_p6_0.txt
47d5a7fbc9ea296e4ddaf30aefe16577  voodoo2/results/f7_1223/wine/timeu_p6_1.txt
423772017651c344cd11f2c4ad1ae40e  voodoo2/results/f7_1223/wine/timeu_p6_2.txt
4f75ac4fb197150a6611d0a684487e4c  voodoo2/results/f7_1223/wine/traceu.txt
112b169902469360b724591d5a19f351  voodoo2/results/f7_1223/wine/tsc_wineu.json
d9a5c3c44b36983edd752deb3bc7f8cc  voodoo2/results/f7_1223/wine/tsc_wineu.txt
37b7380fe87bd3be1ba69c35ff9de09a  voodoo2/results/f7_1223/wine/unpinned/timeu.txt
9cd32b1c503eb455146bc2ba1c5c81c0  minigl/README.md
f57ab9840586c1ca3917d60e3dbfa46e  minigl/tools/README.md
79d4b22666a9e76700f9dd44d4b17e49  minigl/CHANGELOG.md
```
