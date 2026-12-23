#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""pktcost.py - step C's packet mix and its cost on the P54C (plan section 3.3, WP8/WP12).
Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.

  pktcost.py mix  <g2rec.log> [--from-frame N] [--json out.json]
      The packet layouts of a step C run, read from g2rec's fake-transport log ("@pkt3" lines,
      "@swap" frame ends): per layout its words a vertex, the body that writes it as mglx is
      built (x87 for the 7- and 9-word layouts the asm takes, c for the rest), and its
      packets (by command), vertices and FIFO words a frame. --from-frame: the first frame to
      count (q2pkt.sh passes the first timedemo frame); the frame after the last @swap (the
      shutdown) is never counted.

  pktcost.py p5   <objdump -d of pkttime.full.exe> <pkttime trace> [--drain C] [--json out.json]
      The P5 model (p5model.py) over the instruction trace pkttime.exe wrote (trace mode):
      per pass (UA/UC unpacked colour, PA/PC packed; UC and PC with MGLX_EMIT=c) and layout,
      the clocks a call and a vertex, with and without the FIFO's two write buffers (--drain:
      clocks a word, 7.56 by WP13), least-squares fits, the x87 bodies' own clocks against
      plan 3.3's hand estimates, and the "twins": the share of an unpacked layout's vertices
      the asm takes in its packed form, and what an unpacked x87 body would save on them.

  pktcost.py pkttime <pkttime report> [--json out.json]
      pkttime's timed report (RDTSC on the machine that ran it) as the same per-pass,
      per-layout rows. Its cpu line says whose clocks they are: family 5 is a P54C; anything
      else (Wine on the dev host) is labelled NOT A P54C wherever it is used.

  pktcost.py cost <mix.json> <rates.json> [--twins p5.json] [--json out.json]
      Clocks a frame for step C's emitter over the mix: each layout's vertices a frame times
      its clocks a vertex from <rates.json> (a 'p5' or a 'pkttime' JSON), for four cases: as
      built (pass UA), the C body everywhere (UC), an x87 body for every unpacked layout (the
      missing 10-word body priced from its packed twin: UA - PA on the batches the asm takes,
      less 3 colour words at TWIN_EXTRA a vertex, with the share from --twins or the p5 file
      itself), and the packed form as built (PA, for scale). Then the decision rule: the
      unpacked x87 body pays when it saves at least GAIN_SHARE of the reference frame (.243,
      MiniGL 1.48 over cff8df2d, 30.2 fps at 166 MHz).

