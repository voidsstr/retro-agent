#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""audit.py - checks of a built mglx.dll (plan section 5.2). MIT licence: see README.md.

  audit.py --dll out/mglx.dll --full out/mglx.dll.full [--version "mglx 0.1.N"] [--json]

Fails (exit 1) unless all of these hold:
  exports   exactly exports.txt's 368 numbered rows: the same names at the same ordinals,
            ordinal base 1, the internal name OPENGL32.dll, no forwarders; each export is
            the function exports.txt decorates (_name@pop, at the export's address)
  imports   only KERNEL32.dll and USER32.dll names on our list, and glide2x.dll names in
            glide2x.def, each also in 3dfx's stock glide2x (v2/tools/g2shot/exports.txt);
            nothing by ordinal; every allowed Win32 name in the Windows 95 API set
  runtime   no TLS, no C runtime (msvcrt), no ___chkstk_ms/__alloca/emutls
  cpu       no instruction a Pentium P54C lacks in the shipped DLL: cmov, fcmov, fcomi,
            fucomi, MMX, SSE, the multi-byte NOP, sysenter, ud2 and the rest of the list
  x87       in the hot files (vtx.c xform.c emit_api.c emit_pkt.c emit_x87.S emit_x87u.S) no fldcw or
            fnstcw inside a loop, and at most one save-and-restore pair per function
  version   the RT_VERSION product version, and the ASCII string the log's first line
            starts with, are both --version (when given)
  pe        image base 0x6C800000, subsystem version 4.x (Windows 98 loads it)

The parsers and the x87 analyzer are plain functions so that
tests/python/test_minigl_build.py can feed them synthetic objdump output.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_CR = HERE.parent                      # voodoo-cleanroom/
G2SHOT = REPO_CR / "voodoo2" / "tools" / "g2shot" / "exports.txt"

IMAGE_BASE = 0x6C800000

ALLOWED = {
    "KERNEL32.DLL": {
        "DisableThreadLibraryCalls", "GetEnvironmentVariableA", "GetModuleHandleA",
        "GetModuleFileNameA", "GetProcAddress", "LoadLibraryA", "CreateFileA", "WriteFile",
        "SetFilePointer", "FlushFileBuffers", "CloseHandle", "GetProcessHeap", "HeapAlloc",
        "HeapFree", "GetTickCount", "ExitProcess", "QueryPerformanceCounter",
        "QueryPerformanceFrequency",
    },
    "USER32.DLL": {
        "WindowFromDC", "GetClientRect", "GetWindowLongA", "SetWindowLongA", "CallWindowProcA",
        "wsprintfA",
    },
}

# Exported by Windows 95's own KERNEL32.DLL and USER32.DLL (the Win32 API as Windows 95
# shipped it). A name added to ALLOWED must be in here too, and it may only be added after
# it is seen in a binary that runs on .243 (tests/python/test_minigl_build.py checks that).
WIN95_API = {
    "KERNEL32.DLL": {
        "CloseHandle", "CreateFileA", "DisableThreadLibraryCalls", "ExitProcess",
        "FlushFileBuffers", "FreeLibrary", "GetEnvironmentVariableA", "GetLastError",
        "GetModuleFileNameA", "GetModuleHandleA", "GetProcAddress", "GetProcessHeap",
        "GetTickCount", "HeapAlloc", "HeapFree", "LoadLibraryA", "QueryPerformanceCounter",
        "QueryPerformanceFrequency", "SetFilePointer", "Sleep", "WriteFile",
    },
    "USER32.DLL": {
        "CallWindowProcA", "GetClientRect", "GetWindowLongA", "SetWindowLongA", "WindowFromDC",
        "wsprintfA",
    },
}

# every instruction a P54C (Pentium, no MMX) lacks, as objdump prints it: the lists of
# voodoo2/build-v2.sh and v2/tools/g2shot, plus the multi-byte NOP (0F 1F, P6 and later)
CPU_MNEM = re.compile(
    r"^(cmov\w*|fcmov\w*|fcomip?|fucomip?|emms|femms|pswapd|movq|movd|movnt\w*|pminsw|"
    r"xorps|xorpd|sysenter|sysexit|syscall|rdpmc|ud2|ud1|nop[lw]|prefetch\w*|[slm]fence|"
    r"clflush\w*|fxsave|fxrstor|ldmxcsr|stmxcsr|fisttp\w*|popcnt|lzcnt|tzcnt|movbe|crc32\w*|"
    r"endbr32|endbr64|rdrand|rdseed|cmpxchg16b)$")
CPU_REG = re.compile(r"%(xmm|ymm|zmm|mm)\d")

X87_CW = ("fldcw", "fnstcw", "fstcw")
HOT_FILES = ("vtx.c", "xform.c", "emit_api.c", "emit_pkt.c", "emit_x87.S", "emit_x87u.S")
# step C's asm bodies run inside mgl_emit_pkt at the word mgl_flush set and call nothing (THE
# BODY CONTRACT in emit_pkt.c): no call, no software interrupt, nothing that reads, writes or
# resets the x87 control word or environment
ASM_BODY_FILES = ("emit_x87.S", "emit_x87u.S")
ASM_BODY_BANNED = re.compile(
    r"^(call\w*|lcall\w*|int|int1|int3|into|sysenter|syscall|fldcw|fnstcw|fstcw|fldenv|fnstenv|"
    r"fstenv|frstor|fnsave|fsave|fninit|finit|fnclex|fclex|fxsave|fxrstor)$")
BAD_SYMBOLS = ("___chkstk_ms", "___chkstk", "__alloca", "___alloca", "__emutls",
               "___emutls", "__tls_used", "___tls_used")


# ---- parsers ----------------------------------------------------------------------------
def parse_exports(p_text):
    """(dll_name, ordinal_base, [(ordinal, name)], forwarders) from objdump -p."""
    name = base = None
    rows, forwarders = [], []
    m = re.search(r"^Name\s+[0-9a-fA-F]+\s+(\S+)\s*$", p_text, re.M)
    if m:
        name = m.group(1)
    m = re.search(r"^Ordinal Base\s+(\d+)", p_text, re.M)
    if m:
        base = int(m.group(1))
    sect = re.search(r"\[Ordinal/Name Pointer\] Table[^\n]*\n(.*?)(?:\n\s*\n|\Z)", p_text, re.S)
    if sect:
        for line in sect.group(1).splitlines():
            mm = re.match(r"\s*\[\s*\d+\]\s+\+base\[\s*(\d+)\]\s+[0-9a-fA-F]+\s+(\S+)", line)
            if mm:
                rows.append((int(mm.group(1)), mm.group(2)))
    for line in p_text.splitlines():
        if "Forwarder RVA" in line:
            forwarders.append(line.strip())
    return name, base, rows, forwarders


def parse_export_rvas(p_text):
    """{ordinal: rva} from objdump -p's Export Address Table."""
    out = {}
    sect = re.search(r"Export Address Table -- Ordinal Base (\d+)\n(.*?)(?:\n\s*\n|\Z)",
                     p_text, re.S)
    if not sect:
        return out
    base = int(sect.group(1))
    for line in sect.group(2).splitlines():
        mm = re.match(r"\s*\[\s*(\d+)\]\s+\+base\[\s*\d+\]\s+([0-9a-fA-F]+)\s+Export RVA", line)
        if mm:
            out[int(mm.group(1)) + base] = int(mm.group(2), 16)
    return out


def parse_imports(p_text):
    """{DLL name upper-case: [member names]} and [by-ordinal imports] from objdump -p."""
    out, by_ordinal, cur = {}, [], None
    for line in p_text.splitlines():
        m = re.match(r"\s*DLL Name:\s*(\S+)", line)
        if m:
            cur = m.group(1).upper()
            out.setdefault(cur, [])
            continue
        if cur is None:
            continue
        if not line.strip():
            continue
        m = re.match(r"\s*[0-9a-fA-F]+\s+(<none>|\d+)\s+([0-9a-fA-F]+)\s+(\S+)\s*$", line)
        if m:
            out[cur].append(m.group(3))
            continue
        m = re.match(r"\s*[0-9a-fA-F]+\s+(\d+)\s*$", line)
        if m:
            by_ordinal.append("%s#%s" % (cur, m.group(1)))
        if line.startswith("The Export Tables") or line.startswith("PE File Base Relocations"):
            cur = None
    return out, by_ordinal


def parse_pe_header(p_text):
    def hexfield(key):
        m = re.search(r"^%s\s+([0-9a-fA-F]+)" % re.escape(key), p_text, re.M)
        return int(m.group(1), 16) if m else None

    def decfield(key):
        m = re.search(r"^%s\s+(\d+)" % re.escape(key), p_text, re.M)
        return int(m.group(1)) if m else None
    tls = re.search(r"^Entry 9\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)", p_text, re.M)
    return {
        "image_base": hexfield("ImageBase"),
        "subsystem_major": decfield("MajorSubsystemVersion"),
        "subsystem_minor": decfield("MinorSubsystemVersion"),
        "os_major": decfield("MajorOSystemVersion"),
        "tls_rva": int(tls.group(1), 16) if tls else None,
        "tls_size": int(tls.group(2), 16) if tls else None,
    }


def parse_disasm(d_text):
    """[{name, start, insns: [(addr, mnemonic, operands)]}] from objdump -d. A file with no
    symbols (the stripped DLL) gives one pseudo-function per section."""
    funcs, cur = [], None
    for line in d_text.splitlines():
        m = re.match(r"^([0-9a-f]+) <([^>]+)>:\s*$", line)
        if m:
            cur = {"name": m.group(2), "start": int(m.group(1), 16), "insns": []}
            funcs.append(cur)
            continue
        m = re.match(r"^Disassembly of section (\S+):", line)
        if m:
            cur = {"name": "<section %s>" % m.group(1).rstrip(":"), "start": 0, "insns": []}
            funcs.append(cur)
            continue
        m = re.match(r"^\s*([0-9a-f]+):\t(?:[0-9a-f]{2} )+\s*\t(.*)$", line)
        if m and cur is not None:
            text = m.group(2).strip()
            parts = text.split(None, 1)
            mnem = parts[0] if parts else ""
            ops = parts[1] if len(parts) > 1 else ""
            # prefixes objdump prints before the mnemonic
            while mnem in ("rep", "repz", "repnz", "repe", "repne", "lock", "data16", "addr16",
                           "cs", "ds", "es", "ss", "fs", "gs", "notrack", "bnd") and ops:
                parts = ops.split(None, 1)
                mnem = parts[0]
                ops = parts[1] if len(parts) > 1 else ""
            cur["insns"].append((int(m.group(1), 16), mnem, ops))
    return [f for f in funcs if f["insns"]]


def cpu_findings(funcs):
    """['<function> <addr>: <instruction>'] for every instruction a P54C lacks."""
    bad = []
    for f in funcs:
        for addr, mnem, ops in f["insns"]:
            if CPU_MNEM.match(mnem) or CPU_REG.search(ops):
                bad.append("%s %08x: %s %s" % (f["name"], addr, mnem, ops))
    return bad


def parse_file_map(t_text):
    """{symbol name: source file} from objdump -t of an unstripped PE: each .file entry
    (scl 103) owns the symbols that follow it."""
    out, cur = {}, None
    lines = t_text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^\[\s*\d+\]\(sec\s+-?\d+\)\(fl [^)]*\)\(ty\s+[0-9a-f]+\)\(scl\s+(\d+)\)"
                     r" \(nx \d+\) 0x[0-9a-f]+ (\S+)", line)
        if not m:
            continue
        scl, name = int(m.group(1)), m.group(2)
        if scl == 103:
            # the file name is the symbol's own name, or the aux line after it
            fname = name
            if name == ".file" and i + 1 < len(lines):
                aux = re.match(r"^AUX\s+(\S+)", lines[i + 1].strip())
                if aux:
                    fname = aux.group(1)
            cur = Path(fname).name
            continue
        if cur is not None:
            out.setdefault(name, cur)
    return out


