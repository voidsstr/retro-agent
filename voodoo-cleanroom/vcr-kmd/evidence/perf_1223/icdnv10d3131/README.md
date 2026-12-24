# DOOM 3 1.3.1 on the NV10 lane: the tools take both builds, and the live trace is unchanged

2026-12-23. Clean-room lane (`voodoo-cleanroom/`): DOOM 3's NV10 back end on our MesaFX ICD.
Design: `voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md` (Appendix B.1 is new).

**Host and Docker only.** No fleet box was contacted. Nothing ran on silicon. The share was read,
never written.

Labels: **[V]** verified here, by a command in `logs/commands.txt`. **[I]** inferred.

## Why

Commit `a748a8b3` moved the library's `DOOM3.exe` from 1.3 to 1.3.1 [V]. The NV10 lane had pinned
1.3 in four places: `tools/nvxref.py`, the S0e harness `tools/nv10s0e_d3wine.sh`,
`tests/python/test_nvxref.py` and `tests/python/test_nv10_trace.py`.

| build | md5 | bytes | in the library |
|---|---|---|---|
| 1.3 | `7cd77c22b38c223ef1047083e374875a` | 5,832,704 | until 2026-12-23. No copy is left. |
| 1.3.1 | `aeb70394c2fb93a8d16b727c66fcaf38` | 5,836,800 | since 2026-12-23 |

All four now take both builds and refuse any other exe [V].

## What changed

| file | change |
|---|---|
| `tools/nvxref.py` | `KNOWN_EXES`: md5, size, version and addresses of each build. The md5 is checked first, before the PE is parsed. An md5 neither build has is refused. A known md5 must give exactly its entry's addresses, or the tool refuses. `--check` compares the calls alone, under the fixture's own exe block, which must be a known build's. A file that is not a PE is refused as such. |
| `tools/nv10s0e_d3wine.sh` | Takes 1.3 or 1.3.1. `tree_md5.txt`, the copy and check output and `run.txt` name the version. Refuses an exe that changed while it was copied. |
| `tools/fixtures/nv10_retail_calls.json` | Unchanged. It stays 1.3's file (next section). |
| the two test files | Both builds, every refusal, and the old values. |
| the design doc | Appendix B.1: 1.3.1's addresses, measured. |

## Why the fixture stays 1.3's file

- It is S0a's reviewed output. S0a's `MD5SUMS` records its md5, `faecc48a...` [V].
- It cannot be written again: no 1.3 exe is left.
- Its readers use only its schema, list and passes: `nv10_trace_check.load_fixture` and
  `test_nvref_c_transcribes_the_fixture` [V].
- The two builds issue the same calls [V]. Written from 1.3.1, the fixture differs only in its exe
  line (`logs/nvxref/fixture_131_diff.txt`) [V].

## 1.3.1's code [V]

- `nvxref.py` read the share's exe in place, with no copy made. Its listing pairs line by line
  with S0a's 1.3 listing: 76 lines each.
- With every address masked, only the size and md5 line differs. Enums and stack offsets are equal.
- Every address moved by one of nine shifts. The renderer's code moved by +0x200
  (`logs/nvxref/shifts.txt`). The addresses are in design Appendix B.1 and in `KNOWN_EXES`.
- The tool as it was at `a748a8b3` (`--any-md5`) and this change's tool print the same listing for
  1.3.1. The new one adds a build line.

## The tree [V]

`nv10s0e_d3wine.sh copy`: 19 files, each md5-equal to its source, in 58 s. Against S0e's 1.3 tree
(`logs/copy/treediff.txt`):

| | files |
|---|---|
| the same | `pak000`-`pak007.pk4`, `game00.pk4` |
| changed | `DOOM3.exe`, `version.inf`, `game01`-`game03.pk4`, `gamex86.dll`, `zz_fleetvideo.pk4` |
| added | `pak008.pk4`, `zpak003.pk4` |

## The live runs [V]

The setup of S4's runs 1 and 43: demo1 under Wine (`retro-wine-gl:bookworm`, `d1b913d86a3c`, no
network), 640x480, `r_renderer nv10`, `RETROGL_NV10=flat`, `image_useNormalCompression 1`, cfg
`wait 2300;vid_restart;wait 120;quit`, trace cap 1000 MB. The ICD is S4's reviewed DLL `26623b36`.

| run | exe | ICD | exit | trace bytes | checker |
|---|---|---|---|---|---|
| 131 | 1.3.1 | `26623b36` | rc 0 after 155 s | 1,052,804,302 | PASS, 12 of 12 checks |
| 132 | 1.3.1 | `26623b36` | rc 0 after 155 s | 1,052,803,541 | PASS, 12 of 12 |
| S4's 43 | 1.3 | `26623b36` | rc 0 after 155 s | 1,052,803,574 | PASS |
| S4's 1 | 1.3 | `2f1a1a9c` | rc 0 | 1,052,803,470 | PASS |

The recorder (`glide3x.dll`) is built for each run and its md5 differs each time, in S4's runs too
[V]. [I] The build stamps its time.

## The reduced trace against the S4 fixture [V]

