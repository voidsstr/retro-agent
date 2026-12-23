# F7 evidence before the review: the manifest as it stood

This is `MANIFEST.md` as it was written before the review (2026-12-23), kept beside the files it
describes. Read it with four things in mind:

- **Paths.** Its `model/`, `wine/`, `host/` and `plan/` are this folder's (`before_review/`).
  Its `tools/` is the parent folder's `tools/`.
- **Tools.** Since then `tools/p5count.py` and `tools/mutlines.py` here, and
  `minigl/tools/p5model.py` and `minigl/tools/pktcost.py`, have changed (the review's FIFO count
  and its h1 mutant). The old copies were not kept, so a model file below cannot be rebuilt byte
  for byte with today's tools. Their md5s below are the old ones.
- **Binaries.** The build it names, `minigl/out/pkttime_f7` (pkttime.exe `fbfd85b2`), is still on
  the host, untracked. Do not time it on `.243`: the review found its drain, its FXCHs, its loop
  and its placement wanting. The current build is `minigl/out/pkttime_f7r` (`../MANIFEST.md`).
- **Report sources.** In `out/pkttime_f7`, `timeu_0..2.txt` now hold the pinned runs
  (`mglxf7-5`, copied here as `wine/timeu_p6_0..2.txt`), which wrote over the unpinned ones
  (`mglxf7-4`). The copies in `wine/unpinned/` are the only ones left of those. Every other report
  copy here still matches its source with the CRs removed, and so do the exit-code files
  (`run3.txt` to `run6.txt` there) and the scripts (`c2.sh`, `c4.sh`, `c6.sh` there), checked
  again after the review.

Below this line the text is unchanged.

---

# F7 evidence: manifest

What every file in this folder is, the md5 of every source and binary behind it, and the commands
that rebuild each one. Clean-room lane, mglx (`voodoo-cleanroom/minigl`), 2026-12-23.

**No fleet box was contacted.** Everything here ran on the dev host, in Wine (docker) or as x87
code on the host CPU. The `.243` run is only planned (`plan_243.md`).

**No DLL or EXE is in this folder or in git.** The binaries stay in `minigl/out/pkttime_f7/`,
which `voodoo-cleanroom/.gitignore` (`out/`) ignores. Each also has a hard link named with the
first 8 hex digits of its md5 (below).

Paths below are relative to `voodoo-cleanroom/` unless they start with `/`, `~` or `tests/`.

## 1. Sources

At HEAD `410d521d`, with the working-tree changes F7 made. No commit since `b3872a40` touches
`minigl/` (`git log b3872a40..HEAD -- minigl/` is empty).

