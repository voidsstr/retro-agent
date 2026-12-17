"""OUR glide2x.dll for the Voodoo 4/5 - "g2on3", the Glide 2 API over our h5
Glide 3 (clean-room lane; fork voidsstr/retro3dfx-glide, branch
retro3dfx-g2on3, glide2x/g2on3/). Design: voodoo-cleanroom/docs/glide2-h5-plan.md.

The translation logic is proven by tests/native/test_glide2_g2on3.c. This file
pins the rest:

  (a) the native test's pin tests/native/g2on3_pin.h is byte-identical to the
      g2on3.h vendored in voodoo-cleanroom/patches/glide2-g2on3/glide2-g2on3.patch,
      and to the fork clone's copy when this checkout has one - so the native
      test checks the code the DLL compiles;
  (b) the export table (g2exports.h) carries every Glide 2 entry point a
      staged title imports (docs/glide2-h5-imports.json, scanned from the
      library), with the stdcall byte count the title asks for;
  (c) every Glide 3 entry point the DLL calls (G3_FUNCS) is defined with
      GR_ENTRY in our h5 glide3 source when the clone has it (the DLL refuses
      to run on a glide3x missing any of them);
  (d) the DLL never imports glide3x.dll statically (a game-local nGlide
      glide3x.dll would win the loader search) and loads it from its own
      directory or the system directory, never the bare name;
  (e) nothing in the vendored patch comes from the vintage retro-3dfx tree or
      from AmigaMerlin (no "PROPRIETARY" banner, no AmigaMerlin file names).

WHERE THE SOURCE COMES FROM: the branch is not merged and not pushed, so the
vendored patch is the copy every checkout has; the fork clone at
voodoo-cleanroom/build/retro3dfx-glide is used too when it carries the branch.
"""
import json
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VCR = os.path.join(ROOT, "voodoo-cleanroom")
PATCH = os.path.join(VCR, "patches", "glide2-g2on3", "glide2-g2on3.patch")
PIN = os.path.join(ROOT, "tests", "native", "g2on3_pin.h")
IMPORTS = os.path.join(VCR, "docs", "glide2-h5-imports.json")
FORK = os.path.join(VCR, "build", "retro3dfx-glide")


def patch_files():
    """{path: text} for every file the vendored patch creates."""
    text = open(PATCH, encoding="utf-8").read()
    files = {}
    for chunk in re.split(r"^diff --git ", text, flags=re.M)[1:]:
        m = re.match(r"a/(\S+) b/\S+", chunk)
        if not m or "\nnew file mode" not in chunk.split("@@", 1)[0]:
            continue
        body = chunk.split("\n@@", 1)[1].split("\n", 1)[1]
        lines = []
        for ln in body.split("\n"):
            if ln.startswith("+"):
                lines.append(ln[1:])
            elif ln.startswith("\\ ") or ln.startswith("@@"):
                continue
            elif ln == "-- " or ln.startswith("-- \n"):
                break
        files[m.group(1)] = "\n".join(lines) + "\n"
    return files


class G2on3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = patch_files()

    def test_patch_has_the_four_sources(self):
        for f in ("g2on3.c", "g2on3.h", "g2exports.h", "Makefile"):
            self.assertIn("glide2x/g2on3/" + f, self.files)

    def test_pin_matches_vendored_and_fork(self):
        pin = open(PIN, encoding="utf-8").read()
        self.assertEqual(pin, self.files["glide2x/g2on3/g2on3.h"],
                         "tests/native/g2on3_pin.h differs from the vendored g2on3.h")
        fork = os.path.join(FORK, "glide2x", "g2on3", "g2on3.h")
        if os.path.exists(fork):
            self.assertEqual(pin, open(fork, encoding="utf-8").read(),
                             "the fork clone's g2on3.h differs from the pin - re-vendor")
        else:
            print("\n  NOTE: no fork clone with glide2x/g2on3 - checked the vendored copy only")

    def test_exports_cover_every_staged_static_import(self):
        exp = {m.group(1): int(m.group(2)) for m in
               re.finditer(r"^G2X\((\w+),\s*(\d+)\)", self.files["glide2x/g2on3/g2exports.h"], re.M)}
        self.assertGreaterEqual(len(exp), 120)
        static = json.load(open(IMPORTS))["static"]
        self.assertGreaterEqual(len(static), 79)
        for dec in static:
            m = re.match(r"_(\w+)@(\d+)$", dec)
            self.assertTrue(m, dec)
            self.assertIn(m.group(1), exp, f"{dec} (imported by {static[dec]}) is not exported")
            self.assertEqual(exp[m.group(1)], int(m.group(2)),
                             f"{dec}: we export @{exp[m.group(1)]}, the titles import @{m.group(2)}")

    def test_glide3_calls_exist_in_our_h5_glide3(self):
        c = self.files["glide2x/g2on3/g2on3.c"]
        block = c[c.index("#define G3_FUNCS"):]
        block = block[:block.index("\n\n")]
        rows = re.findall(r"F\(\s*[^,]+?,\s*(\w+),\s*(\d+),", block)
        self.assertGreaterEqual(len(rows), 80)
        srcdir = os.path.join(FORK, "glide3x", "h5", "glide3", "src")
        if not os.path.isdir(srcdir):
            self.skipTest("SKIPPED LOUDLY: no h5 glide3 source in a fork clone - G3_FUNCS unchecked")
        names = set()
        for f in os.listdir(srcdir):
            if f.lower().endswith(".c"):
                names |= set(re.findall(r"GR_(?:DI|EXT_|STATE_)?ENTRY\s*\(\s*(\w+)",
                                        open(os.path.join(srcdir, f), errors="replace").read()))
        self.assertGreater(len(names), 100, "h5 glide3 GR_ENTRY scan found almost nothing")
        missing = [n for n, _ in rows if n not in names]
        self.assertEqual(missing, [], "Glide 3 entry points g2on3 calls that h5 glide3x does not export")

    def test_glide3_is_loaded_by_full_path_never_imported(self):
        c = self.files["glide2x/g2on3/g2on3.c"]
        mk = self.files["glide2x/g2on3/Makefile"]
        self.assertNotRegex(mk, r"-lglide3x|glide3x\.(lib|a)\b", "glide3x must not be linked statically")
        self.assertIn('lstrcpyA(slash + 1, "glide3x.dll")', c)          # beside glide2x.dll
        self.assertIn('GetSystemDirectoryA', c)
        self.assertNotRegex(c, r'LoadLibraryA\(\s*"glide3x\.dll"\s*\)',
                            "a bare LoadLibrary(\"glide3x.dll\") finds a game-local nGlide first")

    def test_no_vintage_or_amigamerlin_material(self):
        for name, text in self.files.items():
            self.assertNotIn("PROPRIETARY", text.upper().replace("NOT PROPRIETARY", ""), name)
            self.assertNotRegex(text, r"(?i)glidexp\.dll|grGetProcAddressExtXP", name)

    def test_cflags_have_no_sse2(self):
        mk = self.files["glide2x/g2on3/Makefile"]
        self.assertIn("-march=pentium3", mk)
        self.assertNotRegex(mk, r"-msse2|-march=(pentium4|core|nocona|prescott)")


if __name__ == "__main__":
    unittest.main()
