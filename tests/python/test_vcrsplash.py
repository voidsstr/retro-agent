"""OUR Glide splash plugin, 3dfxspl3.dll for our h5 glide3x - "vcrsplash"
(clean-room lane; fork voidsstr/retro3dfx-glide, branch retro3dfx-splash,
glide3x/h5/glide3/splash/). It replaces the 3dfxSpl3.dll the stack borrowed
from AmigaMerlin 3.1, with original art. Plan and status:
voodoo-cleanroom/docs/amigamerlin-removal.md.

What is drawn and when it stops is proven by tests/native/test_vcrsplash.c;
the call sequence under Wine by voodoo-cleanroom/tools/vcrsplash_wine/
(needs docker, not in run_all). This file pins the rest:

  (a) the native test's pin tests/native/vcrsplash_pin.h is byte-identical to
      the vcrsplash_art.h in the vendored patch, and to the fork clone's copy
      when this checkout has the branch;
  (b) the DLL exports exactly the four decorated names our gsst.c doSplash()
      asks GetProcAddress for (read from gsst.c when a fork clone has it),
      with stdcall byte counts that match the prototypes;
  (c) every Glide 3 call the DLL makes is a GR_ENTRY in our h5 glide3 source,
      and its @N matches its argument list;
  (d) Glide is found at run time (caller's module, then glide3x.dll), never
      imported; no C runtime; no SSE/SSE2 flags;
  (e) the staged DLL in vcr-kmd/evidence/perf_1218/splash matches MD5SUMS,
      imports only the five kernel32 functions, exports the names, and its
      code touches no SSE/MMX register;
  (f) nothing is taken from 3dfx's or AmigaMerlin's splash: no 3dfx header,
      no copyright banner, no binary blob or resource in the source.
"""
import hashlib
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VCR = os.path.join(ROOT, "voodoo-cleanroom")
PATCH = os.path.join(VCR, "patches", "glide3-splash", "glide3-splash.patch")
PIN = os.path.join(ROOT, "tests", "native", "vcrsplash_pin.h")
FORK = os.environ.get("VCR_GLIDE_FORK") or os.path.join(VCR, "build", "retro3dfx-glide")
EVID = os.path.join(VCR, "vcr-kmd", "evidence", "perf_1218", "splash")
SPL = "glide3x/h5/glide3/splash/"
NAMES = {"_fxSplashInit@24": 6, "_fxSplashShutdown@0": 0, "_fxSplash@20": 5, "_fxSplashPlug@16": 4}


def patch_files():
    """{path: text} as of the LAST commit in the vendored patch series."""
    text = open(PATCH, encoding="utf-8").read()
    files = {}
    for chunk in re.split(r"^diff --git ", text, flags=re.M)[1:]:
        m = re.match(r"a/(\S+) b/\S+", chunk)
        if not m:
            continue
        head, _, rest = chunk.partition("\n@@")
        if "\nnew file mode" in head:
            body = rest.split("\n", 1)[1]
            lines = []
            for ln in body.split("\n"):
                if ln.startswith("+"):
                    lines.append(ln[1:])
                elif ln.startswith("-- ") or ln == "--":
                    break
            files[m.group(1)] = "\n".join(lines) + "\n"
        else:  # a later commit editing a file: apply its hunks
            old = files[m.group(1)].split("\n")
            out, pos = [], 0
            for hunk in re.split(r"^@@ ", "@@" + rest, flags=re.M)[1:]:
                hm = re.match(r"@?@? ?-(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@", hunk)
                start = int(hm.group(1)) - 1
                out.extend(old[pos:start]); pos = start
                for ln in hunk.split("\n")[1:]:
                    if ln.startswith("-- ") or ln == "--" or ln.startswith("diff "):
                        break
                    if ln.startswith(" "):
                        out.append(ln[1:]); pos += 1
                    elif ln.startswith("-"):
                        pos += 1
                    elif ln.startswith("+"):
                        out.append(ln[1:])
            out.extend(old[pos:])
            files[m.group(1)] = "\n".join(out)
    return files