Every number this prints is labelled: "est" (the P5 timing tables, nothing timed), "trace" (the
P5 model over an instruction trace of the real bodies), "tsc" (timed by pkttime). None of it
reads or writes a fleet machine.
"""
import argparse
import json
import re
import sys
from collections import defaultdict

PKT_RE = re.compile(r"^@pkt3 hdr=0x([0-9a-f]+) cmd=(\w+) k=(\d+) words=(\d+) pmask=0x([0-9a-f]+) pc=(\d)")
SWAP_RE = re.compile(r"^@swap (\d+) ")

# paramMask bits (spec 5.69, mgl_transport.h)
B_RGB, B_A, B_Z, B_WB, B_W0, B_ST0, B_W1, B_ST1, B_PC = 10, 11, 12, 13, 14, 15, 16, 17, 28


def words_of(pm):
    """the packet words of a vertex and their names, in packet order (spec 11.3.6)"""
    pc = pm >> B_PC & 1
    names = ["X", "Y"]
    if pc and pm >> B_RGB & 1:
        names.append("ARGB" if pm >> B_A & 1 else "RGB")       # one packed word
    else:
        if pm >> B_RGB & 1:
            names += ["R", "G", "B"]
        if pm >> B_A & 1:
            names.append("A")
    for bit, nm in ((B_Z, ["Z"]), (B_WB, ["Wb"]), (B_W0, ["W0"]), (B_ST0, ["S0", "T0"]),
                    (B_W1, ["W1"]), (B_ST1, ["S1", "T1"])):
        if pm >> bit & 1:
            names += nm
    return names


def asm_body(pm):
    """the body mglx as built writes this layout with (emit_pkt.c pk_layout's asm_id: 7 or 9
    words, X Y C Z Wb S0 T0 [S1 T1], C one word - packed colour or the alpha float), ignoring
    the per-batch conditions (flat shading, quads go to the C body)"""
    w = words_of(pm)
    head = w[:2] == ["X", "Y"] and len(w) in (7, 9) and w[2] in ("ARGB", "RGB", "A")
    tail = w[3:] == (["Z", "Wb", "S0", "T0"] if len(w) == 7 else ["Z", "Wb", "S0", "T0", "S1", "T1"])
    return "x87" if head and tail else "c"


def packed_twin(pm):
    """the same layout in the packed colour form: what GLIDE_PACKED_RGB=1 sends for the state
    that gives pm unpacked (bit 28 with RGB; alpha folds into the colour word)"""
    if pm >> B_RGB & 1:
        return pm | 1 << B_PC
    return pm


def mix(path, from_frame=1):
    """the layouts of the frames from_frame .. the last @swap: a frame's packets are counted
    when its swap is seen, so the packets after the last swap (the shutdown) never are"""
    frame = 1
    lay = defaultdict(lambda: {"packets": defaultdict(int), "vertices": 0, "words": 0})
    cur = []                          # this frame's packets: (pm, w, cmd, k)
    last_swap = 0
    with open(path, "r", errors="replace") as f:
        for ln in f:
            if not ln or ln[0] != "@":
                continue
            if ln.startswith("@pkt3 "):
                if frame < from_frame:
                    continue
                m = PKT_RE.match(ln)
                if not m:
                    raise SystemExit("an @pkt3 line does not parse: %r" % ln[:120])
                cur.append((int(m.group(5), 16), int(m.group(4)), m.group(2), int(m.group(3))))
            elif ln.startswith("@swap "):
                m = SWAP_RE.match(ln)
                if m:
                    last_swap = int(m.group(1))
                    for pm, w, cmd, k in cur:
                        L = lay[(pm, w)]
                        L["packets"][cmd] += 1
                        L["vertices"] += k
                        L["words"] += 1 + k * w
                    cur = []
                    frame = last_swap + 1
    nframes = max(0, last_swap - from_frame + 1)
    if nframes <= 0:
        raise SystemExit("no frame from %d on (%d swaps in %s)" % (from_frame, last_swap, path))
    rows = []
    for (pm, w), L in lay.items():
        rows.append({"pmask": "0x%08x" % pm, "words": w, "layout": " ".join(words_of(pm)),
                     "packed": bool(pm >> B_PC & 1), "body": asm_body(pm),
                     "packed_twin": "0x%08x" % packed_twin(pm),
                     "twin_words": len(words_of(packed_twin(pm))),
                     "twin_body": asm_body(packed_twin(pm)),
                     "packets": dict(L["packets"]), "vertices": L["vertices"], "fifo_words": L["words"]})
    if len(words_of(0)) != 2:
        raise AssertionError
    for r in rows:
        if len(words_of(int(r["pmask"], 16))) != r["words"]:
            raise SystemExit("layout %s: g2rec says %d words, the mask names %d" %
                             (r["pmask"], r["words"], len(words_of(int(r["pmask"], 16)))))
    rows.sort(key=lambda r: -r["vertices"])
    tot_v = sum(r["vertices"] for r in rows) or 1
    for r in rows:
        r["per_frame"] = {"packets": sum(r["packets"].values()) / nframes,
                          "tris": r["packets"].get("tris", 0) / nframes,
                          "start": r["packets"].get("start", 0) / nframes,
                          "cont": r["packets"].get("cont", 0) / nframes,
                          "vertices": r["vertices"] / nframes, "fifo_words": r["fifo_words"] / nframes}
        r["vertex_share"] = r["vertices"] / tot_v
    return {"log": path, "from_frame": from_frame, "frames": nframes, "last_swap": last_swap,
            "layouts": rows,
            "per_frame": {"packets": sum(sum(r["packets"].values()) for r in rows) / nframes,
                          "vertices": sum(r["vertices"] for r in rows) / nframes,
                          "fifo_words": sum(r["fifo_words"] for r in rows) / nframes}}


def mix_text(m):
    out = ["packet mix: %s, frames %d..%d (%d frames)" % (m["log"], m["from_frame"], m["last_swap"],
                                                       m["frames"]),
           "a frame: %.1f packets, %.1f vertices, %.1f FIFO words" %
           (m["per_frame"]["packets"], m["per_frame"]["vertices"], m["per_frame"]["fifo_words"]),
           "%-11s %5s %-4s %-31s %8s %8s %8s %8s %9s %6s  %s" %
           ("paramMask", "words", "body", "layout", "pkts/fr", "tris", "start", "cont", "verts/fr",
            "share", "packed twin (words, body)")]
    for r in m["layouts"]:
        pf = r["per_frame"]
        out.append("%-11s %5d %-4s %-31s %8.1f %8.1f %8.1f %8.1f %9.1f %5.1f%%  %s (%d, %s)" %
                   (r["pmask"], r["words"], r["body"], r["layout"], pf["packets"], pf["tris"],
                    pf["start"], pf["cont"], pf["vertices"], 100 * r["vertex_share"],
                    r["packed_twin"], r["twin_words"], r["twin_body"]))
    by = defaultdict(float)
    for r in m["layouts"]:
        by[r["body"]] += r["per_frame"]["vertices"]
    out.append("vertices a frame by body as built: " +
               ", ".join("%s %.1f" % (b, v) for b, v in sorted(by.items())))
    return "\n".join(out)


# ---- the cost table (P5 estimates; every row says where it comes from) -------------------
#
# x87 bodies, packed (emit_x87.S's header; plan 3.3 "As built", WP8 review 2026-12-23):
#   VTX fast 181 (7 words) / 204 (9) clocks a vertex; triangle control 40 (TRIS) / 26 (strip or
#   fan, continued), 68 / 61 with mglx's cull test (on in Quake II); a call's setup and exit
#   ~70-85 clocks; the flush: the records still held when a packet ends, stored back to back at
#   7.56 clocks a word (21/27 words for a start or TRIS packet, 7/9 for a continued one).
# The FIFO: 7.56 clocks a word back to back, 1.64 exposed when spread between x87 work (WP13,
# .243, 2026-12-22). In-packet words of the x87 bodies are spread (1.64 is inside the 181/204
# estimates' "two write buffers"; not added again).
BUS_B2B = 7.56
BUS_SPREAD = 1.64
TABLE = {
    "x87_vtx": {7: 181.0, 9: 204.0},
    "x87_call": (70.0, 85.0),
}
TWIN_EXTRA = 2.0 + BUS_SPREAD     # an unpacked x87 body's colour word more than its packed twin:
                                 # a load and a store (paired, 2) and the word's exposed bus cost
GAIN_SHARE = 0.03                # write the unpacked x87 body when it saves this much of a frame
MHZ = 166.0                      # .243's P54C
FPS_REF = 30.2                   # .243 demo1 640x480 renderer only, Kingpin MiniGL 1.48 over
                                 # cff8df2d (results/iter1222: 30.200 fps, sound off)
PASSES = ("UA", "UC", "PA", "PC")
PASS_FORM = {"UA": "unpacked", "UC": "unpacked", "PA": "packed", "PC": "packed"}
PASS_C = {"UC", "PC"}            # MGLX_EMIT=c: the C body for every layout
SKIP_FUNCS = ("_pt_one.isra.0", "_pt_one", "_tr_put")


def body_of(pass_, pm):
    return "c" if pass_ in PASS_C else asm_body(pm)


def fifo_store(i):
    """a store into the FIFO: the C body's word loop (pk_put: d[i] = u) or an x87 body's drain
    through EDI (emit_x87.S: DR and the flush). Packet headers are not counted (one a packet)."""
    if not i.store or i.mn != "mov":
        return False
    if i.func == "_pk_put":
        return "*4]" in i.ops[0]
    return i.func.startswith("_mgl_pkt_x87_") and i.base == "edi"


def lsq(xs, ys):
    """least squares y = a + b x: (a, b), or (None, None) with fewer than 3 distinct x"""
    n = len(xs)
    if n < 3 or len(set(xs)) < 3:
        return None, None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return my - b * mx, b


def p5(dis_text, trace, idx, drain=BUS_B2B):
    """the P5 model (p5model.py) over pkttime's trace: per pass and layout"""
    here = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import p5model
    ins = p5model.load_disasm(dis_text)
    calls = p5model.read_trace(trace)
    index = p5model.read_index(idx)
    out = {"calls_traced": len(calls), "unindexed": 0, "rows": []}
    res = {}
    per_batch = {}                    # (pass, batch) -> (clocks with the bus, ran an x87 body, row)
    for bus in (False, True):
        m = p5model.Model(ins, fifo_store if bus else None, drain)
        agg = {}
        for cid, eips in calls:
            r = index.get(cid)
            if r is None:
                out["unindexed"] += 1
                continue
            clk, st, byf = m.run(eips, SKIP_FUNCS)
            key = (PASSES[r["pass_"]], r["pm"])
            if bus:
                per_batch[(key[0], r["batch"])] = (clk, any(f.startswith("_mgl_pkt_x87") for f in byf), r)
            a = agg.setdefault(key, {"calls": 0, "refused": 0, "verts": 0, "words": 0, "pkts": 0,
                                     "clocks": 0.0, "xs": [], "ys": [], "bx": [], "by": [],
                                     "st": defaultdict(float), "funcs": defaultdict(float)})
            a["calls"] += 1
            a["refused"] += r["ret"] == 0
            a["verts"] += r["verts"]
            a["words"] += r["words"]
            a["pkts"] += r["pkts"]
            a["clocks"] += clk
            if r["ret"] != 0:
                a["xs"].append(r["verts"])
                a["ys"].append(clk)
                xb = sum(v for f, v in byf.items() if f.startswith("_mgl_pkt_x87"))
                if xb:
                    a["bx"].append(r["verts"])
                    a["by"].append(xb)
            for k2, v in st.items():
                a["st"][k2] += v
            for k2, v in byf.items():
                a["funcs"][k2] += v
        res[bus] = agg
        out["unknown_eips" if not bus else "unknown_eips_bus"] = m.unknown
    for key in sorted(res[False], key=lambda k: (PASSES.index(k[0]), -res[False][k]["verts"])):
        a, b = res[False][key], res[True][key]
        pas, pm = key
        ca, cb = lsq(a["xs"], a["ys"])
        xa, xb = lsq(a["bx"], a["by"])
        row = {"pass": pas, "pmask": "0x%08x" % pm, "words": len(words_of(pm)),
               "layout": " ".join(words_of(pm)), "form": PASS_FORM[pas], "body": body_of(pas, pm),
               "calls": a["calls"], "refused": a["refused"], "vertices": a["verts"],
               "fifo_words": a["words"], "packets": a["pkts"],
               "clocks": a["clocks"], "clocks_bus": b["clocks"],
               "per_call": a["clocks"] / a["calls"],
               "per_vertex_all_in": a["clocks"] / a["verts"] if a["verts"] else None,
               "per_vertex_all_in_bus": b["clocks"] / b["verts"] if b["verts"] else None,
               "fit_per_call": ca, "fit_per_vertex": cb,
               "x87_calls": len(a["bx"]), "x87_vertices": sum(a["bx"]),
               "x87_body_fit_per_call": xa, "x87_body_fit_per_vertex": xb,
               "hand_estimate_per_vertex": TABLE["x87_vtx"].get(len(words_of(pm))) if a["bx"] else None,
               "instructions_per_call": a["st"]["instructions"] / a["calls"],
               "pairs_per_call": a["st"]["pairs"] / a["calls"],
               "mispredict_clocks_per_call": a["st"]["mispredict"] / a["calls"],
               "fp_stall_per_call": a["st"]["fpstall"] / a["calls"],
               "agi_per_call": a["st"]["agi"] / a["calls"],
               "bus_stall_per_fifo_word": (b["st"]["bus"] / b["st"]["fifo_stores"]
                                           if b["st"]["fifo_stores"] else None),
               "fifo_stores_seen": b["st"]["fifo_stores"],
               "funcs": sorted(((f, v / a["calls"]) for f, v in a["funcs"].items()),
                               key=lambda x: -x[1])[:6]}
        out["rows"].append(row)
    out["twins"] = twins(per_batch)
    return out