def _branch_target(ops):
    m = re.match(r"^([0-9a-f]+)\b", ops.strip())
    return int(m.group(1), 16) if m else None


def x87_findings(funcs, file_of, hot_files=HOT_FILES):
    """Problems with the x87 control word in the hot files: a fldcw/fnstcw inside a loop
    (a backward branch's span), or more than one save-and-restore pair in a function."""
    bad = []
    for f in funcs:
        src = file_of.get(f["name"])
        if src not in hot_files:
            continue
        insns = f["insns"]
        if not insns:
            continue
        lo, hi = insns[0][0], insns[-1][0]
        spans = []
        for addr, mnem, ops in insns:
            if mnem.startswith("j") or mnem.startswith("loop"):
                t = _branch_target(ops)
                if t is not None and lo <= t <= addr:
                    spans.append((t, addr))
        saves = loads = 0
        for addr, mnem, _ops in insns:
            if mnem not in X87_CW:
                continue
            if mnem == "fldcw":
                loads += 1
            else:
                saves += 1
            for a, b in spans:
                if a <= addr <= b:
                    bad.append("%s (%s) %08x: %s inside the loop %08x-%08x"
                               % (f["name"], src, addr, mnem, a, b))
                    break
        if saves > 1 or loads > 2:
            bad.append("%s (%s): %d control-word save(s) and %d load(s) - at most one "
                       "save-and-restore pair" % (f["name"], src, saves, loads))
    return bad