class VcrSplash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = patch_files()
        cls.c = cls.files[SPL + "vcrsplash.c"]
        cls.mk = cls.files[SPL + "Makefile"]

    def test_patch_has_the_three_sources_and_no_email(self):
        for f in ("vcrsplash.c", "vcrsplash_art.h", "Makefile"):
            self.assertIn(SPL + f, self.files)
        self.assertNotRegex(open(PATCH, encoding="utf-8").read(),
                            r"^From: .*<(?!voidsstr@users\.noreply\.github\.com)[^>]+>", "author email")

    def test_pin_matches_vendored_and_fork(self):
        pin = open(PIN, encoding="utf-8").read()
        self.assertEqual(pin, self.files[SPL + "vcrsplash_art.h"],
                         "tests/native/vcrsplash_pin.h differs from the vendored vcrsplash_art.h")
        fork = os.path.join(FORK, SPL, "vcrsplash_art.h")
        if os.path.exists(fork):
            self.assertEqual(pin, open(fork, encoding="utf-8").read(),
                             "the fork clone's vcrsplash_art.h differs from the pin - re-vendor")
        else:
            print("\n  NOTE: no fork clone with the splash branch - checked the vendored copy only")

    def test_exports_are_what_gsst_asks_for(self):
        for dec, nargs in NAMES.items():
            self.assertIn(f"'    {dec} = {dec[1:]}'", self.mk, f"{dec} not exported")
            m = re.match(r"_(\w+)@(\d+)$", dec)
            self.assertEqual(int(m.group(2)), 4 * nargs)
            proto = re.search(r"__stdcall\s*\n?\s*" + m.group(1) + r"\s*\(([^)]*)\)", self.c)
            self.assertTrue(proto, f"{m.group(1)} not defined __stdcall")
            args = [a for a in proto.group(1).split(",") if a.strip() not in ("", "void")]
            self.assertEqual(len(args), nargs, f"{m.group(1)}: {len(args)} args, exported @{4 * nargs}")
        gsst = os.path.join(FORK, "glide3x", "h5", "glide3", "src", "gsst.c")
        if not os.path.exists(gsst):
            self.skipTest("SKIPPED LOUDLY: no fork clone gsst.c - the names were not read from Glide")
        src = open(gsst, errors="replace").read()
        asked = set(re.findall(r'GetProcAddress\(gc->pluginInfo\.moduleHandle,\s*"(\w+@\d+)"\)', src))
        self.assertEqual(asked, set(NAMES), "gsst.c asks for different plugin entry points")
        self.assertIn('LoadLibrary("3dfxspl3.dll")', src)
        self.assertIn('getenv("FX_GLIDE_NO_PLUGIN")', src)

    def test_glide3_calls_exist_in_our_h5_glide3_with_right_bytes(self):
        block = self.c[self.c.index("#define VS_G3_FUNCS"):]
        block = block[:block.index("\n\n")]
        rows = re.findall(r"F\(\s*\w+,\s*(\w+),\s*(\d+),\s*\(([^)]*)\)\)", block)
        self.assertEqual(len(rows), 15)
        for name, nb, args in rows:
            n = len([a for a in args.split(",") if a.strip() not in ("", "void")])
            self.assertEqual(int(nb), 4 * n, f"{name}@{nb} has {n} 4-byte args")
        srcdir = os.path.join(FORK, "glide3x", "h5", "glide3", "src")
        if not os.path.isdir(srcdir):
            self.skipTest("SKIPPED LOUDLY: no h5 glide3 source in a fork clone - calls unchecked")
        names = set()
        for f in os.listdir(srcdir):
            if f.lower().endswith(".c"):
                names |= set(re.findall(r"GR_(?:DI|EXT_|STATE_)?ENTRY\s*\(\s*(\w+)",
                                        open(os.path.join(srcdir, f), errors="replace").read()))
        self.assertGreater(len(names), 100)
        self.assertEqual([n for n, _, _ in rows if n not in names], [])

    def test_glide_found_at_run_time_no_crt_no_sse(self):
        self.assertNotRegex(self.mk, r"-lglide3x|glide3x\.(lib|a)\b|-lmsvcrt|-lucrt")
        self.assertIn("-nostdlib", self.mk)
        self.assertIn("_DllMainCRTStartup@12", self.mk)
        self.assertIn("--no-insert-timestamp", self.mk)
        self.assertIn("-march=pentium3", self.mk)
        self.assertIn("-mno-sse", self.mk)
        self.assertNotRegex(self.mk, r"-msse|-march=(pentium4|core|nocona|prescott)")
        self.assertIn("__builtin_return_address(0)", self.c)
        self.assertIn('GetModuleHandleA("glide3x.dll")', self.c)
        code = re.sub(r"/\*.*?\*/", "", self.c, flags=re.S)
        self.assertNotRegex(code, r"LoadLibrary\w*\s*\(", "the plugin must not load a Glide of its own")
        self.assertIn('"GetModuleHandleExA"', self.c, "GetModuleHandleExA is looked up, not imported")

    def test_init_draws_nothing_and_plug_is_null(self):
        init = self.c[self.c.index("fxSplashInit(FxU32 hWnd"):]
        init = init[:init.index("\n}\n")]
        self.assertNotRegex(init, r"g3\.gr\w+\(", "fxSplashInit must not call Glide")
        plug = self.c[self.c.index("fxSplashPlug(FxU32"):]
        plug = plug[:plug.index("\n}\n")]
        self.assertIn("return NULL;", plug)

    def test_original_material_only(self):
        for name, text in self.files.items():
            self.assertNotRegex(text, r"(?i)COPYRIGHT\s+3DFX|PROPRIETARY|#include\s*[<\"](fxsplash|glide|3dfx)\.h",
                                name)
            self.assertNotRegex(text, r"(?i)\.(bmp|tga|3df|ico|rc)\b[\"']", f"{name}: an art file")
        art = self.files[SPL + "vcrsplash_art.h"]
        self.assertIn("ORIGINAL ART", art)

    def test_staged_dll_matches_md5sums_and_is_clean(self):
        sums = {}
        for ln in open(os.path.join(EVID, "MD5SUMS")):
            h, f = ln.split()
            sums[f] = h
            self.assertEqual(hashlib.md5(open(os.path.join(EVID, f), "rb").read()).hexdigest(), h, f)
        dlls = [f for f in sums if f.endswith(".dll")]
        self.assertEqual(len(dlls), 1)
        built = open(os.path.join(EVID, "BUILT_FROM")).read()
        commit = re.search(r"branch retro3dfx-splash ([0-9a-f]{40})", built).group(1)
        self.assertIn(commit[:7], dlls[0])
        self.assertIn(f"From {commit} ", open(PATCH).read(), "BUILT_FROM's commit is not the vendored tip")
        objdump = shutil.which("i686-w64-mingw32-objdump")
        if not objdump:
            self.skipTest("SKIPPED LOUDLY: no i686-w64-mingw32-objdump - imports/opcodes unchecked")
        dll = os.path.join(EVID, dlls[0])
        p = subprocess.run([objdump, "-p", dll], capture_output=True, text=True).stdout
        self.assertEqual(re.findall(r"DLL Name: (\S+)", p), ["KERNEL32.dll"])
        imp = set(re.findall(r"^\s+[0-9a-f]+\s+<none>\s+[0-9a-f]+\s+(\w+)", p, re.M))
        self.assertEqual(imp, {"DisableThreadLibraryCalls", "GetModuleHandleA", "GetProcAddress",
                               "GetTickCount", "Sleep"})
        for dec in NAMES:
            self.assertRegex(p, r"\s" + re.escape(dec) + r"\n")
        d = subprocess.run([objdump, "-d", dll], capture_output=True, text=True).stdout
        self.assertNotRegex(d, r"%xmm|%mm[0-7]", "SSE/MMX code in the splash DLL")


if __name__ == "__main__":
    unittest.main()