def twins(per_batch):
    """for each unpacked layout the asm does not take whose packed twin it does (the 10-word
    X Y R G B A Z Wb S0 T0, twin 7-word ARGB): on the same batches, the C body unpacked (pass UA)
    against the x87 body packed (pass PA) where PA ran x87 - the 'eligible' batches - and the
    share of the layout's vertices they hold. An unpacked x87 body would write 3 more words a
    vertex than the packed twin: TWIN_EXTRA clocks each (a load and a spread store)."""
    out = []
    pms = {r["pm"] for (p, _), (_, _, r) in per_batch.items() if p == "UA"}
    for pm in sorted(pms):
        twin = packed_twin(pm)
        if asm_body(pm) != "c" or asm_body(twin) != "x87" or twin == pm:
            continue
        e = {"pmask": "0x%08x" % pm, "twin": "0x%08x" % twin, "vertices": 0, "eligible_vertices": 0,
             "ua_eligible": 0.0, "pa_eligible": 0.0, "eligible_calls": 0, "calls": 0}
        for (p, b), (clk, x87, r) in per_batch.items():
            if p != "PA" or r["pm"] != twin or ("UA", b) not in per_batch:
                continue
            e["calls"] += 1
            e["vertices"] += r["verts"]
            if x87:
                e["eligible_calls"] += 1
                e["eligible_vertices"] += r["verts"]
                e["ua_eligible"] += per_batch[("UA", b)][0]
                e["pa_eligible"] += clk
        extra = (len(words_of(pm)) - len(words_of(twin))) * TWIN_EXTRA
        if e["vertices"]:
            e["eligible_share"] = e["eligible_vertices"] / e["vertices"]
            e["extra_per_vertex"] = extra
            e["gain_per_vertex"] = (e["ua_eligible"] - e["pa_eligible"] - extra * e["eligible_vertices"]) / e["vertices"]
        out.append(e)
    return out