| file | md5 | git |
|---|---|---|
| `minigl/src/emit_x87u.S` | `3e0cb4f84594450c1d7389482d637485` | new: the three bodies |
| `minigl/src/emit_pkt.c` | `ac2955e75c2a89ba8df27ba339321d15` | changed: dispatch, layout id, prep |
| `minigl/src/mgl_pkt.h` | `cc7994ee4681aaa61a5485ed18fc9455` | changed |
| `minigl/Makefile` | `182b8c0dccb5c1231e63fa1e9e6d7324` | changed: `MGL_EMIT_X87U` and its stamp |
| `minigl/audit.py` | `12dbeadb5cf84c7c3686b19d1ded7ba9` | changed |
| `minigl/tools/pkttime/pkttime.c` | `9d983628ae59a2d4034c89c1071ae761` | changed: pass UX, `checku`/`timeu`/`traceu` |
| `minigl/tools/pkttime/build.sh` | `e8289be69bf5b9daf86cc6845e0a51a4` | changed: links `emit_x87u.S.o` when built |
| `minigl/tools/pkttime/run243.py` | `d1b63c5037dc1ef529b1f2e04930b794` | changed: `--ux` |
| `minigl/tools/pktcost.py` | `c4deec4be4d94e5c4c942bd35f0c2cfa` | changed: reads pass UX |
| `minigl/README.md` | `9b8baed3c387935e1b09c6410f1db1d0` | changed: `MGLX_EMIT=asmu` and the bodies |
| `minigl/tools/README.md` | `a7f9529d4cf0532fae47d7dfa78ac64d` | changed: the u modes, pass UX, `--ux` |
| `tests/python/test_mglx_f7_bodies.py` | `e1d6e2bcd935b5aed8097b4723a6ab81` | new (repo root's `tests/`) |
| `minigl/src/emit_x87.S` | `5eb502b85216916b884d375b05827bcf` | unchanged |
| `minigl/src/xform.c` | `ff60c1c193b442b75175098484c2c801` | unchanged |
| `minigl/src/mem.c` | `31d778bb7f5a0c2e8147786a9b324899` | unchanged |
| `minigl/tools/p5model.py` | `c85ff4614664536f04182e59aa858e73` | unchanged |

`git diff --stat` over `minigl/` shows 10 files, +312 -58. `--ignore-cr-at-eol` gives the same: no
line-ending churn. The two READMEs were changed last, after every build and run here; no build
reads them.

## 2. Binaries (not in git)

Built by `sh tools/pkttime/build.sh out/pkttime_f7` from `minigl/`, at 10:56 on 2026-12-23, after
`emit_x87u.S`'s last change. Every Wine run and every trace here used this build.

| file in `minigl/out/pkttime_f7/` | hard link | bytes | md5 |
|---|---|---|---|
| `pkttime.exe` | `pkttime_f7_fbfd85b2.exe` | 52,224 | `fbfd85b2e3ce97627b995502b2925699` |
| `pkttime.full.exe` (symbols) | `pkttime_f7_full_96b82952.exe` | 65,480 | `96b829528ef00b3262e0677d9e8bae91` |
| `mglx/mglx.dll` (git `b3872a40+`) | `mglx_f7_39fb2e7a.dll` | 144,384 | `39fb2e7ab4e818d90f819b9c6e102470` |
| `mglx/mglx.dll.full` | `mglx_f7_full_db5dcdc4.dll` | - | `db5dcdc4dc801b715878f49b2e93c96d` |
| `mglx_rec.dll` (recorder, Wine only) | `mglx_rec_f7_b862d94f.dll` | 147,968 | `b862d94fc823781d6df3a2f0864a4fb9` |
| `mglx_rec.dll.full` | `mglx_rec_f7_full_ec3cea5d.dll` | - | `ec3cea5daca30a8421716615c9435d27` |
| `demo1.pktrec` (input, plan c's recording) | - | 8,134,648 | `e18f7e4a2d8376f62b61bed1e8691bc7` |
| `demo1u.trace` (`traceu`, every 50th call) | - | 20,452,244 | `c496662518e41acc2ab0e2b363d7570c` |
| `demo1u.trace.idx` | - | 61,440 | `d3254e95308e7ba04d75fa7422809c8f` |

Objects in `mglx/obj/`:

| object | md5 |
|---|---|
| `emit_x87u.S.o` | `9ba7b80969550007058208e63f331a22` |
| `emit_pkt.c.o` | `ad340f2ef2b4e0417b57cffc0202cb19` |
| `emit_x87.S.o` | `76baed79c65e1e7e7d04152436f79ce2` |
| `xform.c.o` | `430b541a93e2cce46c0a85741ee36797` |

The build line is the Makefile's: `i686-w64-mingw32-gcc` with `-std=gnu11 -O2 -march=pentium
-mtune=pentium -mfpmath=387 -mno-mmx -mno-sse -mno-sse2 -mno-3dnow -ffreestanding -fno-builtin
-fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident -Wall -Wextra
-Werror=frame-larger-than=2048` plus the two `-ffile-prefix-map`s. pkttime.exe is linked
`-nostdlib -mconsole -e _pkt_start@0 -Wl,--no-insert-timestamp`, subsystem and OS 4.0, and
stripped (`wine/build.txt`, `wine/make.txt`).

**Reproducible [M].** A rebuild into a scratch folder at HEAD `410d521d+` gave pkttime.exe
`fbfd85b2` again, and the same five objects. mglx.dll and the recorder differ there
(`4af40c68`, `de48f01a`), because `log.c` prints the git hash. pkttime.exe does not link `log.c`.

**The build before the reorder** (`a7` ahead of `a9`), kept only as the reason for it
(`model/icache_before_reorder.txt`): pkttime.exe `7389679f`, mglx.dll `550c0853`, mglx_rec.dll
`95bf641e`, trace `d28e91e3`. None of these files remain.

## 3. Evidence files and how each was made

Before this manifest was written, every command below was run again except the docker runs
and `build.sh`. Unless a row says otherwise, the output matched the file here **byte for
byte**. The Wine reports were checked against their sources in `minigl/out/pkttime_f7`.

Two inputs the model tools share:
- **`DIS`, the disassembly.** It is not kept:

      i686-w64-mingw32-objdump -d -M intel --insn-width=16 \
          $PWD/minigl/out/pkttime_f7/pkttime.full.exe > DIS

  The file's second line carries the absolute path; the tools do not read it.
- **`T`, the trace:** `minigl/out/pkttime_f7/demo1u.trace`, with its `.idx`.

Every tool takes `minigl/tools` as its first argument, for `p5model.py`.

### model/

- **`p5u.txt`, `p5u.json`:**

      python3 -B minigl/tools/pktcost.py p5 DIS T --json model/p5u.json > model/p5u.txt

- **`cost_p5u.txt`, `cost_p5u.json`:**

      python3 -B minigl/tools/pktcost.py cost voodoo2/results/pkttime1223/mix.json \
          model/p5u.json --twins model/p5u.json --json model/cost_p5u.json > model/cost_p5u.txt

  `--twins voodoo2/results/pkttime1223/p5.json` gives the same bytes.
- **`counts.json`:** `python3 -B voodoo2/results/f7_1223/tools/p5count.py minigl/tools DIS T`.
  The drain argument is left at its default, 7.56.
- **`fastpath.txt`:**

      python3 -B tools/fastpath.py minigl/tools DIS tools --list _mgl_pkt_x87_10

  Here `tools` is this folder's `tools/`, which holds `p5count.py`.
- **`split.txt`:** `tools/split.py minigl/tools DIS T minigl/out/pkttime_f7/demo1.pktrec tools`
- **`reweight.txt`:**

      tools/reweight.py minigl/tools DIS T minigl/out/pkttime_f7/demo1.pktrec tools \
          voodoo2/results/mglx1223/pkttime/243_time.txt

- **`icache.txt`:** `tools/icache.py minigl/tools DIS T NM_EXE NM_DLL`. The two symbol files are:

      i686-w64-mingw32-nm -n minigl/out/pkttime_f7/pkttime.full.exe > NM_EXE
      i686-w64-mingw32-nm -n minigl/out/pkttime_f7/mglx/mglx.dll.full > NM_DLL

- **`icache_before_reorder.txt`:** the same command on the build before the reorder. That build
  is gone, so this file **cannot be rebuilt**. Its first line says which build it was.
- **`prefix.txt`:** `tools/prefix.py minigl/tools DIS T`
- **`offpath.txt`:** `tools/offpath.py minigl/tools DIS T`
- **`branches.txt`:**

      B="python3 -B tools/branches.py minigl/tools DIS T"
      { $B UA 0x0000bc00 _pk_vok _pk_put _mgl_xform; echo
        for a in "UC 0x0002b800 _pk_put" "UA 0x0002b800 _mgl_pkt_x87_9" \
                 "UX 0x0000bc00 _mgl_pkt_x87_10" "UX 0x0002b800 _mgl_pkt_x87_a9"; do
            $B $a | grep -v '^  *[0-9a-f]\{6\} '
        done; } > model/branches.txt

  The last four sections keep only their totals and their distinct-branch counts.

### wine/

All runs used docker image `retro-wine-gl:bookworm`
(`sha256:d1b913d86a3cfaaa4f88aa1c3472453c417d750d352e40a2bae8a139bdfec8a1`), from
`minigl/out/pkttime_f7`, in this form:

    docker run --rm --name mglxf7-<n> --network none --user $(id -u):$(id -g) [--cpuset-cpus 6] \
        -v $PWD:/w retro-wine-gl:bookworm sh /w/<script> > run<n>.txt; echo "docker rc=$?" >> run<n>.txt

The report copies here are pkttime's files with their CRs removed (`tr -d '\r'`). Each was checked
against its source in `out/pkttime_f7`.

| container | script (copy here) | pinned | evidence |
|---|---|---|---|
| `mglxf7-3` | `container.sh` | no | `check.txt`, `checku.txt`, `traceu.txt` (its stdout), `unpinned/timeu_with_load.txt` (its `timeu`, beside a test run), `rc.txt`; the trace `demo1u.trace` |
| `mglxf7-4` | `container_time.sh` | no | `unpinned/timeu_0..2.txt`, `unpinned/rc.txt` |
| `mglxf7-5` | `container_time.sh` | `--cpuset-cpus 6` | `timeu_p6_0..2.txt`, `rc_time_p6.txt` |
| `mglxf7-6` | `container_time_plain.sh` | `--cpuset-cpus 6` | `time_p6.txt` (the plain `time` mode, for `test_minigl_pkttime.py`'s opt-in Wine check), `rc_time_plain_p6.txt` |

Every exit code was 0. No `mglxf7-*` container remains (`docker ps -a`).

- **`tsc_wineu.txt`, `tsc_wineu.json`:**

      python3 -B minigl/tools/pktcost.py pkttime voodoo2/results/f7_1223/wine/timeu_p6_1.txt \
          --json voodoo2/results/f7_1223/wine/tsc_wineu.json > voodoo2/results/f7_1223/wine/tsc_wineu.txt

- **`cost_wineu.txt`, `cost_wineu.json`:**

      python3 -B minigl/tools/pktcost.py cost voodoo2/results/pkttime1223/mix.json \
          voodoo2/results/f7_1223/wine/tsc_wineu.json --json .../cost_wineu.json > .../cost_wineu.txt

  There are no twins, so its "x87 bodies everywhere" line means nothing. These are host clocks,
  not a P54C's (`WHY.md` section 6).
- **`build.txt`, `make.txt`:** `build.sh`'s own output. `make.txt` carries `audit.py`'s
  verdict: `ok - 368 exports, imports KERNEL32.DLL 15, USER32.DLL 5, GLIDE2X.DLL 39`. A rebuild
  prints its own paths and the git hash it builds at.

### host/

- **`harness.txt`.** Run the test with a known temporary folder, then run the harness it built:

      python3 -m pytest -q -p no:cacheprovider tests/python/test_mglx_f7_bodies.py --basetemp=BT
      cd BT/f70 && ./f7_real | grep -E '^(PASS|EDGE|ECOUNT|EBODY|ECOLOUR) '

  Below the comment line, that is the file. The 60 DISPATCH lines, the 48 PROBE lines and END
  are left out.
- **`mutants.txt`.** Below the comment line, its five `MUT` lines come from
  `python3 -B tools/mutlines.py BT/f70` (this folder's `tools/`), which runs `./f7_mut_<name>`.
  The last line is pytest's own summary of the run with `-k a_body_that_writes_one_word_wrong`.
- **`x87u0_vs_head.txt`.** `emit_pkt.c` is compiled with the Makefile's CFLAGS less the prefix
  maps, `-DMGLX_VERSION="x" -DMGLX_GIT="x" -DMGLX_DATE="x"`, from inside its own `src/`, in
  three ways:
  - this tree with `-DMGL_EMIT_X87=1 -DMGL_EMIT_X87U=0`;
  - this tree with `-DMGL_EMIT_X87=1` alone;
  - `git archive b3872a40 minigl/src` with `-DMGL_EMIT_X87=1`.

  All three objects have md5 `0ee5a8ffc99cbe746b5436da61be973b`. The rerun added
  `git archive 410d521d minigl/src`: the same md5.

### plan/

- **`dryrun.txt`:**

      python3 tools/pkttime/run243.py out/pkttime_f7 --ux --host 192.168.1.243 --reps 5 --wait 150

  Run from `minigl/`, exit 0. It contacts nothing.
- **`RUN_BAT.txt`:** `run243.run_bat(5, 8, ux=True)`, the batch it would upload, 187 bytes,
  CRLF line ends.

## 4. Tools here (`tools/`, MIT, each with a usage line)

| tool | md5 | makes |
|---|---|---|
| `p5count.py` | `f7b8786d3e211ed22c2878ab1c292074` | `model/counts.json` (and is loaded by the others) |
| `fastpath.py` | `526f63cebd9d66f5b51cab305ce07955` | `model/fastpath.txt` |
| `split.py` | `cf2529efc6f62d832e71f661dbc64c38` | `model/split.txt` |
| `reweight.py` | `e8fa1fd1662e4db12372fac6c211208c` | `model/reweight.txt` |
| `icache.py` | `87e91d11de612f6cd115d080a7df3b74` | `model/icache.txt` |
| `prefix.py` | `fbb2b381eaed0768cdd411cb2ba92802` | `model/prefix.txt` |
| `offpath.py` | `22de9a9f367def4f3639f208c0276012` | `model/offpath.txt` |
| `branches.py` | `071ca24bee338bbf42de629906ba8619` | `model/branches.txt` |
| `mutlines.py` | `4166c2b0eff44873a7f8268719021b08` | `host/mutants.txt`'s MUT lines |

## 5. Versions

- i686-w64-mingw32-gcc 13-win32
- GNU objdump 2.45.90.20260125 (mingw)
- host gcc 15.2.0 and GNU ld 2.46, for the harness's `-m32` / `elf_i386` link
- Python 3.14.4
- Wine 8 in the docker image above
- The host CPU: Intel Core Ultra 9 285K, family 6 model 198, 24 cores. It is not a P5.

## 6. Tests

- `tests/python/test_mglx_f7_bodies.py`: 11 tests, 15 items.
- `tests/python/test_minigl_pkttime.py`: plan c's test, still green with the changed `pkttime.c`,
  `run243.py` and `pktcost.py`. Its opt-in Wine check also passes with
  `MGLX_PKTTIME_OUT=minigl/out/pkttime_f7`.
- **Every minigl test file with F7's changes in the tree** (`test_minigl_build`, `_x87_emit`,
  `_x87_xform`, `_probe`, `_wine`, `_pkttime` and `test_mglx_f7_bodies`), run once more after the
  README edits: exit 0. 179 items: 173 passed, 6 skipped. All six skips are opt-in Wine or docker
  runs, and each one names itself.
- After that, one more change to `test_mglx_f7_bodies.py`: its skip message for a missing
  recording now names all three places it looks. It and `test_minigl_pkttime.py` were run again:
  exit 0, 35 passed, 1 skipped (the opt-in Wine check).