def asm_body_findings(funcs, file_of, files=ASM_BODY_FILES):
    """['<function> (<file>) <addr>: <instruction>'] for each call, software interrupt or x87
    control-word/environment instruction in a function of an asm body file."""
    bad = []
    for f in funcs:
        src = file_of.get(f["name"])
        if src not in files:
            continue
        for addr, mnem, ops in f["insns"]:
            if ASM_BODY_BANNED.match(mnem):
                bad.append("%s (%s) %08x: %s %s" % (f["name"], src, addr, mnem, ops))
    return bad


def read_exports_txt(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^(\d+|-)\s+([A-Za-z_]\w*)@(\d+)\s+(\S+)\s*$", s)
        if m and m.group(1) != "-":
            rows.append((int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)))
    return rows


def read_glide_def(path):
    names = []
    for line in Path(path).read_text().splitlines():
        m = re.match(r"^\s+(\S+@\d+)\s*==\s*(_\S+@\d+)\s*$", line)
        if m:
            names.append(m.group(2))
    return names


def utf16_strings(data, minlen=4):
    return [m.decode("utf-16le") for m in re.findall(rb"(?:[\x20-\x7e]\x00){%d,}" % minlen, data)]


# ---- the audit ------------------------------------------------------------------------------
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd), r.stderr.strip()))
    return r.stdout