def p5_text(r):
    out = ["P5 model over %d traced calls (est from the P5 tables over the real instruction "
           "stream; not timed)" % r["calls_traced"],
           "%-4s %-11s %5s %-4s %-8s %6s %7s %9s %9s %9s %9s %9s %7s %6s" %
           ("pass", "paramMask", "words", "body", "form", "calls", "verts", "clk/call", "clk/v",
            "clk/v+bus", "fit/v", "fit/call", "bus/wd", "mispr")]
    for x in r["rows"]:
        f = lambda v, fmt="%9.1f": (fmt % v) if v is not None else "%9s" % "-"
        out.append("%-4s %-11s %5d %-4s %-8s %6d %7d %9.1f %s %s %s %s %s %6.1f" % (
            x["pass"], x["pmask"], x["words"], x["body"], x["form"], x["calls"], x["vertices"],
            x["per_call"], f(x["per_vertex_all_in"]), f(x["per_vertex_all_in_bus"]),
            f(x["fit_per_vertex"]), f(x["fit_per_call"]), f(x["bus_stall_per_fifo_word"], "%7.2f"),
            x["mispredict_clocks_per_call"]))
    out.append("clk/v: all the layout's calls' clocks (refused and culled included) over the vertices "
               "written; fit: least squares clocks = a + b x vertices over its emitting calls; bus/wd: "
               "write-buffer waits a FIFO word (two buffers, %.2f clocks a word)" % BUS_B2B)
    for x in r["rows"]:
        out.append("  %s %s: %s" % (x["pass"], x["pmask"], ", ".join(
            "%s %.0f" % (f.lstrip("_"), v) for f, v in x["funcs"])))
    out.append("calibration - the x87 bodies' own clocks (emit_x87.S only) against the hand estimates "
               "(plan 3.3: %s a vertex, %.0f-%.0f a call):" % (
                   " / ".join("%d words %.0f" % kv for kv in sorted(TABLE["x87_vtx"].items())), *TABLE["x87_call"]))
    for x in r["rows"]:
        if x.get("x87_body_fit_per_vertex") is not None and x["pass"] in ("UA", "PA"):
            out.append("  %s %s %d words: %.1f a vertex (hand %s), %.0f a call, over %d calls / %d vertices" % (
                x["pass"], x["pmask"], x["words"], x["x87_body_fit_per_vertex"],
                "%.0f" % x["hand_estimate_per_vertex"] if x["hand_estimate_per_vertex"] else "-",
                x["x87_body_fit_per_call"], x["x87_calls"], x["x87_vertices"]))
    for t in r.get("twins", []):
        if t.get("gain_per_vertex") is not None:
            out.append("twin %s (x87 body: none) vs %s (x87): the asm takes %.1f%% of its vertices; on those "
                       "batches C unpacked %.1f, x87 packed %.1f clocks a vertex; an unpacked x87 body would "
                       "save %.1f a vertex over all of them (3 colour words at %.2f taken off)" % (
                           t["pmask"], t["twin"], 100 * t["eligible_share"],
                           t["ua_eligible"] / t["eligible_vertices"], t["pa_eligible"] / t["eligible_vertices"],
                           t["gain_per_vertex"], TWIN_EXTRA))
    return "\n".join(out)


