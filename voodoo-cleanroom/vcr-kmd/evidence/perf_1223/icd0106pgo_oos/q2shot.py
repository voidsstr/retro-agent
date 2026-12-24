#!/usr/bin/env python3
r"""q2shot.py - ONE Quake II frame for the out-of-sample PGO step (clean-room lane, 2026-12-24): v56k_shots.py
unchanged, in this process, with the game's own log kept beside the picture.

    q2shot.py <v56k_shots.py's own arguments...>      (--outdir is required)

The step runs it as
    V56K_CLEANROOM_ICD=<arm dll> python3 q2shot.py --host 192.168.1.124 --configs 5 --games quake2 \
        --res 1024x768 --depth 16 --no-reboot --stack retrogl [--env FX_LOD_BIAS=1] --outdir shots_q2/<label>

v56k_shots.py photographs the END of demo1.dm2 (Q2Shot: timedemo 1, `nextserver` runs the screenshot once
the demo has played to its last, static frame) at the q2_16 cell's mode and saves
quake2_1024x768x16_cfg5_4chip-noaa.tga and .png in --outdir. It reads the game's log (baseq2\qconsole.log)
to check our ICD drew (Quake2Cleanroom.verify_driver) and keeps nothing of it. This wraps that one call:
the log it is handed is written to <outdir>/game.log first, so oossum.py can check the build tag in it
(GL_VERSION ... [voodoo-cleanroom <tag>]) against the label's arm, as pgosum.py does for trishot.py's
game.log. Nothing else changes: the same classes, the same calls, the same box contact (v56k_shots' own:
HWPROFILE for the Glide key, the Glide-key read, a REGWRITE + REGREAD of SSTH3_SLI_AA_CONFIGURATION = 5 -
the value the step's cfg 5 rounds set already -, a glideprobe board check, the capture). With --no-reboot
it never reboots. Exit status: v56k_shots.py's (0 whatever it captured - the step reads its
"N capture(s) of M attempted" line).

WHAT IT CANNOT SEE: an engine screenshot reads the frame BEFORE the DAC's colour table (CLAUDE.md, "SEE
WHAT THE MONITOR GETS") - a colour-table fault is invisible here. The A/B compares two builds of one
ICD source drawing one frame; both go through the same colour table.
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
SHOTS = REPO / "scripts" / "benchmarks" / "v56k_shots.py"


def load_shots():
    """v56k_shots as it runs: its import loads its own v56k_bench (_load_bench)"""
    sys.path.insert(0, str(SHOTS.parent))
    spec = importlib.util.spec_from_file_location("v56k_shots", SHOTS)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["v56k_shots"] = mod
    spec.loader.exec_module(mod)
    return mod


def keep_log(shots, outdir):
    """Q2ShotRetrogl.verify_driver wrapped: the raw log it is handed goes to <outdir>/game.log, then the
    real check runs and its answer is returned unchanged"""
    cls = shots.Q2ShotRetrogl
    real = cls.verify_driver

    def verify_driver(self, raw):
        outdir.mkdir(parents=True, exist_ok=True)
        (outdir / "game.log").write_bytes(raw.encode("latin-1", "replace"))
        return real(self, raw)

    verify_driver.plain = real
    cls.verify_driver = verify_driver
    return verify_driver


def outdir_of(argv):
    for i, a in enumerate(argv):
        if a == "--outdir" and i + 1 < len(argv):
            return Path(argv[i + 1])
        if a.startswith("--outdir="):
            return Path(a.split("=", 1)[1])
    return None


def selftest(work):
    """no network: the wrapper on v56k_shots' real class - a log naming each arm is kept in game.log and
    the real check's answer comes back unchanged; a log naming no voodoo-cleanroom build is kept too and
    refused, as v56k_shots would refuse it"""
    import re
    work = Path(work)
    shots = load_shots()
    bad = []
    for tag in ("0.1.106", "0.1.106-pgo124h"):
        d = work / tag
        keep_log(shots, d)
        raw = ("------- console log -------\nGL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.62 Voodoo5 6000"
               f" (tm)\nGL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {tag}]\n")
        ok, why = shots.Q2ShotRetrogl().verify_driver(raw)
        kept = (d / "game.log").read_bytes() if (d / "game.log").is_file() else b""
        got = re.findall(rb"\[voodoo-cleanroom ([^\]]+)\]", kept)
        print(f"SELFTEST log naming {tag}: verify_driver {ok!r} {why!r}; game.log {len(kept)} B, tag "
              f"{got[-1].decode() if got else None!r}")
        if not ok or not got or got[-1].decode() != tag:
            bad.append(tag)
        shots.Q2ShotRetrogl.verify_driver = shots.Q2ShotRetrogl.verify_driver.plain
    d = work / "foreign"
    keep_log(shots, d)
    ok, why = shots.Q2ShotRetrogl().verify_driver("GL_RENDERER: 3Dfx/Voodoo5 (tm)/4 TMUs/32 MB/3DNow!\n")
    kept = (d / "game.log").read_bytes() if (d / "game.log").is_file() else b""
    print(f"SELFTEST a log naming no voodoo-cleanroom build: verify_driver {ok!r}; game.log {len(kept)} B")
    if ok or not kept:
        bad.append("foreign")
    print("SELFTEST " + ("ok" if not bad else f"FAILED: {bad}"))
    return 1 if bad else 0


def main(argv):
    if argv[1:2] == ["--selftest"]:
        return selftest(argv[2] if len(argv) > 2 else "q2shot_selftest")
    out = outdir_of(argv[1:])
    if out is None:
        print("!!! q2shot: --outdir is required (game.log is written there)")
        return 2
    shots = load_shots()
    keep_log(shots, out)
    sys.argv = [str(SHOTS)] + list(argv[1:])
    shots.main()          # ends in SystemExit with v56k_shots.py's own status
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
