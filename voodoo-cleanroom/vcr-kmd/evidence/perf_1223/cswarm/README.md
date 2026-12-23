# cswarm - why Counter-Strike 1.6 runs slow on .124 (one measurement step)

Clean-room lane. The box is the Voodoo 5 6000 on `.124`: XP SP3, an Athlon XP 2400+ (SSE1, no SSE2) and
255 MB. 2026-12-23. **This step measures. It decides nothing about any driver.**

**Status: RAN 2026-12-23 10:26-11:02** (`queue_main_1222.sh`; log `run_cswarm.log`). All 28 cells
have a bench row and no read set is missing. The box was found in state 0100 and put back as found
(`box_state_after.txt`, `local_glides_after.txt`). The result is just below; sections 1-12 are the
plan as it was armed.

## Result (2026-12-23)

All numbers are from `cswsum.txt`. Table 2b holds XP's own counters for each cell, with no WMI in it.

**The climb happened again.**
- After the reboot: 50.6, 55.5, 62.1, 60.3, 74.0, 86.4, 103.6, 109.6, 110.9 fps. Against uptime,
  r = +0.96.
- After one Serious Sam TSE run (at 26 minutes uptime): 62.3, then 105.7, 131.3, 105.6.
- After the ICD swap to B (0.1.106 `8b5f1da7`) and back to A (0.1.105 `a73eb2b5`): 92 % and 85 % of
  each block's fastest on the first run, so only a small dip.

**What it rules out**
- **A slower CPU clock, or STPCLK throttling, outside the game.**
  - The TSC read 2004.5 MHz on all 56 reads.
  - The CPU loop's wall time was 400.2 ms before slow cells and 399.8 ms before the fastest, at normal
    priority. At time-critical priority it was 399.4 ms against 399.5 ms.
  - Other threads took 0 % of the loop.
  - `QueryPerformanceFrequency` is 3579545, the ACPI PM timer, so the loop does not time itself on the
    CPU's clock.
- **Another process taking CPU.**
  - `csrss.exe` took 1.3-1.7 s and `explorer.exe` 1.1-1.2 s in every cell, slow or fast.
  - The only processes started inside a cell were the read set's own `wmic`, `wmiprvse` and `cmd`.
- **A CS setting.** `cstrike\config.cfg` kept one md5 (`bd8b83f3`) across all 28 cells. The Valve
  registry key changed once, in the first cell.
- **Time since the boot.** TSE at 26 minutes uptime brought the next run back down to 62.3 fps.
- **A kernel pool leak as the cause.**
  - Over the 28 cells, nonpaged pool grew 0.62 MB and paged pool 1.37 MB.
  - The nonpaged growth came in steps: the first cell, the first cell after the swap back, and the last
    cell.
  - The pool sizes do not fall with the fps. Without pool tags, the owner of the growth is unknown.

**What follows the fps: reading from the disk during the cell**

| XP counter over the cell (table 2b) | r against fps, 27 CS cells | slow cells (cs01-04, cs24) | fast cells (cs07-13) |
|---|---|---|---|
| pages read in | **-0.95** | 22,000-24,300 (about 90 MB) | 10,000-11,600 (about 40 MB) |
| hard read operations | -0.72 | 2,900-4,100 | 1,780-1,950 |
| DPC + interrupt ms | -0.87 | 900-1,125 | 560-690 |

- **The extra time matches the extra reads.** cs01 ran its demo 11.2 s longer than cs08 (20.66 s
  against 9.53 s) and made 2,317 more read operations. That is about 4.8 ms a read, the speed of a
  seeking IDE disk.
- **XP's system cache shrank as CS got faster.** Before a cell, r = -0.69. It held 23 MB after the boot
  and 8-10 MB when CS was fast. So the cache candidate in section 2 does not fit as written.
  - Between runs, CS's files wait on XP's standby list. That list is counted as available memory, and
    XP has no counter for it.
- **Writes to the pagefile.** 2,019 and 1,731 pages were written to the pagefile in the first runs
  after the boot (about 8 MB, cs02-cs03), then 576, then none. XP was still paging other processes'
  memory out while CS was slow.
- **Reading (unproven):** every CS launch reads at least about 40 MB from the disk. While XP's memory
  settles after a boot or a large game, it reads about 90 MB, and the demo waits on the disk.
  - **Not measured:** which files these are, and whether the reads fall during the demo or during the
    load. The correlation of -0.95 only says that they move with the demo's speed.

**What is not explained**
- **Warm cells spread widely.** Taking a cell as warm when it read in fewer than 13,000 pages:
  - A had 16 warm cells, 86.4-131.3 fps, mean 104.9, SD 10.4 (CV 9.9 %).
  - B had 4 warm cells, 104.8-113.7, mean 109.0.
  - cs25 and cs26 read in the same 10,000 pages and ran 105.7 and 131.3 fps.
- **No driver conclusion**, by design. B's 4 runs fall inside A's spread.
- **Every CS run starts about 290 MB of fresh, zeroed memory on a 255 MB box.** Each cell took
  71,000-84,000 demand-zero faults, slow or fast, and about 82,000 transition faults. A process that
  allocates and frees that much takes pages from the same standby list that holds CS's files between
  runs.
  - **Not measured:** which process allocates them: the game, our ICD, Glide or DirectSound.

**What it changes**
- **CS 1.6 on `.124` cannot settle a small A/B.** With a CV near 10 %:
  - Telling a 3 % difference would need well over 100 runs per arm.
  - About 15 runs per arm resolve a 10 % difference.
  - Gates should judge small ICD or Glide changes on Quake II, Quake III and RtCW, and use CS only for
    large effects and for its pictures.
  - A CS cell counts only when its pages read in are near the warm level (2b `pg in` under about
    13,000). Never take one right after a boot or after TSE.