REPORT_LAYOUT_RE = re.compile(r"^layout (\w+) pmask=0x([0-9a-f]+) words=(\d+) calls=(\d+) refused=(\d+) "
                              r"vertices=(\d+) packets=(\d+) fifo_words=(\d+) culled=(\d+) "
                              r"clocks_min=(\d+) clocks_first=(\d+) clocks_per_vertex=(\S+) "
                              r"clocks_per_call=(\S+)$")


def pkttime_report(text):
    """pkttime's report: the header, the run line, the cpu, per pass and layout rows, the check
    verdict"""
    out = {"rows": [], "cpu": None, "head": None, "run": None, "check": None, "end": False}
    for ln in text.splitlines():
        ln = ln.rstrip("\r")
        if ln.startswith("pkttime "):
            out["head"] = dict(t.split("=", 1) for t in ln.split()[2:] if "=" in t)
        elif ln.startswith("run "):     # the caller's nonce, the recording's size and MD5
            out["run"] = dict(t.split("=", 1) for t in ln.split()[1:] if "=" in t)
        elif ln.startswith("cpu "):
            out["cpu"] = dict(t.split("=", 1) for t in ln.split()[1:] if "=" in t)
        elif ln.startswith("check "):
            out["check"] = dict(t.split("=", 1) for t in ln.split()[1:] if "=" in t)
        elif ln == "END":
            out["end"] = True
        else:
            m = REPORT_LAYOUT_RE.match(ln)
            if m:
                g = m.groups()
                pm = int(g[1], 16)
                out["rows"].append({
                    "pass": g[0], "pmask": "0x%08x" % pm, "words": int(g[2]), "calls": int(g[3]),
                    "refused": int(g[4]), "vertices": int(g[5]), "packets": int(g[6]),
                    "fifo_words": int(g[7]), "culled": int(g[8]), "clocks": int(g[9]),
                    "clocks_first": int(g[10]), "form": PASS_FORM.get(g[0]), "body": body_of(g[0], pm),
                    "per_vertex_all_in": int(g[9]) / int(g[5]) if int(g[5]) else None,
                    "per_call": int(g[9]) / int(g[3]) if int(g[3]) else None})
    return out


