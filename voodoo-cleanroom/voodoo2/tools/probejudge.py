#!/usr/bin/env python3
"""probejudge.py - the verdict of plans/xport2_probe.json (the review of 2026-12-23, R1 4): did the
fork's _fxV2XGetTransport@4 answer on a real init on the real board, with no packet written?

    python3 tools/probejudge.py results/batch_<stamp>_xport2_probe [--cand MD5] [--json out.json]

The probe is mglx at MGLX_TRANSPORT=2 over the xport glide2x (91c78e4a, fork voodoo2-g3-xport2
2c02e4c): mglx looks the transport up, calls it and checks it as step C does, logs one line per
context - "pkt: step B - MGLX_TRANSPORT=2 (probe): transport ABI .., .. bytes, flags 0x.., serial
.., paramMask 0x.., cullStripHdr 0x.., vertexBytes .., fifoRoom .., fifoPtr .., CMDFIFO mode as
step C needs; nothing written" (minigl/src/emit_pkt.c) - and stays at step B.

PASS needs every check: the batch ran whole and the box was read back as the plan wants
(summary.json box_final); every mglx run's log proves no packet (v2run.mglx_packet_proof: whole,
step B only, pkt counters 0) and has no '!!!' line; the probe cell staged the xport glide2x (its
md5, and v2run's step_c_guard saw the transport export) with MGLX_TRANSPORT=2 and no
FX_V2_CMD_TRANSPORT; and each probe line says ABI 1, 44 bytes, flags 0 (vertex continuation off,
as 2c02e4c builds it), a paramMask inside bits 21:10 (SSTCP_PKT3_PMASK, the fork's shift 10), a
cullStripHdr that carries that mask and packet type 3, a vertex size of whole words from 8 to 60
bytes, room in the FIFO and a FIFO pointer that is not 0. A NULL answer ("pkt: step B -
_fxV2XGetTransport@4(1) returned NULL ...") is no probe line and FAILs. Proven by a PASS: the transport answers on this board
with the layout step C would use. Not proven: that any packet step C writes is right (the 86Box
VM's step C, then the attended plans). Exit 0 PASS, 1 FAIL, 2 unreadable.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(HERE)
sys.path.insert(0, V2)
import gate     # noqa: E402  (load_batch, glide2x_md5, box_final_problems, v2run)

CAND_MD5 = "91c78e4aef8adf72ede5a15063f5ec2b"    # results/xport2_1223/out/glide2x_v2.dll, 2c02e4c
PMASK_BITS = 0x003FFC00                          # bits 21:10: SSTCP_PKT3_PMASK << 10 in the fork
ABI, SIZE = 1, 44                                # minigl/src/fxv2x.h FXV2X_ABI, the struct's size


def probe_line_problems(p):
    """why one parsed probe line (v2run.mglx_probe) is not what step C would need; [] when it is"""
    bad = []
    if p["abi"] != ABI or p["size"] != SIZE:
        bad.append("ABI %d, %d bytes (want %d, %d)" % (p["abi"], p["size"], ABI, SIZE))
    if p["flags"] != 0:
        bad.append("flags 0x%x (2c02e4c is built without vertex continuation: want 0)" % p["flags"])
    pm, hdr = p["paramMask"], p["cullStripHdr"]
    if pm & ~PMASK_BITS or not pm:
        bad.append("paramMask 0x%08x outside bits 21:10, or empty" % pm)
    # gglide.c _grUpdateTriPacketHdr: (sMode << 22) | paramMask | SSTCP_PKT3 - the command and the
    # vertex count (bits 9:3) are filled in per packet, so they are 0 here
    if (hdr & PMASK_BITS) != pm or (hdr & 7) != 3 or hdr & 0x3F8:
        bad.append("cullStripHdr 0x%08x does not carry paramMask 0x%08x with packet type 3" % (hdr, pm))
    if p["vertexBytes"] % 4 or not 8 <= p["vertexBytes"] <= 60:
        bad.append("vertexBytes %d (whole words, 8 to 60)" % p["vertexBytes"])
    if p["fifoRoom"] <= 0:
        bad.append("fifoRoom %d" % p["fifoRoom"])
    if not p["fifoPtr"]:
        bad.append("fifoPtr 0")
    return bad


def verdict(batch, cand=CAND_MD5):
    checks = []

    def check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    summ, cells = batch["summary"], batch["cells"]
    check("batch ran whole", not summ.get("stopped") and cells,
          "stopped: %s" % summ.get("stopped") if summ.get("stopped") else "%d cells" % len(cells))
    bfp = gate.box_final_problems(summ)
    check("box put back", not bfp, "; ".join(bfp[:4]) if bfp else
          "after the last cell the game folder read back as it should be (summary.json box_final)")
    mg = [c for c in cells if "mglx_log" in c["res"] or c["res"].get("mglx")]
    bad_pk, bang = [], []
    for c in mg:
        ok, why, _ = gate.v2run.mglx_packet_proof(c["mglx_log"], c["res"].get("mglx_emitter"))
        if not ok:
            bad_pk.append("%s: %s" % (c["row"].get("label"), why))
        bang += ["%s: %s" % (c["row"].get("label"), x) for x in (c["res"].get("unverified") or [])]
        if c["mglx_log"] is not None:
            _, lines = gate.v2run.mglx_log_checks((c["res"].get("mglx") or {}).get("expected") or "",
                                                 c["mglx_log"])
            bang += ["%s: %s" % (c["row"].get("label"), x) for x in lines]
    check("no packet", mg and not bad_pk, "; ".join(bad_pk[:4]) if bad_pk else
          ("%d mglx run(s): every log proves no packet" % len(mg) if mg else "no mglx run in the batch"))
    check("no !!!", not bang, "; ".join(bang[:6]) if bang else "no unverified line, no '!!!' in any mglx log")
    probe = [c for c in mg if gate.v2run.env_value(list((c["res"].get("env") or {}).items()),
                                                    "MGLX_TRANSPORT") == "2"]
    bad_cell = []
    for c in probe:
        lab = c["row"].get("label")
        if gate.glide2x_md5(c["res"]) != cand:
            bad_cell.append("%s: glide2x %s, not %s" % (lab, gate.glide2x_md5(c["res"]), cand[:8]))
        g = c["res"].get("step_c_guard") or {}
        if not g.get("transport_exports"):
            bad_cell.append("%s: v2run saw no transport export in the glide2x it staged" % lab)
        if "FX_V2_CMD_TRANSPORT" in {k.upper() for k in (c["res"].get("env") or {})}:
            bad_cell.append("%s: FX_V2_CMD_TRANSPORT set - the probe must see the transport" % lab)
    check("the probe cell", probe and not bad_cell, "; ".join(bad_cell) if bad_cell else
          ("%s: mglx at MGLX_TRANSPORT=2 over %s, the transport export seen" % (
              ", ".join(c["row"].get("label") for c in probe), cand[:8]) if probe else
           "no mglx run at MGLX_TRANSPORT=2"))
    lines, bad_line = [], []
    for c in probe:
        got = c["res"].get("mglx_probe")
        if got is None:
            got = gate.v2run.mglx_probe(c["mglx_log"])
        if not got:
            bad_line.append("%s: no probe line (the transport returned NULL, or mglx did not look)"
                            % c["row"].get("label"))
        for p in got:
            lines.append(p)
            bad_line += ["%s: %s" % (c["row"].get("label"), x) for x in probe_line_problems(p)]
    check("the transport's answer", probe and lines and not bad_line, "; ".join(bad_line[:6]) if bad_line else
          "%d probe line(s): ABI 1, 44 bytes, flags 0, paramMask/cullStripHdr/vertexBytes as step C needs; "
          "first: paramMask 0x%08x, cullStripHdr 0x%08x, vertexBytes %d, fifoRoom %d, serial %d" % (
              len(lines), lines[0]["paramMask"], lines[0]["cullStripHdr"], lines[0]["vertexBytes"],
              lines[0]["fifoRoom"], lines[0]["serial"]) if lines else "no probe line")
    return {"pass": all(c["ok"] for c in checks), "checks": checks, "probe": lines, "cand": cand,
            "batch": os.path.basename(os.path.normpath(batch["dir"])), "host": summ.get("host")}


def render(v, bdir=""):
    out = ["zero-packet probe (plans/xport2_probe.json) - %s" % bdir]
    for c in v["checks"]:
        out.append("  %-24s %s  %s" % (c["name"], "ok  " if c["ok"] else "FAIL", c["detail"]))
    out.append("VERDICT %s" % ("PASS" if v["pass"] else "FAIL"))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("batch")
    ap.add_argument("--cand", default=CAND_MD5)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    try:
        batch = gate.load_batch(a.batch)
    except (OSError, ValueError) as e:
        print("cannot read %s: %s" % (a.batch, e))
        return 2
    v = verdict(batch, a.cand)
    print(render(v, a.batch))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(v, f, indent=1)
    return 0 if v["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
