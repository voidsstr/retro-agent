"""Offline: every title x lane's launch batch, prepare() call sequence and effective-driver
record, old bench (df13f1a3) vs new (benchfix-ue1). No network: a fake in-memory agent."""
import asyncio, importlib.util, inspect, json, re, sys
from pathlib import Path

REPO = Path("/home/voidsstr/development/retro-agent/.claude/worktrees/benchfix-ue1")
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(REPO))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


old = load("v56k_bench_old", Path(sys.argv[1]))
new = load("v56k_bench", REPO / "scripts/benchmarks/v56k_bench.py")

# no real waiting: sleeps return at once and the clock jumps 1 s per read, so a deadline loop
# in a prepare() ends after a few turns instead of spinning for its real duration
import time as _time
_clock = [1_000_000.0]
def _fake_time():
    _clock[0] += 1.0
    return _clock[0]
async def _no_sleep(*a, **k):
    return None
asyncio.sleep = _no_sleep
_time.sleep = lambda *a, **k: None
_time.time = _fake_time
_time.monotonic = _fake_time


class Box:
    def __init__(self):
        self.calls = []
        self.files = {}

    async def download(self, p):
        self.calls.append(("download", p))
        return self.files.get(p, b"[Engine.Engine]\r\nGameRenderDevice=x\r\n[Engine.Input]\r\nF9=a\r\nF10=b\r\n")

    async def upload(self, p, d):
        self.calls.append(("upload", p, d if isinstance(d, str) else bytes(d)[:4096]))
        self.files[p] = d.encode("latin-1") if isinstance(d, str) else bytes(d)

    async def exec_(self, c, timeout=90):
        self.calls.append(("exec", c))
        if "V56K-CFG-PRESENT" in c:
            return "V56K-CFG-ABSENT\r\n"
        if "(for %I" in c:
            return "123\r\n"
        return "yes\r\n" if "(echo yes)" in c else ""

    async def text(self, c, timeout=60):
        self.calls.append(("text", c))
        if c.startswith("REGREAD") and "OpenGLDrivers" in c:
            if c.rstrip().endswith("OpenGLDrivers"):
                return json.dumps({"subkeys": ["3dfx"]})
            return json.dumps({"values": [{"name": "DLL", "data": "retroicd.dll"}]})
        if c.startswith("DIRLIST"):
            return "[]"
        return "OK"

    async def cmd(self, c, timeout=60):
        self.calls.append(("cmd", c))
        return 0, "[]"


APIS = [None, "glide", "glide+ours", "opengl", "opengl+ours", "d3d", "d3d+ours", "retrogl",
        "allours", "ours", "openglv5ours", "minigl", "3dfxgl", "stock"]
env = {"FX_GLIDE_SWAPINTERVAL": "0", "SSTH3_SLI_AA_CONFIGURATION": "5"}
same = diff = 0
diffs = []
for key in sorted(new.TITLES):
    for api in APIS:
        try:
            tn = new.TITLES[key](api) if api else new.TITLES[key]()
            to = old.TITLES[key](api) if api else old.TITLES[key]()
        except (Exception, SystemExit):
            continue
        lane = f"{key}:{api}"
        # launch batch
        sig = inspect.signature(tn.launch_bat)
        args = (1024, 768, 16, env) if len(sig.parameters) == 4 else (env,)
        try:
            bn = tn.launch_bat(*args)
        except Exception as e:
            bn = f"EXC {type(e).__name__}"
        try:
            bo = to.launch_bat(*args)
        except Exception as e:
            bo = f"EXC {type(e).__name__}"
        # prepare() call sequence
        def prep(t, mod):
            b = Box()
            try:
                asyncio.run(asyncio.wait_for(t.prepare(b, 1024, 768, 16, dict(env)), 20))
                r = "ok"
            except Exception as e:
                r = f"EXC {type(e).__name__}: {str(e)[:60]}"
            mod.STAGED_LOCAL_GLIDE.clear()
            return r, b.calls
        rn, cn = prep(tn, new)
        ro, co = prep(to, old)
        # effective drivers
        def eff(t, mod):
            b = Box()
            try:
                return asyncio.run(mod.collect_effective_drivers(b, t)), b.calls
            except Exception as e:
                return f"EXC {type(e).__name__}", b.calls
        en, ecn = eff(tn, new)
        eo, eco = eff(to, old)
        if isinstance(en, dict):
            en_cmp = {k: v for k, v in en.items() if k != "glide3x_source"}
        else:
            en_cmp = en
        ue1_glide = getattr(tn, "api", None) == "glide" and hasattr(tn, "g2on3_plan")
        parts = {"bat": bn == bo, "prep_result": rn == ro, "prep_calls": cn == co,
                 "eff": en_cmp == eo and ecn == eco,
                 "eff_extra_key": isinstance(en, dict) and "glide3x_source" in en}
        if all(v for k, v in parts.items() if k != "eff_extra_key") and not parts["eff_extra_key"]:
            same += 1
        else:
            diff += 1
            diffs.append((lane, ue1_glide, {k: v for k, v in parts.items()}))
print(f"lanes compared: {same + diff}; identical: {same}; different: {diff}")
for lane, ue1g, parts in diffs:
    print(f"  {lane:32s} ue1-glide={ue1g}  {parts}")

# the exact difference on the UE1 GlideDrv lanes: the batch lines and the prepare() calls
import difflib
for key in ("ut", "ut99", "unrealgold", "deusex"):
    for api in ("glide", "glide+ours"):
        tn, to = new.TITLES[key](api), old.TITLES[key](api)
        bn, bo = tn.launch_bat(env).split("\r\n"), to.launch_bat(env).split("\r\n")
        added = [l for l in difflib.ndiff(bo, bn) if l[:1] in "+-"]
        def calls(t, mod):
            b = Box()
            try:
                asyncio.run(asyncio.wait_for(t.prepare(b, 1024, 768, 16, dict(env)), 20))
            except Exception as e:
                b.calls.append(("raised", type(e).__name__))
            mod.STAGED_LOCAL_GLIDE.clear()
            return [c[:2] for c in b.calls]
        cn, co = calls(tn, new), calls(to, old)
        cdiff = [l for l in difflib.ndiff([repr(c) for c in co], [repr(c) for c in cn]) if l[:1] in "+-"]
        print(f"{key}:{api}  batch {added}")
        print(f"{' ' * len(key + api)}   prepare {cdiff}")