def rates(src):
    """{(pass, pmask): (clocks a vertex written, all in, label)} from a p5 or pkttime JSON"""
    lab = "trace"
    if src.get("cpu") is not None:
        c = src["cpu"]
        lab = "tsc on %s family %s model %s" % (c.get("vendor"), c.get("family"), c.get("model"))
        if str(c.get("family")) != "5":
            lab += " - NOT A P54C: host clocks, not .243's"
    key = "per_vertex_all_in_bus" if lab == "trace" else "per_vertex_all_in"
    return {(x["pass"], x["pmask"]): (x.get(key) if x.get(key) is not None else x.get("per_vertex_all_in"),
                                      lab) for x in src["rows"]}, lab


def twin_gain(rt, pm, twin, extra_words, share):
    """clocks a vertex (over all the layout's vertices) an x87 body would save on an unpacked
    layout, from four per-layout rates: UA (C, unpacked) against PA (x87 where the asm takes the
    batch, packed) - minus what the 3 colour words cost the C body on the batches the asm does
    not take (UC against PC, both C) - minus TWIN_EXTRA a word on the ones it takes. share: the
    vertices the asm takes, a property of the batches (from a trace, 'twins')."""
    g = [rt.get((p, x)) for p, x in (("UA", pm), ("PA", twin), ("UC", pm), ("PC", twin))]
    if None in g or share is None:
        return None
    ua, pa, uc, pc = (x[0] for x in g)
    return (ua - pa) - (1 - share) * (uc - pc) - share * extra_words * TWIN_EXTRA


