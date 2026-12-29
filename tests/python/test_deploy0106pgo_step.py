"""The 2026-12-29 deploy of ICD 0.1.106-pgo124h + h5 Glide 094k on .124 (clean-room lane:
`voodoo-cleanroom/vcr-kmd/evidence/perf_1229/deploy0106pgo/`).

Two tools decide what the box ends on, so both refusal paths are pinned:

* `smoke_check.py` keeps the deploy only when every cell has a number, no title's `_a1` is below the
  replaced 0.1.100 + 094g state's lowest A arm less 3 %, and the rows name the DEPLOYED pair (a smoke
  round on any other ICD or Glide must not pass; a round whose rows record neither must not pass).
* `icd_sites.py` finds every copy of our ICD: it refuses a census that missed the system ICD, never
  counts Microsoft's opengl32.dll or a test build outside a games folder as a site.
"""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
STEP = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1229/deploy0106pgo"
CELLS = json.loads((STEP / "cells_smoke.json").read_text())


def _load(name):
    spec = importlib.util.spec_from_file_location(name, STEP / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


SC = _load("smoke_check")


def _log(values):
    return "".join(f"[19:00:{i:02d}]   [{i}/{len(values)}] {lab:14s} quake3:retrogl  1024x768x16  {fps} fps\n"
                   for i, (lab, fps) in enumerate(values, 1))


def _passing():
    return [(c[0], round(SC.FLOOR.get(c[0].rpartition("_")[0], 49.0) + 1.0, 1)) for c in CELLS]


def _rows(icd=None, glide=None):
    icd = SC.WANT_ICD if icd is None else icd
    glide = SC.WANT_GLIDE if glide is None else glide
    return {c[0]: {"icd_md5": icd, "glide3x_md5": glide} for c in CELLS}


def test_doom3_is_not_in_the_smoke_round_and_every_title_starts_warm():
    labels = [c[0] for c in CELLS]
    assert not any(lab.startswith("d3") for lab in labels) and "d3" not in SC.FLOOR
    first = {}
    for c in CELLS:
        first.setdefault(c[1], c[0])
    assert all(v.endswith("_warm") for v in first.values())


def test_floors_are_the_replaced_states_lowest_a_arm_less_three_percent():
    for t, v in SC.A_MIN.items():
        assert SC.FLOOR[t] == round(v * 0.97, 1)
    assert "cs" not in SC.FLOOR


def test_a_full_round_on_the_deployed_pair_passes():
    got, bad, _ = SC.check(_log(_passing()), CELLS, _rows())
    assert not bad and set(got) == {c[0] for c in CELLS}


def test_a_missing_cell_fails():
    _, bad, _ = SC.check(_log([v for v in _passing() if v[0] != "q2_a1"]), CELLS, _rows())
    assert any(b.startswith("q2_a1: no fps") for b in bad)


def test_a_title_below_its_floor_fails():
    vals = [(lab, SC.FLOOR["rt16"] - 0.1 if lab == "rt16_a1" else f) for lab, f in _passing()]
    _, bad, _ = SC.check(_log(vals), CELLS, _rows())
    assert any("rt16_a1" in b and str(SC.FLOOR["rt16"]) in b for b in bad)


def test_a_warm_up_is_never_held_to_a_floor():
    vals = [(lab, 1.0 if lab.endswith("_warm") else f) for lab, f in _passing()]
    _, bad, _ = SC.check(_log(vals), CELLS, _rows())
    assert not bad


def test_a_round_on_the_old_icd_or_old_glide_fails():
    _, bad, _ = SC.check(_log(_passing()), CELLS, _rows(icd="aa5b20e20f4d8e4e973c2073b158aa31"))
    assert any("not the deployed 5599d4d2" in b for b in bad)
    _, bad, _ = SC.check(_log(_passing()), CELLS, _rows(glide="d2c099dcec69fad30b6aace6d3eecf5f"))
    assert any("not the deployed 1a9c053b" in b for b in bad)


def test_rows_that_record_no_md5_at_all_cannot_pass():
    _, bad, notes = SC.check(_log(_passing()), CELLS, _rows(icd="", glide=""))
    assert any("no row of the round records the deployed ICD" in b for b in bad)
    assert any("no row of the round records the deployed Glide" in b for b in bad)
    assert notes


def test_ut99_glide_is_not_judged_on_an_icd():
    rows = _rows()
    for lab in ("ut_warm", "ut_a1"):
        rows[lab]["icd_md5"] = "8912a1388a15a8f6b3a75b6a1a344ee9"     # whatever the row says: not ours to judge
    _, bad, _ = SC.check(_log(_passing()), CELLS, rows)
    assert not bad


def test_icd_sites_selftest():
    r = subprocess.run(["python3", str(STEP / "icd_sites.py"), "--selftest"], capture_output=True, text=True)
    assert r.returncode == 0 and "SELFTEST OK" in r.stdout


def test_icd_sites_census_refusals():
    m = _load("icd_sites")
    ours = b"[voodoo-cleanroom 0.1.100]"
    sites, other = m.classify({r"C:\Games\Quake2Complete\retrogl.dll": ours,
                               r"C:\WINDOWS\system32\opengl32.dll": b"MZ"})
    assert m.census_ok(sites)                      # the system ICD was not found: refused
    assert [o["path"] for o in other] == [r"C:\WINDOWS\system32\opengl32.dll"]
    sites, other = m.classify({m.SYS_ICD: ours, r"C:\pgo\retrogl.dll": ours})
    assert m.census_ok(sites) is None and [s["path"] for s in sites] == [m.SYS_ICD]
    assert other[0]["path"] == r"C:\pgo\retrogl.dll"


def test_the_dry_run_passes_when_the_archived_dlls_are_here():
    pgo = Path.home() / (".retro-fleet/v5-builds/q2once-1223-full/voodoo-cleanroom/vcr-kmd/evidence/"
                         "perf_1223/icd0106pgo/opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll")
    gk = Path.home() / ".retro-fleet/v5-builds/glide094k/glide3x_h5_094k_c_1a9c053b.dll"
    if not (pgo.is_file() and gk.is_file()):
        pytest.skip("SKIPPED LOUDLY: the archived 0.1.106-pgo124h / 094k DLLs are not on this host")
    r = subprocess.run(["bash", str(STEP / "run_deploy.sh")], env={"DRY": "1", "PATH": "/usr/bin:/bin",
                       "HOME": str(Path.home())}, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and r.stdout.rstrip().endswith("DRY RUN OK"), r.stdout + r.stderr
