"""Mutation check of tests/python/test_h5_glide_fifostat.py (clean-room lane, perf_1222/glide094l_fifostat).

Each mutant is a wrong version of the fork branch retro3dfx-094l-fifostat, written as a commit in a
TEMPORARY clone (git clone --shared: the real clone is only read), never checked out: the file is
hashed into the temporary clone's object store and a commit is made with plumbing. The test is
then run against that commit (H5FS_GLIDE_CLONE / H5FS_GLIDE_REF) and must fail. Two more mutants
stage a wrong DLL in a temporary evidence folder (H5FS_EVIDENCE). Host only; nothing is pushed.

    python3 checks/mut_fork.py     (output: checks/mut_fork.txt)
"""
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]   # checks/ -> glide094l_fifostat -> perf_1222 -> evidence -> vcr-kmd -> voodoo-cleanroom -> repo
TEST = ROOT / "tests/python/test_h5_glide_fifostat.py"
HERE = Path(__file__).resolve().parents[1]
S = "glide3x/h5/glide3/src/"
M = "[retro3dfx FIFOSTAT]"

spec = importlib.util.spec_from_file_location("fifostat_test", TEST)
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
if T.CLONE is None:
    sys.exit("no clone with the branch: nothing to mutate")

# (name, file, old, new) - old must occur exactly once in the branch's file; or (name, file, [(old,
# new), ...], None): several edits of one file, each old found exactly once, made in order
MUTS = [
    ("an added line not marked", "gsst.c", "_grFifoStatOpen(gc); /* [retro3dfx FIFOSTAT] FX_GLIDE_FIFOSTAT",
     "_grFifoStatOpen(gc); /* FX_GLIDE_FIFOSTAT"),
    ("a 3dfx line changed", "glfb.c", "  return _grLfbLock(_type, buffer, writeMode, origin, pixelPipeline, info);\n#undef",
     "  return  _grLfbLock(_type, buffer, writeMode, origin, pixelPipeline, info);\n#undef"),
    ("another file touched", "gdraw.c", "#include <3dfx.h>", "#include <3dfx.h> /* [retro3dfx FIFOSTAT] */\n#include <3dfx.h>"),
    ("the header drifts from the pin", "h5fifostat.h", "/* GR_CHECK_SIZEs with no session open */",
     "/* GR_CHECK_SIZEs, no session open */"),
    ("start tested outside the fence branch", "fxcmd.h",
     "  if (fsFenceDist >= _GlideRoot.environment.fenceLimit) { /* [retro3dfx FIFOSTAT] the original test */ \\\n    if (H5FS_ON()) /* [retro3dfx FIFOSTAT] */ \\",
     "  if (H5FS_ON() || fsFenceDist >= _GlideRoot.environment.fenceLimit) { /* [retro3dfx FIFOSTAT] the original test */ \\\n    if (H5FS_ON()) /* [retro3dfx FIFOSTAT] */ \\"),
    ("end test not hinted", "fxcmd.h", "do { if (H5FS_ON()) _grFifoStatEnd(gc); } while (0)",
     "do { if (_grFifoStatOn) _grFifoStatEnd(gc); } while (0)"),
    ("GR_END keeps a check", "fxglide.h", "#define GR_END()        {GR_TRACE_EXIT(myName);} /* [retro3dfx FIFOSTAT]",
     "#define GR_END()        {GR_CHECK_SIZE(); GR_TRACE_EXIT(myName);} /* [retro3dfx FIFOSTAT]"),
    ("ON not hinted", "fxglide.h", "#define H5FS_ON() __builtin_expect(_grFifoStatOn != 0, 0)",
     "#define H5FS_ON() (_grFifoStatOn != 0)"),
    ("debug build traced", "fifostat.c", "          0, 0);\n  return 0;\n#endif", "          0, 0);\n#endif"),
    ("a second writer of ON", "gglide.c", "  GDBG_INFO_MORE(gc->myLevel,\"(%d)\\n\",swapInterval);\n#if GLIDE_FIFOSTAT",
     "  GDBG_INFO_MORE(gc->myLevel,\"(%d)\\n\",swapInterval);\n  _grFifoStatOn = 0; /* [retro3dfx FIFOSTAT] */\n#if GLIDE_FIFOSTAT"),
    ("on before the fence limit", "fifostat.c",
     "  _GlideRoot.environment.fenceLimit = (FxI32) 0x80000000;\n  _grFifoStatGC = gc;\n  _grFifoStatOn = 1;\n",
     "  _grFifoStatGC = gc;\n  _grFifoStatOn = 1;\n  _GlideRoot.environment.fenceLimit = (FxI32) 0x80000000;\n"),
    ("pause restores the limit first", "fifostat.c",
     "  _grFifoStatOn = 0;\n  _grFifoStatGC = NULL;\n  _GlideRoot.environment.fenceLimit = fsgFence;\n",
     "  _GlideRoot.environment.fenceLimit = fsgFence;\n  _grFifoStatOn = 0;\n  _grFifoStatGC = NULL;\n"),
    ("a windowed context traced", "fifostat.c", "if (!gc || gc->windowed || !fsgEnabled())", "if (!gc || !fsgEnabled())"),
    ("the registry fallback", "fifostat.c", 'h5fs_env_path(getenv("FX_GLIDE_FIFOSTAT")', 'h5fs_env_path(GETENV("FX_GLIDE_FIFOSTAT")'),
    ("a direct WriteFile", "fifostat.c", "  if (!fsgWrite((HANDLE) ctx, p, (DWORD) n, &done, NULL))",
     "  if (!WriteFile((HANDLE) ctx, p, (DWORD) n, &done, NULL))"),
    ("MakeRoom not counted", "fifo.c", "  _grFifoStatMr++; /* [retro3dfx FIFOSTAT]", "  /* [retro3dfx FIFOSTAT]"),
    ("the poll loop timed always", "fifo.c", "if ((roomToReadPtr < blockSize) && H5FS_GC(gc)) {", "if (H5FS_GC(gc)) {"),
    ("the wrap without its jump packet", "fifo.c", "gc->cmdTransportInfo.autoBump ? (FxU32) sizeof(FxU32) : 0);",
     "0);"),
    ("the throttle not timed", "gglide.c",
     "      fsRead = _grFifoStatTsc() - fsT0; /* [retro3dfx FIFOSTAT] from the swap's entry, as its record's t */",
     "      fsRead = 0; /* [retro3dfx FIFOSTAT] from the swap's entry, as its record's t */"),
    # the review (094l): the swap's read end timed from the loop's start (914cb72's fsP0), not the entry
    ("the read end timed from the loop's start (the reviewed fsP0)", "gglide.c", [
        ("    while(_grBufferNumPending() > _GlideRoot.environment.swapPendingCount)",
         "    const h5fs_u64 fsP0 = fsT0 ? _grFifoStatTsc() : 0; /* [retro3dfx FIFOSTAT] */\n"
         "    while(_grBufferNumPending() > _GlideRoot.environment.swapPendingCount)"),
        ("      fsRead = _grFifoStatTsc() - fsT0; /*", "      fsRead = _grFifoStatTsc() - fsP0; /*")], None),
    ("the read end taken before the loop", "gglide.c", [
        ("    while(_grBufferNumPending() > _GlideRoot.environment.swapPendingCount)",
         "    if (fsT0) fsRead = _grFifoStatTsc() - fsT0; /* [retro3dfx FIFOSTAT] */\n"
         "    while(_grBufferNumPending() > _GlideRoot.environment.swapPendingCount)"),
        ("    if (fsT0) /* [retro3dfx FIFOSTAT] the loop always reads the card (_grBufferNumPending): the posted writes are out */\n"
         "      fsRead = _grFifoStatTsc() - fsT0; /* [retro3dfx FIFOSTAT] from the swap's entry, as its record's t */\n", "")], None),
    ("the swap record carries no read end", "fifostat.c", "h5fs_ev_end(s, H5FS_T_SWAP, t0, now, h5fs_sat32(readEnd));",
     "h5fs_ev_end(s, H5FS_T_SWAP, t0, now, 0);"),
    # the review (094l): a rewrite of the whole file after the window's copy could tear it
    ("close rewrites a saved window copy", "fifostat.c", "  if (!reopen && !fsgWindowSaved)\n", "  if (!reopen)\n"),
    ("detach rewrites a saved window copy", "fifostat.c", "  if (!fsgWindowSaved && (fsgDirty || fsgMeta.writes == 0))\n",
     "  if (fsgDirty || fsgMeta.writes == 0)\n"),
    ("saved on any write", "fifostat.c", "  if (why == H5FS_H_AT_WINDOW && fsgLive.window_done)\n    fsgWindowSaved = 1;",
     "  if (1)\n    fsgWindowSaved = 1;"),
    ("saved before the end is set and flushed", "fifostat.c", [
        ("  if (fsgEof && !fsgEof(fsgFile)) {",
         "  if (why == H5FS_H_AT_WINDOW && fsgLive.window_done)\n    fsgWindowSaved = 1;\n  if (fsgEof && !fsgEof(fsgFile)) {"),
        ("  if (why == H5FS_H_AT_WINDOW && fsgLive.window_done)\n    fsgWindowSaved = 1;                 /*",
         "  /*")], None),
    ("the flush's failure ignored", "fifostat.c",
     "  if (!FlushFileBuffers(fsgFile)) {\n    fsgFail(\"the trace could not be flushed - IT MAY BE INCOMPLETE\", GetLastError(), processExit);\n    return;\n  }\n",
     "  FlushFileBuffers(fsgFile);\n"),
    ("the end-of-file failure ignored", "fifostat.c",
     "  if (fsgEof && !fsgEof(fsgFile)) {\n    fsgFail(\"the trace's end could not be set - IT MAY BE TORN\", GetLastError(), processExit);\n    return;\n  }\n",
     "  if (fsgEof)\n    fsgEof(fsgFile);\n"),
    ("a second writer of the saved flag", "fifostat.c", "  if (!reopen && !fsgWindowSaved)\n",
     "  fsgWindowSaved = 0; /* [retro3dfx FIFOSTAT] */\n  if (!reopen && !fsgWindowSaved)\n"),
    ("the build still v1", "fifostat.c", '#define FSG_BUILD    "retro3dfx-094l-fifostat h5 glide3x " FSG_TRISETUP " v2"',
     '#define FSG_BUILD    "retro3dfx-094l-fifostat h5 glide3x " FSG_TRISETUP " v1"'),
    ("the frame ends before the swap packet", "gglide.c",
     "  if (!gc->cmdTransportInfo.autoBump)\n    GR_BUMP_N_GRIND;\n\n#if GLIDE_FIFOSTAT /* [retro3dfx FIFOSTAT] */\n"
     "  if (fsT0) /* [retro3dfx FIFOSTAT] the frame ends here (the early file write, once, when the window ends) */\n"
     "    _grFifoStatSwapEnd(gc, fsT0, fsRead); /* [retro3dfx FIFOSTAT] */\n",
     "#if GLIDE_FIFOSTAT /* [retro3dfx FIFOSTAT] */\n  if (fsT0) /* [retro3dfx FIFOSTAT] */\n"
     "    _grFifoStatSwapEnd(gc, fsT0, fsRead); /* [retro3dfx FIFOSTAT] */\n#endif /* [retro3dfx FIFOSTAT] */\n"
     "  if (!gc->cmdTransportInfo.autoBump)\n    GR_BUMP_N_GRIND;\n\n#if GLIDE_FIFOSTAT /* [retro3dfx FIFOSTAT] */\n"),
    ("grSstStatus not timed", "gsst.c", "    _grFifoStatEvEnd(H5FS_T_STATUS, fsT0, status); /* [retro3dfx FIFOSTAT] */",
     "    ; /* [retro3dfx FIFOSTAT] */"),
    ("the lock type not recorded", "glfb.c",
     "_grFifoStatEvEnd(H5FS_T_LFBLOCK, fsT0, ((FxU32) _type & 0xFFu) |", "_grFifoStatEvEnd(H5FS_T_LFBLOCK, fsT0,"),
    ("the pending read not timed", "diget.c", "_grFifoStatEvEnd(H5FS_T_PENDING, fsT0, (FxU32) *params);",
     "_grFifoStatEvEnd(H5FS_T_PENDING, fsT0, 0);"),
    ("detach after the shutdown", "gpci.c",
     "    _grFifoStatDetach(lpReserved != NULL); /* [retro3dfx FIFOSTAT]",
     "    grGlideShutdown(); /* [retro3dfx FIFOSTAT]\n    _grFifoStatDetach(lpReserved != NULL); /* [retro3dfx FIFOSTAT]"),
    ("close hook after setThreadValue", "gsst.c",
     "  _grFifoStatClose(gc, 0); /* [retro3dfx FIFOSTAT]", "  setThreadValue((unsigned long)gc); _grFifoStatClose(gc, 0); /* [retro3dfx FIFOSTAT]"),
    ("the open hook before the overlay's", "gsst.c",
     "    if (_grOsdMode) _grOsdOpen(gc); /* [retro3dfx OSD] */\n#if GLIDE_FIFOSTAT /* [retro3dfx FIFOSTAT] */\n    _grFifoStatOpen(gc);",
     "#if GLIDE_FIFOSTAT /* [retro3dfx FIFOSTAT] */\n    _grFifoStatOpen(gc); /* [retro3dfx FIFOSTAT] */\n    if (_grOsdMode) _grOsdOpen(gc); /* [retro3dfx OSD] */\n#if GLIDE_FIFOSTAT /* [retro3dfx FIFOSTAT] */\n    (void) 0;"),
    ("the build renamed", "fifostat.c", '"retro3dfx-094l-fifostat h5 glide3x "', '"retro3dfx-094l h5 glide3x "'),
    ("another fence-limit writer", "gglide.c", "  GDBG_INFO_MORE(gc->myLevel,\"(%d)\\n\",swapInterval);\n#if GLIDE_FIFOSTAT",
     "  GDBG_INFO_MORE(gc->myLevel,\"(%d)\\n\",swapInterval);\n  _GlideRoot.environment.fenceLimit = 0x10000; /* [retro3dfx FIFOSTAT] */\n#if GLIDE_FIFOSTAT"),
]