def cost(m, rt, lab, share=None):
    """clocks a frame for the emitter over the mix: as built, the C body everywhere, an x87
    body for every unpacked layout (the missing 10-word one estimated from its packed twin's
    traced rate), and the packed form as built (the colour 3dfx does not use, for scale)"""
    def get(pas, pm):
        v = rt.get((pas, pm))
        return v[0] if v else None
    out = {"label": lab, "assumptions": {}}
    twin_extra = {}
    for name, pas in (("as_built", "UA"), ("c_all", "UC"), ("x87_all", "UA"), ("packed_as_built", "PA")):
        tot, rows, missing = 0.0, [], []
        for r in m["layouts"]:
            pm = r["pmask"]
            src_pm = r["packed_twin"] if name == "packed_as_built" else pm
            v = get(pas, src_pm)
            how = lab
            if name == "x87_all" and asm_body(int(pm, 16)) == "c" and asm_body(int(r["packed_twin"], 16)) == "x87":
                g = twin_gain(rt, pm, r["packed_twin"], r["words"] - r["twin_words"], share)
                if g is not None and v is not None:
                    # the C body as built, less what the packed twin's x87 body saves on the
                    # batches it takes, less 3 more colour words a vertex there (TWIN_EXTRA);
                    # the clamp-and-pack it drops sat in the divide's shadow: not taken off
                    v, how = v - g, "as built - %.1f: the packed twin's x87 saving (%s), est" % (g, lab)
                    twin_extra[pm] = g
            if v is None:
                missing.append(pm)
                continue
            c = r["per_frame"]["vertices"] * v
            tot += c
            rows.append({"pmask": pm, "words": r["words"], "vertices_per_frame": r["per_frame"]["vertices"],
                         "clocks_per_vertex": v, "clocks_per_frame": c, "how": how})
        out["assumptions"][name] = {"clocks_per_frame": tot, "rows": rows, "missing": missing,
                                    "ms_per_frame": tot / (MHZ * 1000.0),
                                    "share_of_ref_frame": tot / (MHZ * 1e6 / FPS_REF)}
    a = out["assumptions"]
    out["gain_x87_over_as_built"] = a["as_built"]["clocks_per_frame"] - a["x87_all"]["clocks_per_frame"]
    out["gain_share_of_ref_frame"] = out["gain_x87_over_as_built"] / (MHZ * 1e6 / FPS_REF)
    out["ref_frame_clocks"] = MHZ * 1e6 / FPS_REF
    out["eligible_share"] = share
    out["pays"] = bool(twin_extra) and out["gain_share_of_ref_frame"] >= GAIN_SHARE
    return out


