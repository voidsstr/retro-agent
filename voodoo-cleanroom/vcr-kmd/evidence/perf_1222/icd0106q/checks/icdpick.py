#!/usr/bin/env python3
"""icdpick.py - which ICD would v56k_bench stage, and would its downgrade guard let it (2026-12-22)?
Run under checks/guard.py in the gate's dry run: it imports v56k_bench and reads files, nothing else.

    V56K_CLEANROOM_ICD=<dll> python3 checks/guard.py checks/icdpick.py <want md5 8 hex> <want version>

Prints the path v56k_bench resolved from V56K_CLEANROOM_ICD (_cleanroom_icd: the variable, else this
checkout's voodoo-cleanroom/out build - which the gate must never stage), its md5 and the build tag
v56k_bench reads from it (cleanroom_version), and what icd_downgrade() says about staging it over each
ICD the box can hold during the gate (0.1.100, 0.1.104, 0.1.106-quality). Exit 1 when the path, md5 or
version is not the one wanted, or the guard would refuse the stage (V56K_ALLOW_ICD_DOWNGRADE is not
set by the gate: the guard stays on).
"""
import hashlib
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import v56k_bench as b  # noqa: E402


def main():
    want_md5, want_ver = sys.argv[1], sys.argv[2]
    p = b.CLEANROOM_ICD
    bad = []
    if not os.environ.get("V56K_CLEANROOM_ICD"):
        bad.append("V56K_CLEANROOM_ICD is not set: the bench would stage this checkout's out/ build")
    data = p.read_bytes() if p.is_file() else b""
    md5 = hashlib.md5(data).hexdigest()
    ver = b.cleanroom_version(data) if data else "absent"
    print(f"v56k_bench CLEANROOM_ICD = {p}")
    print(f"  md5 {md5[:8]}  build tag {ver}")
    if not md5.startswith(want_md5):
        bad.append(f"md5 {md5[:8]}, want {want_md5}")
    if ver != want_ver:
        bad.append(f"build tag {ver}, want {want_ver}")
    for on_box in ("0.1.100", "0.1.104", "0.1.106-quality"):
        why = b.icd_downgrade(ver, {r"C:\WINDOWS\system32\retroicd.dll": on_box})
        print(f"  staging it over {on_box:16s}: {'REFUSED - ' + why if why else 'allowed'}")
        if why:
            bad.append(f"the downgrade guard refuses it over {on_box}")
    for x in bad:
        print(f"!!! {x}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
