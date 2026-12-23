#!/usr/bin/env python3
"""shotmatch.py - the pixel check of mglx's shot windows (plan section 6.6, steps 1-5 and 7).

    python3 shotmatch.py --r1 DIR --r2 DIR --m1 DIR --m2 DIR [--name NAME] [--frames A-B]
                         [--mask x,y,w,h ...] [--no-auto-cursor] [--offset N]
                         [--spy MGLSPY.LOG [--spy-offset N] [--spy-session N]]
                         [-o verdict.json] [--json]
    python3 shotmatch.py --batch results/batch_<stamp>_mglx_shot [--spy GROUP=LOG ...] [-o ...]

R1 and R2 are two runs of the reference MiniGL (332ee07b), M1 and M2 two runs of mglx, each a
directory of frames FX_V2_SHOT captured: v2run.py's shot_NNNN.png, or the raw S_NNNN.bmp, where
NNNN is the swap. --batch reads a v2batch.py batch of plans/mglx_shot.json: the cells labelled
r1_<g>, r2_<g>, m1_<g>, m2_<g> form the window <g>; any other cell (z_restore) is ignored.

What it does (6.6):
1. Takes every frame of R1 as the window (or --frames A-B).
2. Matches each R1 frame by content in each other run: of that run's frames within +-3 swaps
   (--window) of the R1 frame's number (plus --offset), the one with the fewest differing
   pixels. The match is UNIQUE when it is exact, or when there are other candidates and every
   one that is a different image differs in at least 2 x best + 64 pixels (--ratio,
   --floor); otherwise it is AMBIGUOUS (a lone inexact candidate too, unless --window 0 asked
   for matching by swap number alone), and the frame is not passed. A frame whose counterpart may lie outside a run's
   captured frames (the run's modal offset puts it there) and that has no exact match is an
   EDGE frame: reported, neither passed nor failed.
3. Classifies each frame: CLEAN when R1 and R2 are equal outside the mask, NOISY otherwise.
   The mask is --mask boxes plus, by default, the console cursor learnt from R1 against R2:
   a difference that is one cluster within 8x8 pixels (--cursor-max) at the same place in at
   least two frames (--auto-cursor off with --no-auto-cursor).
4. PASS for a window: in every clean frame M1 and M2 equal R1 outside the mask, pixel for pixel,
   at least 20 clean frames (gate.py MIN_CLEAN), no ambiguous frame. An M frame that sits where
   a clean R1 frame's counterpart should be, matched no R1 frame and differs from every M frame
   that did, makes that R1 frame ambiguous: a defect cannot hide between duplicate frames.
   Coverage: which of gate.py's COVERAGE items the window's frames draw, from an mglspy log of
   the window (--spy, or mglspy.log in one of the batch's run folders).
5. Noisy frames are reported, never passed: M1's and M2's differing pixels against R1 next to
   R2's, flagged for a person when M's count is above 2 x R2's + 64 (--review-ratio,
   --review-floor) or M differs where R2 does not (outside R2's difference, 8-pixel tiles).
7. Per frame and pair: differing pixels, the largest channel delta, the bounding boxes of the
   differing regions (8-pixel tiles joined when they touch, at most 8 boxes, largest first).

The verdict JSON is the one gate.py reads ({"windows": [{"name", "pass", "clean_frames",
"noisy_frames", "ambiguous_frames", "differing_pixels", "covers"}, ...]}), with the per-frame
detail beside it. Exit: 0 every window passes; 1 a clean frame differs (FAIL); 3 no window
fails but one cannot pass (too few clean frames, an ambiguous frame, an unreadable frame:
INSUFFICIENT); 2 usage, or a batch or directory that cannot be read.

Steps 6 and 8 are a person's (and mglspy's, g2diff's) work; the README in g2rec/ says how.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import struct
import sys

try:
    import numpy as np
    from PIL import Image
except ImportError as _e:              # the tests SKIP loudly on this
    np = Image = None
    _IMPORT_ERROR = str(_e)
else:
    _IMPORT_ERROR = None

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(HERE)
SHOT_RE = re.compile(r"(?i)^(?:shot_|s_)(\d+)\.(png|bmp)$")
ROLE_RE = re.compile(r"^(r1|r2|m1|m2)_(.+)$")
ROLES = ("r1", "r2", "m1", "m2")
WINDOW = 3            # 6.6 step 2: within +-3 swaps
RATIO, FLOOR = 2.0, 64
MIN_CLEAN = 20        # gate.py MIN_CLEAN
CURSOR_MAX, CURSOR_SEEN, CURSOR_BOXES = 8, 2, 16
REVIEW_RATIO, REVIEW_FLOOR = 2.0, 64
TILE, MAX_BOXES = 8, 8
# gate.py COVERAGE, in its order (a test holds the two equal)
COVERAGE = ("world", "alias_model", "weapon", "hud", "pic_2d", "polyblend", "warp",
            "alpha_surface", "sky", "sprite_or_beam", "dynamic_light", "console_text")
EXIT = {"PASS": 0, "FAIL": 1, "INSUFFICIENT": 3}


class ShotError(Exception):
    """input that cannot be read: exit 2"""


# ---- frames ------------------------------------------------------------------------------------
class Run:
    """one run's captured frames: {swap: path}, loaded on demand as HxWx3 uint8"""

    def __init__(self, role, path):
        self.role, self.path = role, path
        self.frames, self.notes = {}, []
        self._img, self._key = {}, {}
        if not os.path.isdir(path):
            raise ShotError("%s: %s is not a directory" % (role.upper(), path))
        for fn in sorted(os.listdir(path)):
            m = SHOT_RE.match(fn)
            if not m:
                continue
            n = int(m.group(1))
            if n in self.frames:
                # v2run.py converts S_n.bmp to shot_n.png: the same frame twice - keep the png
                if m.group(2).lower() != "png":
                    continue
                self.notes.append("swap %d is there twice; %s used" % (n, fn))
            self.frames[n] = os.path.join(path, fn)

    def img(self, n):
        if n not in self._img:
            try:
                with Image.open(self.frames[n]) as im:
                    self._img[n] = np.asarray(im.convert("RGB"), dtype=np.uint8)
            except (OSError, ValueError) as e:
                raise ShotError("%s swap %d (%s): %s" % (self.role.upper(), n, self.frames[n], e))
        return self._img[n]

    def key(self, n, mask):
        """the frame's identity outside the mask (equal keys = equal images where it counts)"""
        k = (n, mask.version)
        if k not in self._key:
            a = self.img(n).copy()
            a[mask.masked] = 0
            self._key[k] = hashlib.md5(a.tobytes()).hexdigest()
        return self._key[k]