def cost_text(c):
    out = ["emitter clocks a frame on the P54C (%s rates; %.0f MHz; reference frame %.0f clocks = "
           "%.1f fps, MiniGL 1.48 over cff8df2d on .243)" % (c["label"], MHZ, c["ref_frame_clocks"], FPS_REF)]
    for name in ("as_built", "c_all", "x87_all", "packed_as_built"):
        a = c["assumptions"][name]
        out.append("  %-16s %9.0f clocks  %5.2f ms  %5.1f%% of the reference frame%s" % (
            name, a["clocks_per_frame"], a["ms_per_frame"], 100 * a["share_of_ref_frame"],
            ("  (no rate for %s)" % ", ".join(a["missing"])) if a["missing"] else ""))
        for r in a["rows"]:
            out.append("      %s %2d words %7.1f v/fr x %6.1f = %9.0f  [%s]" % (
                r["pmask"], r["words"], r["vertices_per_frame"], r["clocks_per_vertex"],
                r["clocks_per_frame"], r["how"]))
    out.append("x87 bodies for every unpacked layout would save %.0f clocks a frame (%.1f%% of the "
               "reference frame) against as built (the asm takes %s of those vertices)" % (
                   c["gain_x87_over_as_built"], 100 * c["gain_share_of_ref_frame"],
                   "%.1f%%" % (100 * c["eligible_share"]) if c["eligible_share"] is not None else "?"))
    out.append("decision rule (>= %.0f%% of the reference frame): %s" % (
        100 * GAIN_SHARE, "PAYS - write the unpacked x87 body" if c["pays"] else "does not pay"))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("mix")
    a.add_argument("log")
    a.add_argument("--from-frame", type=int, default=1)
    a.add_argument("--json")
    a = sub.add_parser("p5")
    a.add_argument("disasm", help="objdump -d -M intel --insn-width=16 of pkttime.full.exe")
    a.add_argument("trace", help="pkttime's trace (its index is <trace>.idx)")
    a.add_argument("--drain", type=float, default=BUS_B2B)
    a.add_argument("--json")
    a = sub.add_parser("pkttime")
    a.add_argument("report")
    a.add_argument("--json")
    a = sub.add_parser("cost")
    a.add_argument("mix", help="pktcost.py mix --json")
    a.add_argument("rates", help="pktcost.py p5 --json or pktcost.py pkttime --json")
    a.add_argument("--twins", help="a pktcost.py p5 --json: the share of each layout's vertices the "
                                   "asm takes (the rates file's own when it is a p5 file)")
    a.add_argument("--json")
    args = ap.parse_args(argv)
    if args.cmd == "mix":
        res = mix(args.log, args.from_frame)
        print(mix_text(res))
    elif args.cmd == "p5":
        with open(args.disasm) as f:
            dis = f.read()
        with open(args.trace, "rb") as f:
            tr = f.read()
        with open(args.trace + ".idx", "rb") as f:
            ix = f.read()
        res = p5(dis, tr, ix, args.drain)
        print(p5_text(res))
    elif args.cmd == "pkttime":
        with open(args.report, errors="replace") as f:
            res = pkttime_report(f.read())
        if not res["end"] or not res["rows"]:
            print("not a whole pkttime report (no END line or no layout row): %s" % args.report,
                  file=sys.stderr)
            return 1
        print("pkttime: %s, cpu %s, check %s, %d rows" % (
            args.report, " ".join("%s=%s" % kv for kv in sorted((res["cpu"] or {}).items())),
            (res["check"] or {}).get("verdict"), len(res["rows"])))
    elif args.cmd == "cost":
        with open(args.mix) as f:
            mx = json.load(f)
        with open(args.rates) as f:
            src = json.load(f)
        rt, lab = rates(src)
        tw = src.get("twins")
        if args.twins:
            with open(args.twins) as f:
                tw = json.load(f).get("twins")
        shares = [t.get("eligible_share") for t in (tw or []) if t.get("eligible_share") is not None]
        res = cost(mx, rt, lab, shares[0] if len(shares) == 1 else None)
        print(cost_text(res))
    else:
        return 2
    if args.json:
        with open(args.json, "w") as f:
            json.dump(res, f, indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