def git(*a, cwd, inp=None, env=None):
    r = subprocess.run(["git", *a], cwd=cwd, input=inp, capture_output=True, env=env, check=True)
    return r.stdout.decode().strip()


def run_test(env_extra, k=None):
    env = dict(os.environ, **env_extra)
    cmd = [sys.executable, "-m", "pytest", str(TEST), "-p", "no:cacheprovider", "-q", "-x"]
    if k:
        cmd += ["-k", k]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=900)
    failed = [l for l in r.stdout.splitlines() if l.startswith(("FAILED", "ERROR"))]
    return r.returncode, failed, r.stdout


tmp = Path(tempfile.mkdtemp(prefix="h5fs_mutfork_"))
ok = True
try:
    clone = tmp / "clone"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(T.CLONE), str(clone)], check=True)
    head = git("rev-parse", T.BRANCH + "^{commit}", cwd=T.CLONE)
    for name, f, old, new in MUTS:
        rel = S + f
        raw = subprocess.run(["git", "show", f"{head}:{rel}"], cwd=clone, capture_output=True).stdout.decode("latin-1")
        edits = old if isinstance(old, list) else [(old, new)]
        bad = [o for o, _ in edits if raw.count(o) != 1]
        if bad:
            print(f"SETUP {name}: pattern found {raw.count(bad[0])} times in {f}")
            ok = False
            continue
        for o, n in edits:
            assert raw.count(o) == 1, (name, o)
            raw = raw.replace(o, n)
        blob = git("hash-object", "-w", "--stdin", cwd=clone, inp=raw.encode("latin-1"))
        idx = tmp / "index"
        env = dict(os.environ, GIT_INDEX_FILE=str(idx))
        git("read-tree", head, cwd=clone, env=env)
        mode = git("ls-tree", head, rel, cwd=clone).split()[0]
        git("update-index", "--cacheinfo", f"{mode},{blob},{rel}", cwd=clone, env=env)
        tree = git("write-tree", cwd=clone, env=env)
        commit = git("-c", "user.name=mut", "-c", "user.email=mut@localhost", "commit-tree", tree, "-p", head,
                     "-m", "mutant", cwd=clone)
        rc, failed, out = run_test({"H5FS_GLIDE_CLONE": str(clone), "H5FS_GLIDE_REF": commit},
                                   k="not built_dll")
        if rc != 0 and failed:
            print(f"KILLED {name}: {failed[0].split('::')[-1][:80]}")
        else:
            print(f"SURVIVED {name}")
            ok = False
    # the built-DLL test: a DLL whose md5 is not its name's, and the 094i DLL wearing a 094l name
    real = sorted(T.EV.glob("glide3x_h5_094l_fifostat_c_*.dll"))
    if not real or not T.REF_DLL.exists():
        print("SETUP the built-DLL mutants: no staged DLL or reference")
        ok = False
    else:
        good = real[0].read_bytes()

        def patched(old, new):
            # the real DLL with one same-length byte string changed, named by ITS md5 (the name check passes)
            assert len(old) == len(new) and good.count(old) == 1, old
            b = good.replace(old, new)
            return b, hashlib.md5(b).hexdigest()[:8]
        v1, v1tag = patched(b" c-trisetup v2\0", b" c-trisetup v1\0")
        imp, imptag = patched(b"RegCloseKey\0", b"RegCloseKez\0")
        for name, src, tag in (("a DLL whose md5 is not in its name", good, "00000000"),
                               ("the 094i DLL staged as 094l", T.REF_DLL.read_bytes(), "877684c2"),
                               ("a v1 DLL (its swap timed from the loop) under its own md5", v1, v1tag),
                               ("a DLL importing a name 094i does not", imp, imptag)):
            ev = tmp / "ev"
            shutil.rmtree(ev, ignore_errors=True)
            (ev / "checks").mkdir(parents=True)
            shutil.copy(T.EV / "checks" / "offcost.py", ev / "checks" / "offcost.py")
            (ev / f"glide3x_h5_094l_fifostat_c_{tag}.dll").write_bytes(src)
            rc, failed, out = run_test({"H5FS_EVIDENCE": str(ev)}, k="built_dll")
            if rc != 0 and failed:
                print(f"KILLED {name}: {failed[0].split('::')[-1][:80]}")
            else:
                print(f"SURVIVED {name}")
                ok = False
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("ALL MUTANTS KILLED" if ok else "SOME MUTANTS SURVIVED")
