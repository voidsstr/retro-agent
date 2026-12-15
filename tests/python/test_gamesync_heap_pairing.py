"""GAMESYNC must free a buffer on the heap it came from (agent 1.103.1).

THE DEFECT (.186, Windows 7 Pro SP1 x64, 2026-12-15)
-----------------------------------------------------
Agent 1.103.0 added a DirectX prerequisite step, ``gs_directx_prereq()``, that
runs after every title's files are copied. It reads the title's requires.json
through ``gs_gate_requires()`` -> ``gs_slurp()``, which allocates with
``HeapAlloc(GetProcessHeap(), ...)``, and then released it with the C runtime's
``free()``. msvcrt's free() hands the block to msvcrt's OWN heap - a different
heap - so ntdll was asked to free a block that heap never owned.

* On Windows 7 and later (NT 6.x: the low-fragmentation heap and per-heap encoded
  block headers) that faults inside ntdll. .186's agent died with
  ``UNHANDLED EXCEPTION code=0xc0000005 addr=77703B48`` at 13:13:37 and again,
  in a fresh process after a reboot, at ``addr=77D73B48`` - same low 16 bits,
  same instruction in a DLL that ASLR moved - each time right after GAMESYNC
  finished Quake1, the first title in _priority.txt and one that ships a
  requires.json. Autodeploy then sat polling the dead agent for up to 2 h,
  holding up every other box's deployment.
* On XP (NT 5.1 heap: no LFH by default, no header encoding) the same wrong-heap
  free is silently tolerated - .124 synced fine on 1.103.0 - which is how it
  shipped.

The same bug sat at the redist.txt read a few lines further down.

THE FIX: both buffers are released with ``HeapFree(GetProcessHeap(), 0, ...)``,
like every other gs_slurp() caller. gamesync.c allocates ONLY from the process
heap, so this file pins that it never calls the CRT allocator at all - one
stray free() is enough to kill every Windows 7+ box's agent.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GAMESYNC = REPO / "agent" / "src" / "gamesync.c"

CRT_ALLOC = ("free", "malloc", "calloc", "realloc", "strdup", "_strdup")


def _code() -> str:
    """gamesync.c with comments and string literals blanked."""
    src = GAMESYNC.read_text(errors="replace")
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    src = re.sub(r"//[^\n]*", " ", src)
    return re.sub(r'"(?:\\.|[^"\\\n])*"', '""', src)


def _function(name: str) -> str:
    code = _code()
    m = re.search(r"(?m)^static\s+[^\n;]*\b%s\s*\(" % re.escape(name), code)
    assert m, "%s() not found in gamesync.c" % name
    depth, i, started = 0, code.index("{", m.end()), False
    for j in range(i, len(code)):
        if code[j] == "{":
            depth += 1
            started = True
        elif code[j] == "}":
            depth -= 1
            if started and depth == 0:
                return code[m.start():j + 1]
    raise AssertionError("unbalanced braces in %s()" % name)


def test_gamesync_never_calls_the_crt_allocator():
    code = _code()
    found = {fn: len(re.findall(r"(?<![A-Za-z0-9_])%s\s*\(" % fn, code)) for fn in CRT_ALLOC}
    bad = {fn: n for fn, n in found.items() if n}
    assert not bad, (
        "gamesync.c allocates only with HeapAlloc(GetProcessHeap()) - a CRT call here "
        "pairs one heap's block with the other heap's free, which kills the agent on "
        "Windows 7+ (.186, agent 1.103.0): %r" % bad)


def test_gs_slurp_allocates_from_the_process_heap():
    body = _function("gs_slurp")
    assert re.search(r"HeapAlloc\s*\(\s*GetProcessHeap\s*\(\s*\)", body), (
        "gs_slurp() must allocate from the process heap - every caller frees with HeapFree")


def test_directx_prereq_frees_on_the_process_heap():
    body = _function("gs_directx_prereq")
    for var in ("req", "txt"):
        assert re.search(r"HeapFree\s*\(\s*GetProcessHeap\s*\(\s*\)\s*,\s*0\s*,\s*%s\s*\)" % var, body), (
            "gs_directx_prereq() must release %s (from gs_slurp) with HeapFree(GetProcessHeap(), 0, %s)"
            % (var, var))
