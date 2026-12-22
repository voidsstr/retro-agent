"""The python test's review changes, old against new (2026-12-22):

A. the REVIEWED test (test_icd_nv10_source.py as it was reviewed, reading bfda3c6, with
   bfda3c6's pin) against the review's F4/F6 mutants: it must let them through - that is the
   finding;
B. the NEW test against the same mutants: it must kill them (py_mutants.txt has the full run);
C. the NEW test with its source moved back to bfda3c6 (SRC := STAMP, the pin bfda3c6's): the F6
   comment test must fail there - the reviewed comment - and nothing else.

Usage: python3 py_old_new.py <copy of the reviewed test_icd_nv10_source.py>"""
import importlib.util, inspect, os, subprocess, sys, tempfile
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
FORK = f"{WT}/voodoo-cleanroom/build/cand-nv10/build/retro3dfx-gl"
sys.path.insert(0, f"{WT}/tests/python")
G = "src/mesa/drivers/glide"
MUT = [
 ("F4/Q6 newfallback not cleared", f"{G}/fxtris.c",
  "      if (act) {\n         newfallback = 0;\n         fxnv_soft++;", "      if (act) {\n         fxnv_soft++;"),
 ("F4 every fallback cleared under combiners", f"{G}/fxtris.c",
  "      if (act) {\n         newfallback = 0;\n         fxnv_soft++;",
  "      newfallback = 0;\n      if (act) {\n         fxnv_soft++;"),
 ("F6 the colour comment says zero", f"{G}/fxsetup.c",
  "(ITRGB + 0) * (1 - 0) + 0, the iterated colour */", "(ITRGB + 0) * 0 + 0 = 0 */"),
 ("F6 the alpha call's comment dropped", f"{G}/fxsetup.c",
  "      /* alpha, (A + B) * C + D: (0 + 0) * 0 + 0 = 0, source alpha 0 */\n", ""),
]
# the reviewed source has the reviewed comment: F6 mutants are written against the new comment
# text, so for the reviewed test they are applied to the reviewed comment's equivalent
OLD_F6 = {"F6 the colour comment says zero": None, "F6 the alpha call's comment dropped": None}


def load(path, name):
    """The module from its text, its __file__ the tests/python one (ROOT is derived from it), so
    a copy kept elsewhere reads the same tree."""
    import types
    m = types.ModuleType(name)
    m.__file__ = f"{WT}/tests/python/test_icd_nv10_source.py"
    sys.modules[name] = m
    exec(compile(open(path).read(), path, "exec"), m.__dict__)
    return m


def run(t, skip=("test_the_evidence_folder_holds_what_its_md5sums_say",)):
    fails = []
    for n, f in inspect.getmembers(t, inspect.isfunction):
        if not n.startswith("test_") or n in skip:
            continue
        try:
            f()
        except t.pytest.skip.Exception:
            pass
        except Exception:
            fails.append(n)
    return fails


def mutate(t, path, old, new):
    real = t._src

    def fake(ref, p):
        txt = real(ref, p)
        if p == path and ref != t.BASE and old in txt:
            txt = txt.replace(old, new)
        return txt
    return real, fake


out = []
with tempfile.TemporaryDirectory() as d:
    pin = subprocess.run(["git", "-C", FORK, "show", "bfda3c6:" + G + "/fxnv10.h"],
                         capture_output=True, check=True).stdout
    open(os.path.join(d, "fxnv10_pin.h"), "wb").write(pin)
    old = load(sys.argv[1], "reviewed")
    old.NATIVE = old.Path(d)
    new = load(f"{WT}/tests/python/test_icd_nv10_source.py", "new")
    out.append(f"A0 the reviewed test, unmutated (bfda3c6, its pin): failing {run(old) or 'none'}")
    for name, path, a, b in MUT:
        src = old._src(old.SRC, path)
        if a not in src:
            # the F6 mutants name the new comment; the reviewed source carries bfda3c6's one
            # comment, so the equivalent there is: the reviewed test reads no comment at all
            out.append(f"A  {name}: n/a on bfda3c6 (the anchor is the new comment) - the "
                       "reviewed test reads no comment of that function (_code blanks them)")
            continue
        real, fake = mutate(old, path, a, b)
        old._src = fake
        f = run(old)
        old._src = real
        out.append(f"A  {name}: {'KILLED by ' + ', '.join(f) if f else 'SURVIVED'} (the reviewed test)")
    out.append(f"B0 the new test, unmutated (cff1231): failing {run(new) or 'none'}")
    for name, path, a, b in MUT:
        real, fake = mutate(new, path, a, b)
        new._src = fake
        f = run(new)
        new._src = real
        out.append(f"B  {name}: {'KILLED by ' + ', '.join(f) if f else 'SURVIVED'} (the new test)")
    new.SRC = new.STAMP
    new.NATIVE = new.Path(d)
    f = run(new)
    out.append(f"C  the new test with SRC := bfda3c6 (and bfda3c6's pin): failing {f or 'none'}")
print("\n".join(out))