def audit(dll, full, version=None, objdump="i686-w64-mingw32-objdump", nm=None,
          exports_txt=HERE / "exports.txt", glide_def=HERE / "glide2x.def", g2shot=G2SHOT):
    nm = nm or objdump.replace("objdump", "nm")
    errors, info = [], {}
    p_text = run([objdump, "-p", str(dll)])

    # exports
    want = read_exports_txt(exports_txt)
    name, base, rows, forwarders = parse_exports(p_text)
    info["export_name"], info["ordinal_base"], info["exports"] = name, base, len(rows)
    if name != "OPENGL32.dll":
        errors.append("export table names the DLL %r, not OPENGL32.dll" % name)
    if base != 1:
        errors.append("ordinal base %r, not 1" % base)
    if forwarders:
        errors.append("forwarded exports: %s" % "; ".join(forwarders[:5]))
    if sorted(rows) != sorted((o, n) for o, n, _p, _w in want):
        got, exp = dict((n, o) for o, n in rows), dict((n, o) for o, n, _p, _w in want)
        diff = sorted(set(got.items()) ^ set(exp.items()))
        errors.append("exports differ from exports.txt (%d vs %d): %s"
                      % (len(rows), len(want), ", ".join("%s@%d" % (n, o) for n, o in diff[:8])))
    # each export is the decorated function exports.txt names
    rvas = parse_export_rvas(p_text)
    syms = {}
    for line in run([nm, str(full)]).splitlines():
        parts = line.split()
        if len(parts) == 3:
            syms.setdefault(parts[2], int(parts[0], 16))
    for o, n, pop, _w in want:
        sym = "_%s@%d" % (n, pop)
        if sym not in syms:
            errors.append("%s: no symbol %s in the unstripped DLL" % (n, sym))
        elif o in rvas and syms[sym] != IMAGE_BASE + rvas[o]:
            errors.append("%s: the export (ordinal %d) is not %s" % (n, o, sym))
    for bad in BAD_SYMBOLS:
        if any(s == bad or s.startswith(bad) for s in syms):
            errors.append("runtime symbol %s is linked in" % bad)

    # imports
    imports, by_ordinal = parse_imports(p_text)
    info["imports"] = {k: sorted(v) for k, v in imports.items()}
    glide_ok = set(read_glide_def(glide_def))
    g2 = set(l.strip() for l in Path(g2shot).read_text().splitlines() if l.strip()) \
        if Path(g2shot).is_file() else None
    # a check that could not run says so (the test treats "absent" as a loud skip)
    info["g2shot"] = str(g2shot) if g2 is not None else "ABSENT: %s" % g2shot
    for dllname, members in imports.items():
        if dllname in ALLOWED:
            extra = sorted(set(members) - ALLOWED[dllname])
            if extra:
                errors.append("%s imports not on the list: %s" % (dllname, ", ".join(extra)))
        elif dllname == "GLIDE2X.DLL":
            extra = sorted(set(members) - glide_ok)
            if extra:
                errors.append("glide2x.dll imports not in glide2x.def: %s" % ", ".join(extra))
            if g2 is not None:
                stock = sorted(set(members) - g2)
                if stock:
                    errors.append("glide2x.dll imports 3dfx's stock glide2x lacks: %s"
                                  % ", ".join(stock))
        else:
            errors.append("imports from %s (only KERNEL32, USER32 and glide2x)" % dllname)
    if by_ordinal:
        errors.append("imports by ordinal: %s" % ", ".join(by_ordinal))
    for dllname, names in ALLOWED.items():
        miss = sorted(names - WIN95_API[dllname])
        if miss:
            errors.append("allowed %s names not in the Windows 95 API set: %s"
                          % (dllname, ", ".join(miss)))
    if not glide_ok:
        errors.append("glide2x.def lists no names")
    elif g2 is not None and glide_ok - g2:
        errors.append("glide2x.def names 3dfx's stock glide2x lacks: %s"
                      % ", ".join(sorted(glide_ok - g2)))

    # PE header and runtime
    pe = parse_pe_header(p_text)
    info["pe"] = pe
    if pe["image_base"] != IMAGE_BASE:
        errors.append("image base %s, not 0x6C800000" % pe["image_base"])
    if pe["subsystem_major"] != 4:
        errors.append("subsystem version %s.%s - Windows 98 needs 4.x"
                      % (pe["subsystem_major"], pe["subsystem_minor"]))
    if pe["tls_rva"]:
        errors.append("a TLS directory (rva 0x%x)" % pe["tls_rva"])
    if re.search(r"^\s*\d+\s+\.tls\s", run([objdump, "-h", str(dll)]), re.M):
        errors.append("a .tls section")

    # CPU: the shipped bytes, and the unstripped copy for names
    d_dll = parse_disasm(run([objdump, "-d", str(dll)]))
    d_full = parse_disasm(run([objdump, "-d", str(full)]))
    info["instructions"] = sum(len(f["insns"]) for f in d_full)
    text_dll = run([objdump, "-s", "-j", ".text", str(dll)]).split("Contents of section", 1)
    text_full = run([objdump, "-s", "-j", ".text", str(full)]).split("Contents of section", 1)
    if len(text_dll) < 2 or text_dll[1] != text_full[1]:
        errors.append("the stripped DLL's .text is not the unstripped one's")
    cpu = cpu_findings(d_full)
    if not cpu:
        cpu = cpu_findings(d_dll)
    if cpu:
        errors.append("instructions a P54C lacks (%d): %s" % (len(cpu), "; ".join(cpu[:8])))

    # x87 control word in the hot files
    file_of = parse_file_map(run([objdump, "-t", str(full)]))
    info["files"] = sorted(set(file_of.values()))
    x87 = x87_findings(d_full, file_of)
    if x87:
        errors.append("x87 control word in a hot path (%d): %s" % (len(x87), "; ".join(x87[:8])))
    asm = asm_body_findings(d_full, file_of)
    if asm:
        errors.append("an asm body calls out or touches the x87 environment (%d): %s"
                      % (len(asm), "; ".join(asm[:8])))

    # version
    data = Path(dll).read_bytes()
    pv = None
    strs = utf16_strings(data)
    for i, s in enumerate(strs):
        if s == "ProductVersion" and i + 1 < len(strs):
            pv = strs[i + 1]
    info["product_version"] = pv
    if version is not None:
        if pv != version:
            errors.append("RT_VERSION ProductVersion %r, not %r" % (pv, version))
        if (version.encode() + b"\0") not in data:
            errors.append("the log's version string %r is not in the DLL" % version)
    return errors, info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dll", required=True)
    ap.add_argument("--full", required=True)
    ap.add_argument("--version")
    ap.add_argument("--objdump", default="i686-w64-mingw32-objdump")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        errors, info = audit(a.dll, a.full, a.version, a.objdump)
    except (OSError, RuntimeError) as e:
        errors, info = ["could not audit: %s" % e], {}
    if a.json:
        print(json.dumps({"ok": not errors, "errors": errors, "info": info}, indent=1))
    else:
        for e in errors:
            print("audit.py: FAIL: " + e)
        if not errors:
            print("audit.py: ok - %d exports, imports %s, %d instructions checked"
                  % (info.get("exports", 0),
                     ", ".join("%s %d" % (k, len(v)) for k, v in info.get("imports", {}).items())
                     or "none", info.get("instructions", 0)))
        if str(info.get("g2shot", "")).startswith("ABSENT"):
            print("audit.py: WARNING: 3dfx's stock glide2x export list is absent (%s) - the "
                  "glide2x imports were NOT checked against it" % info["g2shot"][8:])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