- **Next, measured on the host: how much memory our ICD itself takes and frees each frame.** Count our
  ICD's heap and `VirtualAlloc` traffic per frame under Wine. If it churns, cutting that saves CPU and
  leaves XP's standby list alone.
- **For the user: the box has 255 MB.** More memory would likely remove the post-boot disk waits. That
  is a hardware decision, and it is unproven.

Queue line, relative to `perf_1221`:

    ../perf_1223/cswarm ../perf_1223/cswarm/run_cswarm.sh

`queue_main_1222.sh` writes its log to `run_cswarm.log` here.

## 1. Why this step exists: three observations

**The test.** Counter-Strike's timedemo has 1045 frames and runs as `cs16` 1024x768x32, 4 chips, cfg 5.
It runs on our stack: the MesaFX ICD as `system32\retroicd.dll`, h5 Glide as `system32\glide3x.dll`, and
vcr-kmd.

**The problem.** In three situations it runs at less than half speed, then climbs back over several runs.
Every number below was read back from its source file for this README.

| # | situation | source | ICD / Glide / lane | fps, run by run | bench `mem_avail_mb` |
|---|---|---|---|---|---|
| 1 | after a reboot | `../icd0106/round_cs_a1/all/*/results.csv` | 0.1.105 a73eb2b5 / 094g d2c099dc in system32 / plain `cs16` | 46.4, 57.6, 62.1, 61.5, 75.7, 83.3, 98.5, 126.0, 129.0, 129.7, 131.0 | 131, 131, 144, 164, 170, 172, 174, 174, 174, 175, 175 |
| 2 | after a system-ICD swap to 0.1.106 and back | `round_cs_b`, then `round_cs_a2`, same folder | B 8b5f1da7, then A a73eb2b5 / d2c099dc / plain `cs16` | B (8 runs): 119.0, 131.2, 132.2, 132.1, 130.7, 131.7, 133.5, 131.8. A again: 70.7, 87.7, 92.0, 95.2, 99.3, 100.3 | B: 174-175. A again: 174, then 168-169 |
| 3 | after one Serious Sam TSE run | `../../perf_1222/icd0105_rtcs/README.md`, lines 50-68 | a73eb2b5 on `cs16:allours`, with 094i 877684c2 **beside** every game (`V56K_CLEANROOM_GLIDE`, its `run_gate.sh` line 366); TSE on `serioussam2:opengl-speed+ours` | 63.0, 108.1, 132.7 (boot 1); 60.2, 104.3, 130.2 (boot 2) | 174-177 for the first two runs (line 65) |

**Observation 1.**
- The runs started between 11:17:08 and 11:25:04Z, in one round, 41-62 s apart.
- The memory stops climbing at the seventh run (174 MB), but the fps climb for two more runs.
- The rtcs README saw the same climb after each of its own boots: 46.7 … 126.9 (`b1_pre`) and 43.5 …
  130.2 (`b2_pre`).
- The same README (lines 68-69) notes that an earlier release gate's `sys_105a`, which ran more than
  three hours into its boot, was fast within four runs.

**Observation 2.** The A round after the swap was slow with as much memory free as the fast B round
before it had.

**Observation 3.**
- Its two TSE runs differ. Boot 1 used the bench's 10 s close. Boot 2 set `FX_GLIDE_STATS`, which gives
  the 60 s close.
- The rtcs README concludes that "free memory is not what CS waits for".
- It suggests that a file cache emptied by a cold boot or by a large game would fit. That is a
  hypothesis, and it is one of the things this step measures.

## 2. The candidates, and the number that tells each apart

None of these is proven. Around every run, the step reads the numbers that tell them apart. The last
column says where each number is in `cswsum.txt` (section 9).

