#!/usr/bin/env python3
"""d1check.py - the box-state checks around run_delta1.sh (read-only, except retroicd_box_original.dll here).

  pre   refuse (exit 1) unless .124 answers a PING and is in the state skip95 ran in, AA aside:
        Diag\\SliAA 0, SliAALive 0, SliPersistAll 0, Glide's SSTH3_SLI_AA_CONFIGURATION 5 in both
        keys (the Quincunx batch's rounds disarm themselves; anything else means one did not finish),
        system32 Glide d2c099dc, no Glide/OpenGL game or DOOM 3 running, and system32\\retroicd.dll
        one of the two builds this work knows (0.1.94 679f8c11, 0.1.95 67f20412). d3shots_spots.py
        puts retroicd_box_original.dll back after every run, so that copy is made to match what the
        box carries now - a 0.1.95 release deployed before this runs is not undone by it.
  post  read system32\\retroicd.dll back against retroicd_box_original.dll, and Diag again.
"""
import asyncio
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "benchmarks"))
import v56k_aa_round as R  # noqa: E402  (DIAG, GLIDE_SVC_KEY, text, cmd, read_diag, glide_class_key, ...)

HOST = "192.168.1.124"
SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
SYS_GLIDE = r"C:\WINDOWS\system32\glide3x.dll"
KNOWN_ICD = {"679f8c11698314beb68d59cc5643b8fb": "0.1.94", "67f20412c8ed3349478358ddf233d6e5": "0.1.95"}
GLIDE_WANT = "d2c099dc"
ORIG = HERE / "retroicd_box_original.dll"


async def download(path):
    st, d = await R.cmd(HOST, f"DOWNLOAD {path}", timeout=120)
    return d


async def pre():
    bad = []
    if not await R.alive(HOST, tries=3):
        print("!!! .124 does not answer a PING")
        return 1
    diag = await R.read_diag(HOST)
    for k in ("SliAA", "SliAALive", "SliPersistAll"):
        if R.as_int(diag.get(k, 0)):
            bad.append(f"Diag\\{k} = {diag.get(k)}")
    svc = R.diag_values(await R.text(HOST, f"REGREAD HKLM {R.GLIDE_SVC_KEY}")).get("SSTH3_SLI_AA_CONFIGURATION")
    cls_key = await R.glide_class_key(HOST)
    cls = R.diag_values(await R.text(HOST, f"REGREAD HKLM {cls_key}")).get("SSTH3_SLI_AA_CONFIGURATION")
    for where, v in (("service key", svc), ("class key", cls)):
        if v is not None and str(v).strip() != "5":
            bad.append(f"Glide SSTH3_SLI_AA_CONFIGURATION = {v} in the {where}")
    glide = hashlib.md5(await download(SYS_GLIDE)).hexdigest()
    if not glide.startswith(GLIDE_WANT):
        bad.append(f"system32 glide3x.dll is {glide[:8]}, not {GLIDE_WANT} (what skip95 ran on)")
    running = sorted({p for p in await R.procs(HOST) if p.lower() in R.GLIDE_APPS or p.lower() == "doom3.exe"})
    if running:
        bad.append(f"running: {', '.join(running)}")
    icd_bytes = await download(SYS_ICD)
    icd = hashlib.md5(icd_bytes).hexdigest()
    if icd not in KNOWN_ICD:
        bad.append(f"system32 retroicd.dll is {icd[:8]}, neither 0.1.94 nor 0.1.95")
    print(f"pre: SliAA={diag.get('SliAA')} SliAALive={diag.get('SliAALive')} glide cfg svc={svc} class={cls} "
          f"glide {glide[:8]} icd {icd[:8]} ({KNOWN_ICD.get(icd, '?')})")
    if bad:
        for b in bad:
            print("!!! " + b)
        return 1
    have = hashlib.md5(ORIG.read_bytes()).hexdigest() if ORIG.exists() else None
    if have != icd:
        ORIG.write_bytes(icd_bytes)
        print(f"retroicd_box_original.dll: {have and have[:8]} -> {icd[:8]} (what the box carries now)")
    return 0


async def post():
    icd = hashlib.md5(await download(SYS_ICD)).hexdigest()
    want = hashlib.md5(ORIG.read_bytes()).hexdigest()
    diag = await R.read_diag(HOST)
    print(f"post: system32 retroicd.dll {icd[:8]} ({KNOWN_ICD.get(icd, '?')}), kept copy {want[:8]}; "
          f"SliAA={diag.get('SliAA')} SliAALive={diag.get('SliAALive')}")
    if icd != want:
        print("!!! the box's ICD is not the one it had before this run")
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("pre", "post"):
        raise SystemExit(__doc__)
    raise SystemExit(asyncio.run(pre() if sys.argv[1] == "pre" else post()))