class Mask:
    """the pixels the comparison leaves out: explicit boxes plus the learnt cursor"""

    def __init__(self, shape, boxes):
        self.shape = shape
        self.boxes = []
        self.masked = np.zeros(shape, dtype=bool)
        self.version = 0
        for b in boxes:
            self.add(b)

    def add(self, box):
        x, y, w, h = box
        if w <= 0 or h <= 0:
            raise ShotError("mask %s: width and height must be positive" % (box,))
        self.boxes.append(tuple(box))
        self.masked[max(0, y):max(0, y + h), max(0, x):max(0, x + w)] = True
        self.version += 1


def diff_pixels(a, b, mask):
    """the differing pixels (any channel) outside the mask, as a bool HxW array"""
    d = np.any(a != b, axis=2)
    d &= ~mask.masked
    return d


def max_delta(a, b, where):
    if not where.any():
        return 0
    return int(np.abs(a[where].astype(np.int16) - b[where].astype(np.int16)).max())


def _tiles(d):
    ys, xs = np.nonzero(d)
    if not len(ys):
        return None
    ntx = (d.shape[1] + TILE - 1) // TILE
    return ys, xs, (ys // TILE) * ntx + (xs // TILE), ntx


def tile_set(d):
    """the 8-pixel tiles (ty, tx) that hold a differing pixel"""
    t = _tiles(d)
    if t is None:
        return set()
    ntx = t[3]
    return {divmod(int(v), ntx) for v in np.unique(t[2])}


def boxes_of(d, limit=MAX_BOXES):
    """bounding boxes [x, y, w, h, pixels] of the differing regions: 8-pixel tiles that hold a
    differing pixel, joined when they touch (8-connected), largest first"""
    t = _tiles(d)
    if t is None:
        return []
    ys, xs, tid, ntx = t
    uniq, inv = np.unique(tid, return_inverse=True)
    k = len(uniq)
    big = np.iinfo(np.int64).max
    minx, miny = np.full(k, big, np.int64), np.full(k, big, np.int64)
    maxx, maxy = np.full(k, -1, np.int64), np.full(k, -1, np.int64)
    np.minimum.at(minx, inv, xs)
    np.minimum.at(miny, inv, ys)
    np.maximum.at(maxx, inv, xs)
    np.maximum.at(maxy, inv, ys)
    cnt = np.bincount(inv, minlength=k)
    index = {int(v): i for i, v in enumerate(uniq.tolist())}
    parent = list(range(k))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, v in enumerate(uniq.tolist()):
        ty, tx = divmod(v, ntx)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                ny, nx = ty + dy, tx + dx
                if (dy or dx) and 0 <= nx < ntx and ny >= 0:
                    j = index.get(ny * ntx + nx)
                    if j is not None:
                        a, b = find(i), find(j)
                        if a != b:
                            parent[a] = b
    comp = {}
    for i in range(k):
        c = comp.setdefault(find(i), [big, big, -1, -1, 0])
        c[0], c[1] = min(c[0], int(minx[i])), min(c[1], int(miny[i]))
        c[2], c[3] = max(c[2], int(maxx[i])), max(c[3], int(maxy[i]))
        c[4] += int(cnt[i])
    out = [[c[0], c[1], c[2] - c[0] + 1, c[3] - c[1] + 1, c[4]] for c in comp.values()]
    out.sort(key=lambda b: (-b[4], b[1], b[0]))
    return out[:limit]


# ---- matching (6.6 step 2) -------------------------------------------------------------------
class Window:
    def __init__(self, name, runs, opts, frames=None, spy=None):
        self.name, self.runs, self.o = name, runs, opts
        self.spy = spy
        r1 = runs["r1"]
        self.nums = sorted(n for n in r1.frames if frames is None or frames[0] <= n <= frames[1])
        self._count = {}

    def count(self, X, n, g, mask):
        k = (X.role, n, g, mask.version)
        if k not in self._count:
            a, b = self.runs["r1"].img(n), X.img(g)
            if a.shape != b.shape:
                raise ShotError("%s swap %d is %dx%d, R1 swap %d %dx%d: not the same mode"
                                % (X.role.upper(), g, b.shape[1], b.shape[0], n, a.shape[1], a.shape[0]))
            self._count[k] = int(diff_pixels(a, b, mask).sum())
        return self._count[k]

    def match(self, X, n, mask):
        """the best frame of run X for R1's frame n: {frame, pixels, second, unique}"""
        o = self.o
        lo, hi = n + o.offset - o.window, n + o.offset + o.window
        cands = [g for g in range(lo, hi + 1) if g in X.frames]
        if not cands:
            return {"frame": None, "pixels": None, "second": None, "unique": False,
                    "status": "missing", "candidates": 0}
        counts = {g: self.count(X, n, g, mask) for g in cands}
        best = min(cands, key=lambda g: (counts[g], abs(g - n - o.offset), g))
        bk = X.key(best, mask)
        others = [counts[g] for g in cands if X.key(g, mask) != bk]
        second = min(others) if others else None
        b = counts[best]
        # one candidate that is not exact proves nothing when a search was asked for: a sparse
        # capture holds no neighbour to say whether it is this demo frame with a defect or another
        # demo frame. --window 0 asks for no search: the frame of the same number IS the match.
        searched = o.window > 0
        unique = b == 0 or ((len(cands) > 1 or not searched)
                            and (second is None or second >= o.ratio * b + o.floor))
        return {"frame": best, "pixels": b, "second": second, "unique": unique,
                "status": "unique" if unique else "ambiguous", "candidates": len(cands)}

    def match_all(self, mask):
        res = {}
        for role in ("r2", "m1", "m2"):
            X = self.runs[role]
            ms = {n: self.match(X, n, mask) for n in self.nums}
            offs = collections.Counter(m["frame"] - n for n, m in ms.items()
                                       if m["status"] == "unique")
            off = min(offs, key=lambda d: (-offs[d], abs(d), d)) if offs else self.o.offset
            for n, m in ms.items():
                if m["status"] != "missing" and m["pixels"] != 0 and n + off not in X.frames:
                    m["status"] = "edge"
            res[role] = (ms, off)
        return res

    def learn_cursor(self, mask, matches):
        """boxes of one small cluster where R1 and R2 differ, seen at the same place twice"""
        r1, r2 = self.runs["r1"], self.runs["r2"]
        seen = collections.Counter()
        where = collections.defaultdict(list)
        ms, _ = matches["r2"]
        for n in self.nums:
            m = ms[n]
            if m["status"] != "unique" or not m["pixels"]:
                continue
            d = diff_pixels(r1.img(n), r2.img(m["frame"]), mask)
            bx = boxes_of(d, limit=2)
            if len(bx) != 1:
                continue
            x, y, w, h, _ = bx[0]
            if w <= self.o.cursor_max and h <= self.o.cursor_max:
                seen[(x, y, w, h)] += 1
                where[(x, y, w, h)].append(n)
        boxes = [b for b, k in seen.items() if k >= CURSOR_SEEN]
        if len(boxes) > CURSOR_BOXES:
            raise ShotError("the cursor search found %d places (%s...): that is not a cursor - "
                            "give --mask and --no-auto-cursor" % (len(boxes), sorted(boxes)[:4]))
        return [(b, where[b]) for b in sorted(boxes)]

    def run(self):
        out = {"name": self.name, "pass": False, "verdict": "INSUFFICIENT", "why": [],
               "clean_frames": 0, "noisy_frames": 0, "ambiguous_frames": 0, "edge_frames": 0,
               "differing_pixels": 0, "noisy_to_review": [], "covers": [], "covers_clean": [],
               "runs": {r: self.runs[r].path for r in ROLES}, "notes": [], "frames": []}
        for r in ROLES:
            out["notes"] += ["%s: %s" % (r.upper(), x) for x in self.runs[r].notes]
        if not self.nums:
            out["why"].append("R1 holds no frame in the window")
            return out
        out["swaps"] = [self.nums[0], self.nums[-1]]
        try:
            shape = self.runs["r1"].img(self.nums[0]).shape
            for r in ("r2", "m1", "m2"):
                X = self.runs[r]
                if not X.frames:
                    raise ShotError("%s holds no frame" % r.upper())
                s = X.img(min(X.frames)).shape
                if s != shape:
                    raise ShotError("%s is %dx%d, R1 %dx%d: not the same mode"
                                    % (r.upper(), s[1], s[0], shape[1], shape[0]))
            out["size"] = [shape[1], shape[0]]
            mask = Mask(shape[:2], self.o.mask)
            matches = self.match_all(mask)
            learnt = []
            if self.o.auto_cursor:
                learnt = self.learn_cursor(mask, matches)
                if learnt:
                    for b, _ in learnt:
                        mask.add(b)
                    matches = self.match_all(mask)
            out["mask"] = [list(b) for b in mask.boxes]
            out["mask_learnt"] = [{"box": list(b), "frames": f} for b, f in learnt]
            out["offsets"] = {r: matches[r][1] for r in ("r2", "m1", "m2")}
            self.classify(out, mask, matches)
        except ShotError as e:
            out["why"].append(str(e))
            out["error"] = str(e)
            return out
        self.coverage(out)
        return out

    def pair(self, X, n, m, mask, detail=True):
        """6.6 step 7 for R1's frame n against its match m in run X"""
        row = {"frame": m["frame"], "pixels": m["pixels"], "second": m["second"],
               "match": m["status"], "candidates": m["candidates"]}
        if detail and m["frame"] is not None and m["pixels"]:
            a, b = self.runs["r1"].img(n), X.img(m["frame"])
            d = diff_pixels(a, b, mask)
            row["max_delta"] = max_delta(a, b, d)
            row["boxes"] = boxes_of(d)
        elif m["frame"] is not None:
            row["max_delta"], row["boxes"] = 0, []
        return row

    def classify(self, out, mask, matches):
        o = self.o
        frames = {}
        for n in self.nums:
            r2, m1, m2 = (matches[r][0][n] for r in ("r2", "m1", "m2"))
            f = {"r1": n, "r2": self.pair(self.runs["r2"], n, r2, mask),
                 "m1": self.pair(self.runs["m1"], n, m1, mask),
                 "m2": self.pair(self.runs["m2"], n, m2, mask)}
            frames[n] = f
            if r2["status"] in ("missing", "edge"):
                f["kind"], f["why"] = "edge", "R2 has no counterpart in its captured frames"
            elif r2["status"] == "ambiguous":
                f["kind"], f["why"] = "ambiguous", ambiguous_why("R2", r2)
            elif r2["pixels"]:
                f["kind"] = "noisy"
            else:
                f["kind"] = "clean"
                ms = (("M1", m1), ("M2", m2))
                if any(m["status"] in ("missing", "edge") for _, m in ms):
                    f["kind"] = "edge"
                    f["why"] = "%s has no counterpart in its captured frames" % " and ".join(
                        r for r, m in ms if m["status"] in ("missing", "edge"))
                elif any(m["status"] == "ambiguous" for _, m in ms):
                    f["kind"] = "ambiguous"
                    f["why"] = "; ".join(ambiguous_why(r, m) for r, m in ms if m["status"] == "ambiguous")
            if f["kind"] == "noisy":
                review = []
                for r, m in (("M1", m1), ("M2", m2)):
                    if m["pixels"] is None or m["status"] in ("missing", "edge"):
                        continue
                    if m["pixels"] > o.review_ratio * r2["pixels"] + o.review_floor:
                        review.append("%s differs in %d pixels against R2's %d" % (r, m["pixels"], r2["pixels"]))
                    if m["pixels"]:
                        out_tiles = self.outside_r2(n, r2, self.runs[r.lower()], m, mask)
                        if out_tiles:
                            review.append("%s differs outside R2's differences (%d tile(s))" % (r, out_tiles))
                if review:
                    f["review"] = review
                    out["noisy_to_review"].append(n)
        # an M frame where a clean R1 frame's counterpart should be, matched by no R1 frame and
        # unlike every M frame that was: a defect must not hide between duplicate frames
        for role in ("m1", "m2"):
            X = self.runs[role]
            ms, off = matches[role]
            chosen = {m["frame"] for m in ms.values() if m["status"] == "unique"}
            keys = {X.key(g, mask) for g in chosen}
            for k in sorted(X.frames):
                n = k - off
                if n not in frames or k in chosen or X.key(k, mask) in keys:
                    continue
                f = frames[n]
                if f["kind"] != "clean":
                    continue
                f["kind"] = "ambiguous"
                f["why"] = ("%s swap %d, where R1 %d's counterpart should be, matched no R1 frame "
                            "and differs from every %s frame that did" % (role.upper(), k, n, role.upper()))
                f["skipped_" + role] = k
        for n in self.nums:
            f = frames[n]
            if f["kind"] == "clean":
                px = f["m1"]["pixels"] + f["m2"]["pixels"]
                f["pass"] = px == 0
                out["differing_pixels"] += px
            out[f["kind"] + "_frames"] += 1
            out["frames"].append(f)
        lone = sorted({n for n in self.nums for r in ("r2", "m1", "m2")
                       if matches[r][0][n]["candidates"] == 1 and matches[r][0][n]["pixels"]
                       and self.o.window > 0})
        if lone:
            out["notes"].append("!!! %d frame(s) have one candidate and no exact match (%s): a sparse "
                                "capture cannot tell a different demo frame from a defect, so they "
                                "are ambiguous - capture a dense window (6.6 step 1)"
                                % (len(lone), short_list(lone)))
        why = []
        if out["differing_pixels"]:
            bad = [f["r1"] for f in out["frames"] if f["kind"] == "clean" and not f["pass"]]
            why.append("%d differing pixel(s) in %d clean frame(s): %s"
                       % (out["differing_pixels"], len(bad), short_list(bad)))
        if out["ambiguous_frames"]:
            why.append("%d ambiguous frame(s): %s" % (out["ambiguous_frames"], short_list(
                [f["r1"] for f in out["frames"] if f["kind"] == "ambiguous"])))
        if out["clean_frames"] < o.min_clean:
            why.append("%d clean frame(s), %d needed" % (out["clean_frames"], o.min_clean))
        out["why"] = why
        out["pass"] = not why
        out["verdict"] = "PASS" if not why else "FAIL" if out["differing_pixels"] else "INSUFFICIENT"

    def outside_r2(self, n, r2, X, m, mask):
        """tiles where M differs from R1 that are not within one tile of where R2 differs"""
        r1 = self.runs["r1"]
        dm = diff_pixels(r1.img(n), X.img(m["frame"]), mask)
        dr = diff_pixels(r1.img(n), self.runs["r2"].img(r2["frame"]), mask)
        tm, tr = tile_set(dm), tile_set(dr)
        near = {(y + dy, x + dx) for (y, x) in tr for dy in (-1, 0, 1) for dx in (-1, 0, 1)}
        return len(tm - near)

    def coverage(self, out):
        if self.spy is None:
            out["coverage_source"] = None
            out["notes"].append("no mglspy log of this window: coverage unknown (--spy)")
            return
        sp, off = self.spy
        out["coverage_source"] = sp.path
        out["spy_offset"] = off
        out["notes"] += sp.notes
        if sp.alarms:
            out["notes"] += ["mglspy: " + a for a in sp.alarms[:8]]
        clean = {f["r1"] for f in out["frames"] if f["kind"] == "clean"}
        used, per = [], collections.defaultdict(list)
        for n in self.nums:
            items = sp.frames.get(n + off)
            if items is None:
                continue
            used.append(n)
            for it in items:
                per[it].append(n)
        out["spy_frames"] = len(used)
        if not used:
            out["notes"].append("the mglspy log holds none of swaps %d-%d (+%d) in full: coverage "
                                "unknown" % (self.nums[0], self.nums[-1], off))
        out["covers"] = [c for c in COVERAGE if per.get(c)]
        out["covers_clean"] = [c for c in COVERAGE if set(per.get(c, ())) & clean]
        out["covers_frames"] = {c: per[c] for c in COVERAGE if per.get(c)}


def ambiguous_why(role, m):
    if m["candidates"] == 1:
        return ("%s's only candidate (swap %d) differs in %d pixels: with one candidate a different "
                "demo frame and a defect look alike" % (role, m["frame"], m["pixels"]))
    return ("%s's best match (swap %d, %d differing pixels) is not clearly better than its second "
            "(%s)" % (role, m["frame"], m["pixels"], m["second"]))


def short_list(xs, n=12):
    xs = list(xs)
    return ", ".join(map(str, xs[:n])) + (" ..." if len(xs) > n else "")


# ---- coverage from an mglspy log (6.6 step 4) ------------------------------------------------
GL_PROJECTION, GL_MODELVIEW = 0x1701, 0x1700
GL_TEXTURE_2D, GL_BLEND, GL_ALPHA_TEST, GL_DEPTH_TEST = 0x0DE1, 0x0BE2, 0x0BC0, 0x0B71
GL_TEXTURE0_SGIS, GL_TEXTURE1_SGIS = 0x835E, 0x835F
GL_TEXTURE0_ARB = 0x84C0
P_TRIANGLE_STRIP, P_TRIANGLE_FAN, P_QUADS, P_POLYGON = 5, 6, 7, 9
EPS = 1e-4


def _f(tok):
    """a logged number: f:<bits>, d:<bits>, 0x.., a decimal; None if it is none of those"""
    try:
        if tok.startswith("f:"):
            return struct.unpack(">f", bytes.fromhex(tok[2:]))[0]
        if tok.startswith("d:"):
            return struct.unpack(">d", bytes.fromhex(tok[2:]))[0]
        if tok.startswith("0x"):
            return int(tok, 16)
        return float(tok) if "." in tok else int(tok)
    except (ValueError, struct.error):
        return None


def _arr(tok, kind):
    """an inline array [..]: kind 'f' (8 hex digits a float), 'd' (16), 'ub' (/255), 'i'"""
    if not (tok.startswith("[") and tok.endswith("]")):
        return None
    out = []
    for e in tok[1:-1].split(","):
        try:
            if kind == "f":
                out.append(struct.unpack(">f", bytes.fromhex(e))[0])
            elif kind == "d":
                out.append(struct.unpack(">d", bytes.fromhex(e))[0])
            elif kind == "ub":
                out.append(int(e) / 255.0)
            else:
                out.append(int(e))
        except (ValueError, struct.error):
            return None
    return out


def _vec(name, toks):
    """the numbers of a glVertex/glColor/glTexCoord call, whatever its suffix"""
    m = re.match(r"^gl(?:Vertex|Color|TexCoord|MTexCoord)([234])(f|d|i|s|ub|b|us|ui)(v?)(SGIS|ARB)?$", name)
    if not m:
        return None
    if m.group(3):
        if not toks:
            return None
        kind = {"f": "f", "d": "d", "ub": "ub"}.get(m.group(2), "i")
        return _arr(toks[-1], kind)
    vals = [_f(t) for t in toks]
    if any(v is None for v in vals):
        return None
    if m.group(2) == "ub":
        vals = [v / 255.0 for v in vals]
    return vals


class Prim:
    __slots__ = ("mode", "verts", "tc0", "tc1", "colors_in", "st", "alpha")

    def __init__(self, mode, st):
        self.mode, self.st = mode, st
        self.verts, self.tc0, self.tc1, self.colors_in = [], [], 0, 0
        self.alpha = st["color"][3]


class SpyLog:
    """an mglspy log read for what each frame draws: {frame: set(COVERAGE items)}, for the frames
    logged in full (inside MGLSPY_FRAMES, or MGLSPY_OUTSIDE=all) and ended by a swap"""

    def __init__(self, path, session=None):
        self.path, self.notes, self.alarms = path, [], []
        self.frames = {}
        self._read(path, session)

    def _read(self, path, want):
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError as e:
            raise ShotError("mglspy log %s: %s" % (path, e))
        lines = data.decode("latin-1").splitlines()
        starts = [i for i, ln in enumerate(lines) if ln.startswith("# mglspy ")]
        if not starts:
            raise ShotError("%s: not an mglspy log (no '# mglspy' header)" % path)
        sess = []
        for k, i in enumerate(starts):
            m = re.search(r"session=(\d+)", lines[i])
            end = starts[k + 1] if k + 1 < len(starts) else len(lines)
            sess.append((int(m.group(1)) if m else k + 1, i, end))
        if want is not None:
            pick = [s for s in sess if s[0] == want]
            if not pick:
                raise ShotError("%s: no session %d (it holds %s)" % (path, want, [s[0] for s in sess]))
        else:
            pick = [s for s in sess if any(ln.startswith("@window ") for ln in lines[s[1]:s[2]])]
            if len(sess) == 1:
                pick = sess
            if len(pick) != 1:
                raise ShotError("%s holds %d sessions, %d with a frame window: name one with "
                                "--spy-session" % (path, len(sess), len(pick)))
        num, a, b = pick[0]
        self.session = num
        self._replay(lines[a:b], a + 1)

    def _replay(self, lines, first_lineno):
        outside = "state"
        st = {"proj": "identity", "mode": GL_MODELVIEW, "pstack": [], "unit": 0,
              "tex": {0: False, 1: False}, "blend": False, "atest": False, "dtest": False,
              "drange": (0.0, 1.0), "maxspan": 1.0, "dmask": True, "color": (1.0, 1.0, 1.0, 1.0),
              "tc0": None}
        cur, inwin, prim, pending = 1, False, None, None
        items = set()
        for k, line in enumerate(lines):
            lineno = first_lineno + k
            if line.startswith("#"):
                m = re.match(r"^# log (.*) max=(\d+) frames=(\S+) outside=(\S+)", line)
                if m:
                    outside = m.group(4)
                continue
            if line.startswith("!!!"):
                self.alarms.append(line)
                continue
            if line.startswith("."):
                if pending == "ae" and line.startswith(".ae ") and prim is not None:
                    self._ae(prim, line, st)
                continue
            pending = None
            if line.startswith("@"):
                w = line.split()
                if w[0] == "@window":
                    inwin = True
                elif w[0] == "@window-end":
                    inwin = False
                elif w[0] == "@swap":
                    try:
                        n = int(w[1])
                    except (IndexError, ValueError):
                        continue
                    if n != cur:
                        self.notes.append("mglspy line %d: @swap %d where frame %d was expected" % (lineno, n, cur))
                    if inwin or outside == "all":
                        self.frames[n] = items
                    items, cur, prim = set(), n + 1, None
                elif w[0] == "@cap":
                    self.notes.append("mglspy log capped at line %d: the frames after it are missing" % lineno)
                    break
                continue
            toks = line.split()
            if not toks:
                continue
            name, args = toks[0], toks[1:]
            prim = self._call(name, args, st, prim, items)
            if name == "glArrayElement":
                pending = "ae"

    def _ae(self, prim, line, st):
        """glArrayElement's '.ae <i> v:[..] c:[..] t:[..]': a vertex, its colour and texcoord"""
        parts = dict(p.split(":", 1) for p in line.split()[2:] if ":" in p)
        v = _arr(parts.get("v", ""), "f")
        if v:
            prim.verts.append(tuple(v[:3]) + ((0.0,) if len(v) < 3 else ()))
        if "c" in parts:
            prim.colors_in += 1
        t = _arr(parts.get("t", ""), "f")
        if t:
            prim.tc0.append(tuple(t[:2]))

    def _call(self, name, a, st, prim, items):
        g = lambda i: _f(a[i]) if i < len(a) else None  # noqa: E731
        if name == "glBegin":
            return Prim(g(0), dict(st, tex=dict(st["tex"])))
        if name == "glEnd":
            if prim is not None:
                items |= classify_prim(prim)
            return None
        if prim is not None and re.match(r"^glVertex[234]", name):
            v = _vec(name, a)
            if v:
                prim.verts.append((v[0], v[1], v[2] if len(v) > 2 else 0.0))
                prim.tc0.append(st["tc0"])
            return prim
        if re.match(r"^glColor[34]", name):
            v = _vec(name, a)
            if v:
                st["color"] = tuple(v) + ((1.0,) if len(v) == 3 else ())
                if prim is not None:
                    prim.colors_in += 1
                    prim.alpha = st["color"][3]
            return prim
        if re.match(r"^glTexCoord2", name):
            v = _vec(name, a)
            if v:
                st["tc0"] = (v[0], v[1])
            return prim
        if re.match(r"^glMTexCoord2", name) or re.match(r"^glMultiTexCoord2", name):
            unit = g(0)
            v = _vec(re.sub(r"^glMultiTexCoord", "glMTexCoord", name), a[1:]) if a else None
            if unit in (GL_TEXTURE0_SGIS, GL_TEXTURE0_ARB):
                if v:
                    st["tc0"] = (v[0], v[1])
            elif prim is not None:
                prim.tc1 += 1
            return prim
        if name in ("glEnable", "glDisable"):
            on, cap = name == "glEnable", g(0)
            if cap == GL_TEXTURE_2D:
                st["tex"][st["unit"]] = on
            elif cap == GL_BLEND:
                st["blend"] = on
            elif cap == GL_ALPHA_TEST:
                st["atest"] = on
            elif cap == GL_DEPTH_TEST:
                st["dtest"] = on
            return prim
        if name in ("glSelectTextureSGIS", "glActiveTextureARB"):
            t = g(0)
            st["unit"] = 1 if t in (GL_TEXTURE1_SGIS, GL_TEXTURE0_ARB + 1) else 0
            return prim
        if name == "glMatrixMode":
            st["mode"] = g(0)
            return prim
        if st["mode"] == GL_PROJECTION:
            if name == "glLoadIdentity":
                st["proj"] = "identity"
            elif name in ("glOrtho", "glFrustum"):
                # onto identity only: anything else is a product this table does not know
                kind = "ortho" if name == "glOrtho" else "frustum"
                st["proj"] = kind if st["proj"] == "identity" else "matrix"
            elif name in ("glLoadMatrixf", "glLoadMatrixd"):
                st["proj"] = "matrix"
            elif name in ("glMultMatrixf", "glMultMatrixd", "glRotatef", "glRotated",
                          "glScalef", "glScaled", "glTranslatef", "glTranslated"):
                if st["proj"] == "identity":
                    st["proj"] = "matrix"
            elif name == "glPushMatrix":
                st["pstack"].append(st["proj"])
            elif name == "glPopMatrix" and st["pstack"]:
                st["proj"] = st["pstack"].pop()
        if name == "glDepthRange":
            n_, f_ = g(0), g(1)
            if n_ is not None and f_ is not None:
                st["drange"] = (n_, f_)
                st["maxspan"] = max(st["maxspan"], abs(f_ - n_))
            return prim
        if name == "glDepthMask":
            st["dmask"] = bool(g(0))
            return prim
        if name == "glTexSubImage2D" and st["proj"] == "frustum":
            items.add("dynamic_light")
        return prim


def _close(a, b):
    return abs(a - b) <= EPS


def classify_prim(p):
    """the COVERAGE items one glBegin/glEnd draws, by the shape Quake II gives each kind of draw
    (README "shotmatch: coverage"); an unknown projection classifies nothing"""
    st, n, out = p.st, len(p.verts), set()
    tex = st["tex"].get(0, False)
    if not n:
        return out
    if st["proj"] == "ortho":
        if p.mode == P_QUADS and n % 4 == 0:
            for q in range(0, n, 4):
                vs, ts = p.verts[q:q + 4], p.tc0[q:q + 4]
                if not tex:
                    continue
                w = max(v[0] for v in vs) - min(v[0] for v in vs)
                h = max(v[1] for v in vs) - min(v[1] for v in vs)
                ext = None
                if all(t is not None for t in ts):
                    ext = (max(t[0] for t in ts) - min(t[0] for t in ts),
                           max(t[1] for t in ts) - min(t[1] for t in ts))
                if _close(w, 8) and _close(h, 8) and ext and _close(ext[0], 0.0625) and _close(ext[1], 0.0625):
                    out.add("console_text")
                elif w <= 64 and h <= 64:
                    out.add("hud")
                else:
                    out.add("pic_2d")
        return out
    if st["proj"] != "frustum":
        return out
    if p.mode == P_POLYGON and tex and not st["blend"]:
        out.add("world")
    if p.mode in (P_POLYGON, P_TRIANGLE_FAN) and tex and st["blend"] and p.alpha < 1.0 - EPS:
        out.add("alpha_surface")
    if p.mode == P_TRIANGLE_FAN and tex and not p.colors_in and not p.tc1:
        out.add("warp")
    if p.mode in (P_TRIANGLE_STRIP, P_TRIANGLE_FAN) and p.colors_in >= n:
        out.add("alias_model")
        span = abs(st["drange"][1] - st["drange"][0])
        if span <= 0.31 * st["maxspan"] + EPS:
            out.add("weapon")
    if p.mode == P_QUADS and n >= 4:
        ts = [t for t in p.tc0 if t is not None]
        corners = len(ts) == n and all((_close(t[0], 0) or _close(t[0], 1)) and
                                       (_close(t[1], 0) or _close(t[1], 1)) for t in ts)
        if tex and corners and (st["atest"] or st["blend"]):
            out.add("sprite_or_beam")
        elif tex and not corners and not st["blend"]:
            out.add("sky")
        if not tex and st["blend"] and not st["dtest"] and all(
                _close(v[0], 10) and _close(abs(v[1]), 100) and _close(abs(v[2]), 100) for v in p.verts):
            out.add("polyblend")
    if p.mode == P_TRIANGLE_STRIP and not tex and st["blend"] and not st["dmask"] and not p.colors_in:
        out.add("sprite_or_beam")
    return out


# ---- inputs ------------------------------------------------------------------------------------
def parse_box(s):
    try:
        v = [int(x) for x in s.split(",")]
    except ValueError:
        v = []
    if len(v) != 4:
        raise ShotError("--mask %r: want x,y,w,h" % s)
    return tuple(v)


def parse_range(s):
    m = re.match(r"^(\d+)-(\d+)$", s or "")
    if not m or int(m.group(1)) > int(m.group(2)):
        raise ShotError("--frames %r: want A-B" % s)
    return int(m.group(1)), int(m.group(2))


def unproven_packets(rdir):
    """why this run folder's mglx log does not prove that mglx wrote no packet (None when it
    does, or when the run is not an mglx run): v2run.mglx_packet_proof, the .243 rule"""
    lp = os.path.join(rdir, "mglx.log")
    is_mglx = os.path.exists(lp)
    res = {}
    try:
        with open(os.path.join(rdir, "results.json")) as f:
            res = json.load(f)
        is_mglx = is_mglx or "mglx_log" in res or bool(res.get("mglx"))
    except (OSError, ValueError):
        pass
    if not is_mglx:
        return None
    if V2 not in sys.path:
        sys.path.insert(0, V2)
    import v2run
    log = None
    if os.path.exists(lp):
        with open(lp, "rb") as f:
            log = f.read()
    ok, why, _ = v2run.mglx_packet_proof(log, res.get("mglx_emitter"))
    return None if ok else why


def unverified_lines(rdir):
    """what makes this run no evidence, by gate.py's rule (its "no !!!", "game folder put back"
    and "mglx log" checks): the results.json "unverified" lines, a restore_error or a kill, no
    results.json at all, and for an mglx run its saved log read again (v2run.mglx_log_checks:
    another build's first line, a STUB, an UNSUPPORTED or a cap). [] = none."""
    try:
        with open(os.path.join(rdir, "results.json")) as f:
            res = json.load(f)
    except (OSError, ValueError) as e:
        return ["no readable results.json (%s)" % e]
    out = list(res.get("unverified") or [])
    if res.get("restore_error"):
        out.append("restore_error: %s" % res["restore_error"])
    if res.get("killed") or "killed" in (res.get("note") or ""):
        out.append("quake2.exe was killed")
    m = res.get("mglx")
    if m or "mglx_log" in res:
        if V2 not in sys.path:
            sys.path.insert(0, V2)
        import v2run
        lp = os.path.join(rdir, "mglx.log")
        log = None
        if os.path.exists(lp):
            with open(lp, "rb") as f:
                log = f.read()
        _, lines = v2run.mglx_log_checks((m or {}).get("expected") or "", log,
                                         res.get("mglx_log") or v2run.MGLX_LOG_PATH)
        out += [x for x in lines if x not in out]
    return out


def batch_windows(bdir, root, spies, step_c=False):
    """[(name, {role: Run}, spy path or None, why)] from a v2batch.py batch's summary.json; a
    window with an mglx run whose log does not prove no packet is refused unless step_c"""
    sp = os.path.join(bdir, "summary.json")
    try:
        with open(sp) as f:
            summ = json.load(f)
    except (OSError, ValueError) as e:
        raise ShotError("%s: %s" % (sp, e))
    groups = collections.OrderedDict()
    for c in summ.get("cells", []):
        m = ROLE_RE.match(c.get("label") or "")
        if not m:
            continue
        groups.setdefault(m.group(2), {})[m.group(1)] = c
    if not groups:
        raise ShotError("%s: no cell labelled r1_/r2_/m1_/m2_<window>" % sp)
    out = []
    for gname, cells in groups.items():
        missing = [r for r in ROLES if r not in cells]
        bad = [r for r in ROLES if r in cells and not cells[r].get("run")]
        if missing or bad:
            out.append((gname, None, None, "the batch has no %s run of window %s"
                        % ("/".join(r.upper() for r in missing + bad), gname)))
            continue
        dirs = {r: os.path.join(root, cells[r]["run"]) for r in ROLES}
        pk = [(r, unproven_packets(dirs[r])) for r in ROLES] if not step_c else []
        pk = [(r, w) for r, w in pk if w]
        if pk:
            out.append((gname, None, None, "PACKETS - no step C on silicon (plan 6.5; --step-c for "
                        "plans/mglx_shot_c.json): " + "; ".join("%s: %s" % (r.upper(), w) for r, w in pk)))
            continue
        uv = [(r, unverified_lines(dirs[r])) for r in ROLES]
        uv = [(r, w) for r, w in uv if w]
        if uv:
            out.append((gname, None, None, "UNVERIFIED - a run that is no evidence (gate.py's rule): "
                        + "; ".join("%s: %s" % (r.upper(), w[0][:160]) for r, w in uv)))
            continue
        spy = spies.get(gname)
        if spy is None:
            for r in ROLES:
                for fn in sorted(os.listdir(dirs[r])) if os.path.isdir(dirs[r]) else ():
                    if re.match(r"(?i)^mglspy.*\.log$", fn):
                        spy = os.path.join(dirs[r], fn)
                        break
                if spy:
                    break
        out.append((gname, dirs, spy, None))
    return out


def text_report(res):
    out = []
    for w in res["windows"]:
        out.append("shotmatch window %s%s" % (w["name"], " (%dx%d)" % tuple(w["size"]) if w.get("size") else ""))
        for r in ROLES:
            if w.get("runs"):
                out.append("  %s %s" % (r.upper(), w["runs"].get(r)))
        if w.get("mask"):
            out.append("  mask %s%s" % (" ".join("%d,%d,%d,%d" % tuple(b) for b in w["mask"]),
                                        "" if not w.get("mask_learnt") else " (learnt: %s)" % "; ".join(
                                            "%s in swaps %s" % (",".join(map(str, x["box"])), short_list(x["frames"], 6))
                                            for x in w["mask_learnt"])))
        if w.get("offsets"):
            out.append("  offsets against R1: " + ", ".join("%s %+d" % (k.upper(), v) for k, v in w["offsets"].items()))
        for f in w.get("frames", []):
            def pr(k):
                x = f[k]
                if x["frame"] is None:
                    return "%s none" % k.upper()
                s = "%s=%d %dpx" % (k.upper(), x["frame"], x["pixels"])
                if x.get("pixels"):
                    s += " d%d %dbox" % (x.get("max_delta", 0), len(x.get("boxes", [])))
                if x["match"] != "unique":
                    s += " " + x["match"].upper()
                return s
            flag = {"clean": "pass" if f.get("pass") else "FAIL", "noisy": "", "edge": "",
                    "ambiguous": ""}[f["kind"]]
            line = "  %5d %-9s %-4s %s | %s | %s" % (f["r1"], f["kind"], flag, pr("r2"), pr("m1"), pr("m2"))
            if f.get("why"):
                line += "  (" + f["why"] + ")"
            out.append(line)
            for rv in f.get("review", []):
                out.append("!!! swap %d (noisy) needs a person: %s" % (f["r1"], rv))
        for n in w.get("notes", []):
            out.append(n if n.startswith("!!!") else "  note: " + n)
        cov = ", ".join(w.get("covers") or []) or "nothing known"
        out.append("  covers: %s%s" % (cov, "" if w.get("coverage_source") else " (no mglspy log)"))
        line = "VERDICT %s: %s - %d clean, %d noisy, %d ambiguous, %d edge frame(s), %d differing pixel(s)" % (
            w["name"], w["verdict"], w["clean_frames"], w["noisy_frames"], w["ambiguous_frames"],
            w["edge_frames"], w["differing_pixels"])
        out.append(line)
        for why in w["why"]:
            out.append("!!! %s: %s" % (w["name"], why))
    if res.get("coverage_missing"):
        out.append("!!! coverage missing across these windows: " + ", ".join(res["coverage_missing"]))
    out.append("SHOTMATCH: %s" % res["verdict"])
    return "\n".join(out)


def check(windows, opts):
    """[(name, runs-or-None, spy, why)] -> the verdict dict"""
    res = {"tool": "shotmatch", "version": 1, "min_clean": opts.min_clean, "windows": []}
    for name, runs, spy, why in windows:
        if runs is None:
            res["windows"].append({"name": name, "pass": False, "verdict": "INSUFFICIENT",
                                   "why": [why], "clean_frames": 0, "noisy_frames": 0,
                                   "ambiguous_frames": 0, "edge_frames": 0, "differing_pixels": 0,
                                   "covers": [], "frames": []})
            continue
        sp, spy_err = None, None
        if spy:
            try:
                sp = (SpyLog(spy, opts.spy_session), opts.spy_offset)
            except ShotError as e:
                spy_err = "!!! the mglspy log could not be read, coverage unknown: %s" % e
        w = Window(name, runs, opts, opts.frames, sp).run()
        if spy_err:
            w["notes"].append(spy_err)
            w["coverage_source"] = spy
        if opts.batch and w.get("swaps"):
            w["name"] = "%s %d-%d" % (name, w["swaps"][0], w["swaps"][1])
        res["windows"].append(w)
    covered = set()
    for w in res["windows"]:
        covered.update(w.get("covers") or [])
    res["coverage_missing"] = [c for c in COVERAGE if c not in covered]
    vs = [w["verdict"] for w in res["windows"]]
    res["verdict"] = ("FAIL" if "FAIL" in vs else "INSUFFICIENT" if any(v != "PASS" for v in vs)
                      else "PASS") if vs else "INSUFFICIENT"
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    for r in ROLES:
        ap.add_argument("--" + r, help="%s's frame directory" % r.upper())
    ap.add_argument("--batch", help="a v2batch.py batch folder of plans/mglx_shot.json")
    ap.add_argument("--root", default=V2, help="where a batch's run paths start (voodoo2/)")
    ap.add_argument("--name", help="the window's name (default: its swaps, A-B)")
    ap.add_argument("--frames", help="only R1's swaps A-B")
    ap.add_argument("--mask", action="append", default=[], help="x,y,w,h left out (repeat)")
    ap.add_argument("--no-auto-cursor", dest="auto_cursor", action="store_false")
    ap.add_argument("--cursor-max", type=int, default=CURSOR_MAX)
    ap.add_argument("--window", type=int, default=WINDOW)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--ratio", type=float, default=RATIO)
    ap.add_argument("--floor", type=int, default=FLOOR)
    ap.add_argument("--min-clean", type=int, default=MIN_CLEAN)
    ap.add_argument("--review-ratio", type=float, default=REVIEW_RATIO)
    ap.add_argument("--review-floor", type=int, default=REVIEW_FLOOR)
    ap.add_argument("--spy", action="append", default=[],
                    help="an mglspy log of the window (batch: GROUP=LOG, repeat)")
    ap.add_argument("--spy-offset", type=int, default=0, help="mglspy frame = swap + N")
    ap.add_argument("--spy-session", type=int)
    ap.add_argument("-o", "--out", help="write the verdict JSON here (gate.py --shots)")
    ap.add_argument("--step-c", action="store_true",
                    help="with --batch: take mglx runs that wrote packets (plans/mglx_shot_c.json only)")
    ap.add_argument("--json", action="store_true", help="print the JSON, not the text report")
    a = ap.parse_args(argv)
    if _IMPORT_ERROR:
        print("shotmatch: needs numpy and Pillow (%s)" % _IMPORT_ERROR, file=sys.stderr)
        return 2
    try:
        a.mask = [parse_box(m) for m in a.mask]
        a.frames = parse_range(a.frames) if a.frames else None
        if a.window < 0 or a.cursor_max < 1 or a.min_clean < 1:
            raise ShotError("--window, --cursor-max and --min-clean must be positive")
        if a.batch:
            if any(getattr(a, r) for r in ROLES):
                raise ShotError("--batch or --r1/--r2/--m1/--m2, not both")
            spies = {}
            for s in a.spy:
                if "=" not in s:
                    raise ShotError("--spy %r: with --batch, GROUP=LOG" % s)
                k, v = s.split("=", 1)
                spies[k] = v
            windows = batch_windows(a.batch, a.root, spies, a.step_c)
            wins = []
            for gname, dirs, spy, why in windows:
                if dirs is None:
                    wins.append((gname, None, None, why))
                    continue
                try:
                    wins.append((gname, {r: Run(r, dirs[r]) for r in ROLES}, spy, None))
                except ShotError as e:
                    wins.append((gname, None, None, str(e)))
        else:
            miss = [r for r in ROLES if not getattr(a, r)]
            if miss:
                raise ShotError("give --batch, or all of --r1 --r2 --m1 --m2 (missing %s)"
                                % ", ".join("--" + r for r in miss))
            if len(a.spy) > 1:
                raise ShotError("one --spy log for one window")
            runs = {r: Run(r, getattr(a, r)) for r in ROLES}
            nums = sorted(n for n in runs["r1"].frames
                          if a.frames is None or a.frames[0] <= n <= a.frames[1])
            name = a.name or ("%d-%d" % (nums[0], nums[-1]) if nums else "empty")
            wins = [(name, runs, a.spy[0] if a.spy else None, None)]
        res = check(wins, a)
    except ShotError as e:
        print("shotmatch: %s" % e, file=sys.stderr)
        return 2
    if a.out:
        with open(a.out, "w") as f:
            json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1) if a.json else text_report(res))
    return EXIT[res["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