`nv10_live_demo1_s4.trace` was cut from S4's run 1: DOOM 3 1.3, and S4's DLL before its review,
`2f1a1a9c`. Run 131's trace was cut by the same command (`logs/d3/fixture_compare.txt`):

- the same six windows, 318,024 bytes, the same size as the fixture;
- each window holds the fixture's records once sequence numbers and the D counters `n=`,
  `serial=` and `look=` are made window-relative;
- what still differs: header lines 2 (trace size and md5) and 5-7 (the run's totals, programs and
  p4 lines), and the T line, where the cap cut the trace (record 4,227,388 in run 131, 4,227,364 in
  the fixture);
- absolute sequence numbers: window 1 starts at 42 in both. The other five start 2,757 to 10,961
  records earlier here.

**Why: the differences are the size two runs of one build show [V]. A small 1.3.1 effect cannot be
ruled out [I].**

- Run 132 repeated run 131's setup exactly. Its whole-run counts differ from run 131's by the same
  order as S4's two 1.3 runs differ from each other (`logs/d3/counts.txt`):

  | | 131 | 132 | S4's 1 | S4's 43 |
  |---|---|---|---|---|
  | D records | 374,881 | 374,894 | 374,916 | 374,867 |
  | spec draws checked | 62,313 | 62,326 | 62,325 | 62,313 |
  | whole-run draws | 4,329,471 | 4,330,307 | 4,331,097 | 4,330,103 |
  | p4 line | 799,484 | 799,650 | 799,808 | 799,610 |
  | first pending GL error, seq | 2,438,422 | 2,445,448 | 2,449,381 | 2,441,117 |

  In all four: 130 views, 205,860 calls with an error pending, spec 19.47-19.48 % of the checked
  draws.
- Between the builds, the four pairs of a 1.3.1 run and a 1.3 run differ by 204 to 1,626 whole-run
  draws, against 836 and 994 within a build. On the draws, the p4 line and the first pending error,
  one pair differs more than either pair of one build: run 131 against S4's run 1, the lowest 1.3.1
  run and the highest 1.3 run. Design Appendix B.1 has every gap [V]. [I] Two runs per build cannot
  tell a build effect of that size from run-to-run variation.
- Run 132's reduced trace keeps four of the fixture's windows: 1, 2 (at view 13, not 7), 5 and 6.
  Its windows 3 and 4 match the fixture's windows 4 and 3, record for record, but for one surface:
  5 draws with `count=342 verts=75` where the fixture has `count=204 verts=52`, and 5 the other way
  round. The program keys are the same. [I] Views 92 and 93 of this run came from other frames.
- The whole traces of runs 131 and 132 (`logs/d3/trace_compare.txt`), scrubbed as a fixture is: 2,017
  of 2,038 and 2,040 clear-to-clear chunks align. Of the 15 inserted or deleted chunks, 13 repeat a
  chunk found 7 to 54 times in the two traces. The 13 replaced pairs differ by 1 to 3 records (1 or
  2 draws), apart from the last chunks, which the cap cut.
- Unscrubbed, 1,558 chunks align. In each of the first 40 equal-length pairs the first difference is
  one light colour: `CombinerParameterfvNV CONSTANT_COLOR1`'s value, the N record's `c1`, or
  `cur.col`.
- [I] The timedemo draws a frame when the wall clock lets it. A frame can repeat or slip, and an
  animated light's colour is read at another time.
- S4's full 1.3 traces are gone. So 1.3 and 1.3.1 are compared through the reduced trace and the
  counts only.

The new reduced traces are not kept: no test needs them. Their md5s are in
`logs/d3/fixture_compare.txt`.

## Not kept, and the key

- The traces, the reduced traces, the game copy and its key file were deleted with the scratch.
  The DLLs stay in S4's evidence folder (q2once worktree). No DLL, EXE, TGA, dump or raw trace is
  committed.
- The key file was copied only into the harness's workdir, and from there by the harness into the
  container. The container's Wine prefix went with the container (`docker run --rm`). No
  `nv10s2-s0e-*` container is left.
- `logs/keyscan.txt`: this folder, the changed tools, the tests and the design doc, scanned for the
  key. No hit.

## Other pins of 1.3, left alone

Not the NV10 lane's, or dated evidence:

| file | what |
|---|---|
| `scripts/benchmarks/doom3_v5patch.py`, `v56k_bench.py` | another session's patcher and bench. They already know 1.3.1. The patch site moved from 0xaac51 to 0xaad61: +0x110, the shift `shifts.txt` measured for the entry-point pushes of that code [V]. |
| `tests/python/test_doom3_staging.py` | accepts both builds already |
| `tests/python/test_v56k_doom3_key.py` | names 1.3's md5 in a comment |
| `docs/research/doom3-v5/r01`, `r05`, `r06`, `r07` | dated research |
| `vcr-kmd/evidence/perf_1222/icdnv10*`, `perf_1223/icdnv10s4/logs/r2/d3wine_r2.sh`, `perf_1215` | dated evidence |

## Tests

See `logs/tests.txt`.