| candidate | it would show as | where |
|---|---|---|
| memory pressure at 255 MB | fps follow the available memory before the cell; slow cells have more hard page reads; the runs after the trim jump | table 1 `avail`, 2b `hard rd` / `pg in`, the r lines and the trim line in section 4 |
| the file cache emptied (by the boot, the swap's DLL copies or a big game), then refilling | the resident system cache before a cell climbs with the fps; slow cells have more hard page reads and pages read in; TSE shrinks the cache and CS is slow again after it | 2b `syscache b>a`, `r(fps, system cache resident before)`, the TSE lines in section 4 |
| growth of the kernel pool or of system PTEs (a vcr-kmd leak would be ours) | pool bytes and allocation counts climb across the run and do not come back; free system PTEs fall | the two pool lines in section 4 (from wmic, and from XP's counters) |
| CPU time taken by another process | other processes take CPU seconds across slow cells; processes start inside a cell; the normal-priority loop is slower than the time-critical one, with other threads above 0 % | section 3; the CPU-loop lines in section 4 |
| a driver's DPCs or interrupts | DPC and interrupt ms are high, during the cell and during the loop, when CS is slow; the loop is slower at both priorities, with its own CPU time below wall time | 2b `dpc ms` / `int ms` / `ints`; table 1 `dpc+in`; section 4 |
| STPCLK throttling, or a slower CPU clock | the loop is slower at BOTH priorities, its own CPU time is about equal to wall time, and nothing else is busy (the TSC MHz may or may not drop: section 5) | the CPU-loop lines and the QueryPerformanceFrequency line in section 4 |
| a CS setting written into `cstrike\config.cfg`, or into the Valve registry key | the config md5 changes across a cell (B's runs especially), and the fps change with a version | table 1 `cfg` / `reg`, the config lines in section 4, `reads/cfg/` |
| the time since the boot, not the number of runs | after the swap, the trim and TSE, the fps follow uptime the way they did after the boot | table 1 `up`, the per-block uptime lines in section 4 |

### What no number here can tell

- **What happens inside the timedemo.** No read runs during a cell.
  - The cell's interval (2b) also holds the bench's launch, the map load, the demo, the close wait, and
    the round's own start and end. A slow demo and a slow load look the same in its totals.
  - `hl.exe` is in neither process list, so its CPU time appears only inside 2b's busy seconds.
  - CPU times are sampled at XP's clock tick of 15.6 ms. DPC and interrupt time is charged to no thread.
- **Which kernel allocation grows.** The pools are read as bytes and as counts. There are no pool tags
  (no poolmon), so a growing pool could belong to any driver.
- **What the reads change.**
  - Each cell here is its own round, with a read set of about 7 s on each side. The observations ran 6-11
    cells back to back inside one round, 41-62 s apart.
  - `calib` and the set costs measure what a read costs. What the reads change about the next cell
    cannot be measured here.
- **The trim's own share.** There is no control (the same pause without a trim), and the runs before
  the trim may still be climbing.
- **Throttling during the game.** The CPU loop samples about 1 s per read set (two runs of about 0.5 s),
  never during the game.
  Whether a Stop Grant cycle stops the K7's TSC on this board is not known, so only the pattern at both
  priorities counts (section 5).
- **Which of several things that climb together the fps follow.**
  - Within one block, uptime, run count, available memory and the cache all rise together.
  - A correlation over the 27 cells can separate them only where a swap, the trim or TSE moves one
    without the others.
  - This is one pass, with no repeat and so no spread.
- **Observation 3's configuration.** It is not repeated. This step runs plain `cs16` and TSE on
  `serioussam2:opengl-speed`, both over the system32 Glide.
- **Observations 1 and 2, if the box is found in state 0104.** The system Glide is then 094i 877684c2,
  not those observations' d2c099dc. Section 0 of `cswsum.txt` flags this.
- **The card.** No number in cswsum comes from the board. The rounds keep their kernel ring
  (`ring_cfg5.txt.xz`).

## 3. The sequence (`plan.txt`; `cswsum.py --check-plan` holds it to the brief)

| # | step | what |
|---|---|---|
| 1 | `stage` | put cpuloop.exe and memtrim.exe in `C:\RETRO_AGENT\cr` as `cswarm_cpuloop.exe` and `cswarm_memtrim.exe`; DOWNLOAD each back and check its md5 |
| 2 | `icd A` | wait until no game holds the ICD (`games_gone.py`), then install A as the system ICD (`restore_icd.py`) and read it back |
| 3 | `boot` | the ONE clean cfg 5 boot: `v56k_aa_round.py --cfg 5 --stop-on-cell-failure --only boot0`. It runs the safe-reboot, waits for the agent, settles 150 s, runs its preflight, and runs no cell |
| 4-13 | `cs01_warm` … `cs10` | CS on A, x10 |
| 14 | `icd B` | B as the system ICD |
| 15-18 | `cs11` … `cs14` | CS on B, x4. This is the brief's 4; observation 2's B round ran 8 |
| 19 | `icd A` | A again |
| 20-25 | `cs15` … `cs20` | CS on A, x6 |
| 26 | `trim` | `memtrim.exe trim`, refused if a game runs |
| 27-29 | `cs21` … `cs23` | CS on A, x3 |
| 30 | `tse1_warm` | Serious Sam TSE once (below) |
| 31-34 | `cs24` … `cs27` | CS on A, x4 |
| 35 | `calib` | what the reads themselves cost |

There are 27 CS cells and 1 TSE cell, then the put-back (section 6).
- **The CS cells.** Each one is `cs16` 1024x768x32 on the opengl-icd lane, with 4 chips and cfg 5.
- **The TSE cell** runs `serioussam2:opengl-speed` 1024x768x32 over the system32 Glide.
  - It sets `FX_GLIDE_STATS=C:\RETRO_AGENT\cr\cswarm_tse.gstats`, for one reason only: to get the
    bench's 60 s close wait (`v56k_bench.EXIT_FILE_ENV`), as rtcs's boot-2 TSE did. icd0106's TSE rounds
    and rtcs's boot 1 used the 10 s close.
  - The step refuses to start if the string `FX_GLIDE_STATS` appears in A, B, 094g or 094i, so nothing
    the cell loads can read the variable.
- **Each cell is its OWN round**: `v56k_aa_round.py --cfg 5 --no-reboot --stop-on-cell-failure
  --no-shots --cell-timeout 2400 --cells-file cells_cs.json|cells_tse.json --only <cell>`.
  - `V56K_CLEANROOM_ICD` is set to the arm's DLL. It only labels the run, because CS and TSE stage no ICD.
  - Every cell runs over the system Glide the box was found with. The step never writes that Glide.
- **The arms** are read-only, and their md5s are checked:
  - A = `../../perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll` (it names `[voodoo-cleanroom 0.1.105]`)
  - B = `../icd0106/opengl32_retail_v0.1.106_8b5f1da7.dll` (it names `[voodoo-cleanroom 0.1.106]`)

### The reads (`cswbox.py`): before AND after every cell

A read set runs in the same order before and after a cell. It opens one agent connection per command and
closes each one gracefully. A failed read writes its row with a note, and never stops the step.

1. **SYSINFO**: the agent's `avail_mb`, load and `uptime_seconds`. Agent-internal.
2. **cpu**: EXEC `cswarm_cpuloop.exe` (section 5).
   - It reads XP's counters (`ctr.csv`, read `cpu0`, `at=start`), runs the loop at normal and at
     time-critical priority (`cpu.csv`), and reads the counters again (`cpu1`, `at=end`).
   - It runs before the set's first wmic read. The bench's quiesce kills `wmiprvse.exe` before every
     cell, so in an AFTER set that first wmic read starts WMI again. `cpu0` is therefore the first number
     after a cell that no WMI start has touched.
3. **mem**: ONE EXEC of `wmic path Win32_PerfRawData_PerfOS_Memory get … /value`.
   - It reads the brief's eleven raw counters: AvailableBytes, CacheBytes, CacheBytesPeak,
     PoolNonpagedBytes, PoolPagedBytes, CommittedBytes, PageReadsPersec, PagesInputPersec,
     PageWritesPersec, PagesOutputPersec and PageFaultsPersec.
   - The same query also reads SystemCacheResidentBytes, PoolNonpagedAllocs, PoolPagedAllocs,
     TransitionFaultsPersec and CacheFaultsPersec.
   - If the answer has no AvailableBytes, it asks for the eleven alone, and then for PageReadsPersec
     alone.
4. **procs**: ONE EXEC of `wmic process get Name,ProcessId,WorkingSetSize,PageFaults,PrivatePageCount,KernelModeTime,UserModeTime /value`.
5. **files**: read-only and agent-internal.
   - A DIRLIST of the CS root, `cstrike`, `platform\config` and `config`.
   - The md5 (by DOWNLOAD) of `cstrike\config.cfg`, `voice_ban.dt`, `custom.hpk` and
     `platform\config\ServerBrowser.vdf`, **but only when the listing shows the file at 1 MB or less**.
     A larger or unlisted file is recorded by its size. If a folder cannot be listed, only `config.cfg`
     is fetched.
   - In an AFTER set, also every file in those folders whose size or time changed across the cell: at
     most 8 files, of at most 1 MB each.
   - The bench's own files (qconsole.log, V56KBENCH.BAT, the demo, listenserver.cfg) are listed but not
     fetched.
   - `REGREAD HKCU Software\Valve\Half-Life\Settings`.
   - Each new version of `config.cfg` is kept in `reads/cfg/`.
6. **mem2**: the same memory read again.
7. **ctr**: EXEC `cswarm_cpuloop.exe ctr`: XP's counters once more, with no loop and no WMI.

Each cell then has two kinds of delta:
- **The cell's own interval** runs from the BEFORE set's `ctr` to the AFTER set's `cpu0`. No wmic read
  from either set falls inside it (section 2b of cswsum.txt).
- **The wmic deltas** are the AFTER set's `mem` minus the BEFORE set's `mem2`. They include the AFTER
  set's cold WMI start (section 2 of cswsum.txt).

**The trim** (`cswbox.py trim`) runs in this order:
1. PROCLIST and WINLIST. If a game image is running, owns a window or has the foreground, or if either
   list cannot be read, the trim is refused: exit 3, reported, and the step goes on.
2. A mem read, then ctr `t0`.
3. `cswarm_memtrim.exe trim`.
4. ctr `t1`, then a mem read. The interval from `t0` to `t1` holds the trim and nothing of WMI.

**The calibration** (`cswbox.py calib`) runs once, at the end. It puts a ctr read between every two
reads:
1. `k0`, `k1`, mem, `k2`;
2. wmiprvse killed with the bench's own quiesce command (`taskkill /f /im "wmiprvse.exe"`);
3. `k3`, mem (it starts WMI), `k4`, mem, `k5`, procs, `k6`, cpu, `k7`, files, `k8`.

`k1 - k0` is the cost of a ctr read alone; every later difference is one read plus one ctr read.
icd0106's calibration (`../icd0106/pagereads.csv`) measured +24 hard page reads for the first wmic read
after the kill, and +0 for the next. After its DOOM 3 rounds the figures were +92 and +12.

**Every command goes through an allowlist** (`cswbox.ALLOWED`): exact strings, plus a read-only DOWNLOAD
under `C:\Games\CounterStrike16`. Nothing in cswbox can send a REGWRITE, REGDELETE, PROCKILL or REBOOT,
or write anywhere outside `C:\RETRO_AGENT\cr`.

## 4. The tools (host-built, never committed: `.gitignore` here ignores `*.exe`)

| tool | source md5 | exe (untracked, here) | exe md5 | bytes |
|---|---|---|---|---|
| `cpuloop.c` (v2) | 687ff1b7c7a37c2edd349f0317d1aa3c | `cpuloop_4041bdfa.exe` | 4041bdfa5351480137cea1c9773f4b00 | 50176 |
| `memtrim.c` (v1) | e3c2dff7f43e502db9778605def5ba40 | `memtrim_105d6cc0.exe` | 105d6cc01d56b956fe2efd440e62a1ae | 48128 |

The build line (`build.sh`; compiler i686-w64-mingw32-gcc (GCC) 13-win32):

    i686-w64-mingw32-gcc -O2 -march=pentium3 -mtune=pentium4 -Wall -Wextra -o <tool>.exe <tool>.c -s -Wl,--no-insert-timestamp

**The build is reproducible.**
- `bash build.sh` builds each tool twice and requires the same md5 both times.
- `--no-insert-timestamp` keeps the build time out of the PE header. The rebuild on 2026-12-23 gave
  4041bdfa and 105d6cc0 again.
- A compiler warning fails the build.

**`exechk.py` then checks the result:**
- PE32, i386, console, subsystem 4.0 (XP loads it);
- imports only from kernel32.dll and msvcrt.dll: 63 for cpuloop, 62 for memtrim. Each is imported by
  name and is present in XP SP3's export tables (`scripts/3dfx/3dfxctl/xp_exports`);
- a full disassembly (objdump 2.45.90) with **0 SSE2, 0 MMX/3DNow!, 0 AVX, 0 newer than K7** (BMI,
  LZCNT, POPCNT, SSE3 and later, …) and **0 SSE1**;
- 5 TZCNT, which are allowed: they are `F3 0F BC` in mingw's printf code, which a K7 runs as BSF;
- the tool's own version string.

If the exes are missing, `bash build.sh` rebuilds them byte for byte. Its scratch goes in `$TMPDIR`, or
in `.tmp/` here.

**cpuloop** (`cpuloop.c`, see its header) has two modes:
- **The loop** is a fixed workload: 100,000,000 steps of an integer LCG that feeds a serial x87
  multiply-add chain. Its time is set by instruction latency, not by memory.
  - It runs once at THREAD_PRIORITY_NORMAL, then once at THREAD_PRIORITY_TIME_CRITICAL, in a process set
    to NORMAL_PRIORITY_CLASS. It prints the class it found.
  - For each run it prints:
    - QPC wall time;
    - RDTSC cycles;
    - its own CPU time;
    - the system's idle, kernel and user time (GetSystemTimes);
    - DPC time, interrupt time and the interrupt count (NtQuerySystemInformation class 8);
    - TSC MHz.
  - The line also gives QueryPerformanceFrequency, a checksum, and `same=` (both runs computed the same
    result).
- **`ctr`** prints one read of XP's own counters, with no WMI.
  - Class 8 gives the CPU times.
  - Class 2 is NT 5.1's SYSTEM_PERFORMANCE_INFORMATION (0x138 bytes; its offsets are asserted at compile
    time). It gives:
    - available and committed pages;
    - faults by kind;
    - pages in, and page-read operations;
    - paging writes;
    - both pools, in pages and in allocation counts;
    - free system PTEs;
    - the resident system cache, paged pool, driver pages and code pages;
    - the cache manager's counters, I/O, context switches and system calls.
  - The read also prints GlobalMemoryStatusEx, so on the box `avail_pages * 4 = gms_avail_kb` checks the
    struct layout.
  - NtQuerySystemInformation, GetSystemTimes and GlobalMemoryStatusEx are all resolved through
    GetProcAddress, so none of them can stop the exe from loading.
- An iteration count outside 1,000,000..400,000,000, or any other argument, prints a usage line and
  exits 2.

**memtrim** (`memtrim.c`) calls EmptyWorkingSet once on every process it can open.
- EmptyWorkingSet comes from psapi through GetProcAddress. The fallback is
  SetProcessWorkingSetSize(h, -1, -1).
- It enables SeDebugPrivilege in its own token only.
- It refuses (exit 3) if any game image on games_gone.py's list is running.
- It skips `retro_agent.exe`, `csrss.exe` (the agent and the host of its console), System, Idle and
  itself.
- Clean pages go to the standby list and count as available at once. Modified pages count as available
  only after the modified page writer has written them.
- Nothing is freed by force and nothing is allocated. An allocate-and-touch would push a 255 MB box,
  with the agent on it, toward low memory, and would also evict the file cache, so two causes would
  move at once.
- The trim says nothing about the file cache: its pages are not part of any process's working set.

**Python tools:**
- `cswbox.py`: the box I/O, grown from a copy of `../icd0106/pagereads.py`;
- `cswsum.py`: the table;
- `exechk.py`: the exe check;
- `test_cswarm_recorder.py`: the end-to-end test of the step script.

`run_cswarm.sh` is the step itself.

### How it was tested (all on the host: no box, no share)

**The selftests.** `cswbox.py --selftest`, `cswsum.py --selftest` and `exechk.py --selftest` each pass,
plainly and under `../icd0106/checks/guard.py`. The guard stops any socket, child process or exec.
- **cswbox's test covers:**
  - every parser, including `cpuloop v2` and `ctr v2`;
  - each read set's order and rows;
  - the memory fallbacks;
  - the size bound on fetched files, and a folder that cannot be listed;
  - the calibration's order, with its ctr rows from k0 to k8;
  - the trim's order (mem, t0, trim, t1, mem) and its refusals;
  - stage and unstage, including a stage cut off by a cancel after the MKDIR was sent (unstage still
    removes the folder);
  - the allowlist.
- **cswsum's test** runs on synthetic sets: a whole set, a set in box state 0104, a partial set, an
  empty set, and a cell on the wrong ICD. It checks each section's numbers against values built into the
  set. These include:
  - `r(fps, the cell's hard page reads) = -1`;
  - the uptime column;
  - the qpf flag and the 0104 flag;
  - processes that started and ended inside a cell;
  - the trim's trend line.

**The plan check.** `cswsum.py --check-plan` reports OK, 28 cells (27 CS, 1 TSE). Its selftest proves
that it rejects a changed arm, a missing trim, and a TSE cell that sets the ICD's profiler.

**Wine.** `wine_test.sh cswarm-7` ran wine-8.0 in the docker image `retro-wine:bookworm`, with
`--network none` and `--rm`. It printed `WINE TEST OK`. The log, with its verdict at the end, is
`wine_test.log`.
- **cpuloop:**
  - the `v2` lines are present, `same=1`, and the checksum is the same on two runs;
  - class 8's kernel time matches GetSystemTimes within two clock ticks;
  - `avail_pages * 4` matches GlobalMemoryStatusEx within 4 MB on each process's first read;
  - `ctr` prints one line and runs no loop;
  - every bad argument prints usage and exits 2.
- **memtrim:**
  - list and trim exit 0, and trim skips itself;
  - while a fixture named `hl.exe` runs, trim and list both refuse (exit 3);
  - after the fixture ends, trim runs again.
- **What Wine cannot show.** Wine's EmptyWorkingSet changes no working set, and Wine leaves most class-2
  counts at 0. So this run tested the tools' logic and the struct sizes the kernel accepts, not XP's
  memory or XP's own numbers.

**The recorder test.** `test_cswarm_recorder.py` runs `run_cswarm.sh` itself, from a copy in a scratch
git repo.
- Every box tool is replaced by a recorder that answers with an exit status the scenario chooses.
- `cswsum.py` runs for real, under the guard.
- A round can be a real-Python fake shaped like v56k_aa_round: asyncio, a child bench, finally blocks.

It has nine scenarios, and all nine pass in about 20 s:
- **full**:
  - every step runs in the plan's order;
  - each round gets its arm's DLL, cfg 5 and its cells file;
  - each box step runs in its own session;
  - then the put-back and cswsum run, and the hold is released last.
- **SIGINT inside cs03**: the round's and the bench's finally blocks run before the put-back, and the
  exit status is 130.
- **stage fails**: the put-back still removes the tools.
- **hold refused**: nothing changes.
- **round fails**: the after-reads are taken, and the step stops.
- **round returns 3**: no after-reads are taken.
- **a game still up at the put-back**: the ICD is not touched, the run says so, and the hold is
  released.
- **state 0104**: 0.1.104 c8a1f86d goes back.
- **neither state**: the step refuses before it takes the hold.

**The planted faults.** Ten faults were planted in copies of the script, one at a time:
1. no unstage;
2. the arms swapped;
3. no after-reads;
4. no release;
5. the hold refusal ignored;
6. no setsid;
7. the wrong ICD put back;
8. no state.txt;
9. no break after a good restore;
10. on_signal not stopping the step.

The test caught nine. The tenth is equivalent to the original: `on_exit` stops the step as well, so the
box is put back the same way.

## 5. How to read the CPU loop (the throttle question)

The work is the same every time. If a run is slower, the CPU gave it fewer cycles per wall second. There
are three ways that happens, each with its own signature:
- **Another thread had the CPU (contention):**
  - the normal-priority wall time goes up;
  - the loop's own CPU time falls below its wall time;
  - other threads rise above 0 %;
  - the time-critical run, which no normal thread can pre-empt, stays near its usual time.
- **DPCs or interrupts took it (a driver):**
  - the wall time goes up at BOTH priorities;
  - the loop's own CPU time falls below its wall time, because XP charges DPC and interrupt time to no
    thread;
  - DPC plus interrupt time rises by about the difference.
- **The CPU itself ran slower (STPCLK throttling, or a clock change):**
  - the wall time goes up at BOTH priorities;
  - the loop's own CPU time stays about equal to its wall time;
  - nothing else is busy, and DPC plus interrupt time does not account for it.

The TSC cannot tell throttling apart on its own. Nobody knows whether a Stop Grant cycle on this board
stops the K7's TSC, slows it or leaves it running. So the MHz may drop or may stay put, and only the
third signature counts.

The wall time is QPC. It does not depend on the CPU clock only if QueryPerformanceFrequency is
**3579545** (the ACPI PM timer of XP's ACPI HAL). `cswsum.txt` reports the rate on every run and flags
any other value.

## 6. The put-back

However the step ends (its end path, a step that fails, or a signal), the box goes back as it was
found. This reuses icd0106's put-back:

1. The step's autodeploy hold is refreshed to 60 min.
2. `games_gone.py` runs. It waits, and sends WM_CLOSE only, never /f.
3. `restore_icd.py --icd <the found ICD> --want <md5> --local` puts back the system ICD, and every
   game-local `retrogl.dll` that differs from it.
   - The found ICD is 0.1.100 aa5b20e2 over 094g, or 0.1.104 c8a1f86d over 094i, as `box_state.py`
     read it at the start.
   - Steps 2 and 3 get up to 3 tries, 60 s apart.
   - If a game still holds the ICD, the ICD is not touched, and the step prints the two commands that
     put it back by hand.
4. If the stage has begun, `cswbox.py unstage` runs:
   - it DELETEs `cswarm_cpuloop.exe`, `cswarm_memtrim.exe` and `cswarm_tse.gstats`, if they are there;
   - a DIRLIST then shows them gone;
   - `C:\RETRO_AGENT\cr` is removed with a plain `rd` (never /s), and only if this step made it and it
     is empty.
5. `box_state.py` writes `box_state_after.txt`; in state 0104 it is run with
   `--glide 877684c2 --icd c8a1f86d`. `local_glides.py` writes `local_glides_after.txt`, which should
   show no glide3x.dll beside any game.
6. On the end path, `cswsum.py` writes `cswsum.txt` and `cswsum.csv`.
7. On every path, the hold is then released, by name only:
   `gatebox.py release --by "cswarm/run_cswarm.sh pid <pid>"`.

**Signals: INT, TERM, HUP, USR1, USR2 and ALRM.**
1. The running step gets SIGINT in its own process group. The round and the bench take it as a cancel
   and run their finally blocks.
2. The step waits up to 180 s, then sends a second SIGINT, then SIGTERM 60 s later.
3. Then it puts the box back. During the put-back, any signal is reported and ignored.

**Exit status.** 1 if a step did not finish or the box was not put back as found; 130, 143 and so on
after a signal.

**What the put-back does not undo:**
- what every cell does anyway (v56k_bench):
  - the GoldSrc Settings REGWRITE, and the cfg 5 `SSTH3_SLI_AA_CONFIGURATION` write to the Glide key,
    read back;
  - its quiesce;
  - CS rewriting its own `config.cfg` (each version is recorded in `reads/cfg/`);
- what every round does at its end (v56k_aa_round's disarm, step 6 of its header):
  - `Diag\SliAA = 0` and cfg 5 in both Glide keys, each read back;
  - the removal of any of our Glide's AA-filter values;
  - at cfg 5 these are the values the box already holds, and the round never arms `SliAA`;
- the reboot;
- the trim's emptied working sets, which refill by themselves.

**What this step's own code never does** (the reused round and bench do only what is listed above):
- writes a Glide or Diag value;
- runs AA;
- switches mode outside the bench;
- runs REGDELETE or PROCKILL;
- issues a bare REBOOT (the only reboot is v56k_aa_round's safe-reboot).

## 7. Time

The estimate is **about 45 min**, with a range of 40-55. The hold is 300 min and is refreshed before each
of the 35 steps. A step's worst case is one cell's timeout of 40 min.

| part | estimate | basis |
|---|---|---|
| the boot round | about 4.8 min | `../icd0106/round_cs_a1/all.log`: safe-reboot at 06:12:12, agent back at 06:14:28, preflight at 06:16:59 |
| 27 CS cells | about 21 min | 41-62 s each in round_cs_a1, b and a2: 41 s at about 131 fps; 47-62 s below 100 fps |
| the 28 rounds' own start and end | about 1.5 min | `round_cs_b/all.log`: the preflight took under a second, and the ring was saved in the same second as the last cell |
| the TSE cell | about 3.7 min | icd0106's `run_gate.log`: round_tse_a1 started at 07:03:33, and its first TSE cell finished at 07:07:14 |
| 56 read sets | about 6.5 min | 15-23 agent commands plus the CPU loop (about 1 s) each; icd0106's calibration read three wmic answers in 1-2 s |
| three ICD installs, the stage, the trim and calib | about 2 min | |
| the put-back | about 1.5 min | |

## 8. The dry run

    TMPDIR=<scratch> DRY_RUN=1 DRY_STATE=0100 DRY_OUT=<scratch>/dry0100 bash run_cswarm.sh > <scratch>/dry0100.log 2>&1
    TMPDIR=<scratch> DRY_RUN=1 DRY_STATE=0104 DRY_OUT=<scratch>/dry0104 bash run_cswarm.sh > <scratch>/dry0104.log 2>&1

The dry run never contacts the box. Without `DRY_OUT`, its scratch goes under `$TMPDIR`, or under `.tmp/`
here. It also exports `TMPDIR` as that folder to every child it starts. It does the following:
- plans every round through `v56k_aa_round.py --dry-run`, under the guard. The boot round must have 0
  timed cells. Each of the 28 cell rounds must have exactly 1 bench line, at `--configs 5`, writing into
  `round_<cell>/<cell>`.
- runs every selftest and the plan check under the guard, together with `games_gone.py --selftest`;
- runs `cswsum.py` on its own empty results;
- runs exechk on both exes;
- runs the recorder test;
- parses every reused tool;
- prints every box step instead of taking it.

**Result, 2026-12-23:** both states printed `DRY RUN OK`. The logs are kept here as `dryrun_0100.log`
and `dryrun_0104.log`; the scratch paths in them were the session's.
- Each log has 166 lines, and neither has a `!!!` line.
- All 29 round plans passed.
- The recorder test passed 9 of 9.

## 9. How to read `cswsum.txt`

**Making it.** `cswsum.txt` and `cswsum.csv` are written at the end of the step. To make them again from
whatever ran, including a run that stopped part way, use `python3 cswsum.py <this folder> [--csv FILE]`.

**Conventions.** Units are MB unless a column says otherwise. `b>a` means the last read before the cell,
then the first read after it.

**0. The observations, and what this run ran.**
- The three observations, each with its ICD, Glide, lane, numbers and source.
- THIS RUN:
  - the ICDs on its rows;
  - its Glide, taken from the bench rows, or from `state.txt` before any row exists;
  - a `!!!` line whenever this run's Glide is not observations 1 and 2's d2c099dc, for example in box
    state 0104.
- A reminder that observation 3 ran another lane, and that B runs x4 here against 8 there.

**1. One row per cell**, in plan order. The columns:
- the ICD and the Glide;
- fps, frames and seconds;
- `up`: the box's uptime, in minutes, before the cell;
- `avail`, `cache` and both pools, `b>a`, from wmic. The AFTER read comes after WMI's own start, so it is
  a few MB low.
- `hard rd` and `dpc+in`: the cell's hard page reads, and its DPC plus interrupt ms, from XP's counters;
- the CPU loop `b>a`: normal wall ms, time-critical wall ms, own CPU ms, and MHz;
- `cfg` and `reg`: whether `config.cfg` or the Valve key changed across the cell.

**2. The wmic deltas.** Every memory counter, as `after.mem - before.mem2`. These include the AFTER set's
cold WMI start, so read the hard page reads in 2b instead.

**2b. The cell from XP's own counters, with no WMI.** The interval runs from the BEFORE set's `ctr` to
the AFTER set's `cpu0`. The columns:
- wall, busy and idle seconds;
- DPC ms, interrupt ms, and the number of interrupts;
- context switches and system calls;
- hard page reads, and pages read in;
- faults: all, transition and demand-zero;
- pages written out;
- available memory, the resident system cache and both pools, `b>a`.

This is the section that answers the memory and file-cache questions.

**3. Processes, per cell:**
- the five largest working sets after the cell;
- the CPU seconds each process took between the two process lists;
- the processes that **started** inside that interval, with all their CPU time;
- the processes that **ended** inside it.

`wmiprvse.exe` appears in every cell: the bench's quiesce kills it, and the AFTER set starts it again.
`hl.exe` is in neither list.

**4. OBSERVATIONS** (numbers only). Section 4 reports:
- for each block:
  - the fps;
  - the first run as a % of the block's fastest;
  - the uptimes, with r(fps, uptime) within the block;
- Pearson r of fps against each reading, with n;
- the pools' growth from the first read to the last, from wmic and again from XP's counters, with free
  PTEs and the system cache;
- the CPU loop before slow cells (below 80 % of the fastest) against fast ones (95 % or more): the wall
  time at both priorities, own CPU time, DPC plus interrupt, and other threads;
- the range of every CPU-loop read;
- the QueryPerformanceFrequency line;
- the trim:
  - its own numbers;
  - wmic and XP's counters across it: available memory, modified pages written, the system cache;
  - the runs before and after it, with their per-run trends and the no-control caveat;
- each swap, and the runs on either side of TSE, reported the same way;
- TSE's own effect on the cache, and its page reads;
- every `config.cfg` version, and every other changed file;
- other processes' CPU time, and the processes that started;
- the ICD check and the list of Glides;
- what each read costs (calib, k0 to k8);
- each read set's own hard page reads (`ctr - cpu1`), BEFORE sets against AFTER sets, and the first set
  after the boot.

**MISSING.** Every gap, per cell: a bench row, a memory read, a CPU loop, the file reads, or the counters.

**The raw data:**
- `reads/`: the mem, sys, cpu, ctr, procs, files and trim csv files; `stage.json`; `cfg/`;
- `round_<cell>/`: the bench row, round.json and the ring;
- `steps.csv`: the timeline;
- `state.txt`: the box state found;
- `box_state_*.txt` and `local_glides_*.txt`: the box before and after.

## 10. Deviations from the brief, with reasons

1. **The boot is a round that runs no cell** (`--only boot0`). It is the only round without
   `--no-reboot`. cs01_warm needs its BEFORE set after the reboot, and no read can run inside a
   v56k_aa_round invocation.
2. **A process list before AND after each cell.** The CPU time each process took across a cell is a
   difference of two lists.
3. **More reads than the brief asked for:**
   - five more memory counters, from the same wmic call;
   - a SYSINFO;
   - XP's own counters through `cpuloop.exe ctr`: three reads per set, with no WMI. Without them, the
     cell's hard-fault and CPU numbers would carry a cold WMI start in every cell.
4. **The TSE cell sets `FX_GLIDE_STATS`**, only to get the 60 s close wait (section 3).
5. **memtrim adds PROCESS_VM_READ** where it can, so that it can report working sets. It also enables
   SeDebugPrivilege in its own token, and skips retro_agent.exe and csrss.exe.
6. **cswbox's trim also refuses on WINLIST**, and on a list it cannot read.
7. **cpuloop sets NORMAL_PRIORITY_CLASS**, because a child of the agent may inherit a lower class. It
   prints the class it found.
8. **One calibration, at the end**, with ctr reads between the reads. It uses the bench's own
   `taskkill /f /im "wmiprvse.exe"`, the only /f kill in this step. wmiprvse is not a game, and the bench
   sends the same command before every cell.
9. **`C:\RETRO_AGENT\cr`** is made only if it is absent. It is removed only if this step made it and it
   is empty. The tools are deleted by their exact names.
10. **`--no-shots`** on every round, because no picture is needed.
11. **The build line adds `-Wall -Wextra -s -Wl,--no-insert-timestamp`**: warnings fail the build, the
    symbols are stripped, and the md5 is reproducible.
12. **`plan.txt` is the single source of the sequence**, both for the step and for the table. It is
    checked against the brief before the step runs.
13. **The rings are kept as `ring_cfg5.txt.xz`**, as icd0106 keeps them.
14. **No after-reads after a round that returns 3 or 6** (the agent is not answering). Otherwise a
    failed read never stops the step, and neither does a refused trim. Any other failed step stops the
    run, and the box is put back.
15. **`restore_icd.py --local` in the put-back**, as in icd0106. In a known state it changes nothing.

## 11. Risks to the box

- **One reboot**, through v56k_aa_round's safe-reboot.py. It arms the PXE hold and refuses on an
  unactivated box. A box that does not come back needs a person.
- **Three system-ICD writes** (A, B, A), plus the put-back. A game that keeps the DLL open stops them
  (section 6).
- **What every cell and round does anyway** (nothing new here; icd0106 ran the same rounds):
  - the bench's cfg 5 and GoldSrc Settings writes, and its quiesce;
  - the round's preflight reads of the Diag values;
  - the round's end-of-round disarm (`SliAA = 0`, cfg 5 in both Glide keys, AA-filter values
    removed).
- **WMI** starts in every AFTER set. That costs CPU and about 24 hard page reads, and `calib` measures it.
- **The trim** empties the working sets of every process except games, the agent and csrss. Modified
  pages go to the pagefile, and services and explorer soft-fault their pages back. Expect a few seconds
  of sluggishness. The trim cannot run while a game is running.
- **cpuloop at TIME_CRITICAL** takes about 0.5 s per read set (`cpuloop.c`'s estimate: 100,000,000 steps
  at about 10 cycles a step on the 2.0 GHz Athlon XP). During that time the box's normal threads wait,
  the agent's included. DPCs and real-time threads still run.
- **TSE's close.** If TSE does not exit within 60 s, the bench ends it by force, which skips Glide's
  unmap.
- **`C:\RETRO_AGENT\cr` is shared** with other gates. This step touches only its own three names there.
- **A frozen box** (a board wedge or an OS hang) needs a person. The EXIT trap cannot put back a box that
  does not answer.

## 12. Files

**The step's own files:**
- `run_cswarm.sh` (the step), `plan.txt`, `cells_cs.json`, `cells_tse.json`;
- `cswbox.py`, `cswsum.py`, `exechk.py`, `test_cswarm_recorder.py`;
- `build.sh`, `cpuloop.c`, `memtrim.c`, and `wine_sleeper.c` (the Wine fixture, never staged);
- `wine_test.sh`, `wine_test.log`, `dryrun_0100.log`, `dryrun_0104.log`, `.gitignore`, `MD5SUMS`;
- untracked: `cpuloop_4041bdfa.exe` and `memtrim_105d6cc0.exe`.

**Files the step reuses by path and never changes:**
- `scripts/benchmarks/v56k_aa_round.py` (and `v56k_bench.py` through it);
- `scripts/fleet/deployhold.py`, through `../../perf_1221/icd0105/gatebox.py hold|release --by`;
- `../icd0106/checks/guard.py` and `../icd0106/games_gone.py`;
- `../../perf_1219/lsplit/restore_icd.py`;
- `../../perf_1220/trilist/gate/box_state.py`;
- `../../perf_1221/glide094i/local_glides.py`.

`MD5SUMS` covers the text files here; check them with `md5sum -c MD5SUMS`.
