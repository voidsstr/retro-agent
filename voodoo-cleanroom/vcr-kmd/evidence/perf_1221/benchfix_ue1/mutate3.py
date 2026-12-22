"""Mutation check for the g2on3 fix: each mutation re-opens one hole the fix closed; the new
tests must fail on every one. Mutates ONLY the benchfix-ue1 worktree's v56k_bench.py and
restores it (md5-checked) after each run."""
import ast, hashlib, re, subprocess, sys
from pathlib import Path

W = Path("/home/voidsstr/development/retro-agent/.claude/worktrees/benchfix-ue1")
P = W / "scripts/benchmarks/v56k_bench.py"
S = Path("/tmp/claude-1000/s/853737761776/scratchpad/ue1gate1222")
BACKUP = S / "r2" / "v56k_bench.fixed3.py"
OLDFILE = S / "old/v56k_bench_old.py"
TEST = "tests/python/test_v56k_bench_g2on3.py"
good = BACKUP.read_bytes()
GOOD_MD5 = hashlib.md5(good).hexdigest()
assert hashlib.md5(P.read_bytes()).hexdigest() == GOOD_MD5, "worktree file differs from the backup"
src = good.decode()

# the comment: the new block vs the false one it replaced
new_c = src[src.index('        # "<api>+ours" (e.g. glide+ours, 2026-12-21)'):src.index('        ours = str(api).endswith("+ours")')]
o = OLDFILE.read_text()
old_c = o[o.index('        # "<api>+ours" (e.g. glide+ours, 2026-12-21)'):o.index('        ours = str(api).endswith("+ours")')]

M = [
 ("M05", "g2on3 vars on the OpenGL/D3D lanes", [(r'''        if self.api != "glide":
            return env, None
        env = dict(env or {})''', r'''        env = dict(env or {})''', None)]),
 ("M06", "no path comparison", [(r'''    wrong = [p for p in out["over"] if _winpath_key(p) != _winpath_key(expected)]''', r'''    wrong = []''', None)]),
 ("M07", "case-sensitive path comparison", [(r'''    return str(path or "").strip().strip('"').replace("/", "\\").casefold()''', r'''    return str(path or "").strip().strip('"').replace("/", "\\")''', None)]),
 ("M08", "only the first over line judged", [(r'''    wrong = [p for p in out["over"] if''', r'''    wrong = [p for p in out["over"][:1] if''', None)]),
 ("M09", "no log taken as ok", [(r'''    if log_text is None:
        return done("driver-unverified", "g2on3 wrote no log"''', r'''    if log_text is None:
        return out
    if False:
        return done("driver-unverified", "g2on3 wrote no log"''', None)]),
 ("M10", "NOT FOUND ignored", [("    if nf:\n", "    if False:\n", None)]),
 ("M11", "entry points missing ignored", [("    if miss:\n", "    if False:\n", None)]),
 ("M12", "REFUSED names stop at a space", [(r'''G2ON3_REFUSED_RE = re.compile(r"(?m)^REFUSED (.+?) \(refusal #\d+\)")''', r'''G2ON3_REFUSED_RE = re.compile(r"(?m)^REFUSED (\S+) \(refusal #\d+\)")''', None)]),
 ("M13", "per-call lines not counted", [(r'''"per_call": len(G2ON3_PER_CALL_RE.findall(text))''', r'''"per_call": 0''', None)]),
 ("M14", "another glide2x's banner ignored", [(r'''    other_glide2 = bool(banner) and "g2on3" not in banner.casefold()''', r'''    other_glide2 = False''', None)]),
 ("M15", "+ours on another glide2x only noted", [(r'''        if ours:
            return done("driver-unverified",''', r'''        if False:
            return done("driver-unverified",''', None)]),
 ("M16", "a g2on3 log beside another banner accepted", [(r'''        if text.strip():
            return done("driver-unverified",''', r'''        if False:
            return done("driver-unverified",''', None)]),
 ("M17", "apply never fails the row", [(r'''    if set_status and g["status"] in G2ON3_FAILS:''', r'''    if False:''', None)]),
 ("M18", "apply keeps the claimed md5", [(r'''        row["glide3x_md5"] = g["md5"]''', r'''        pass''', None)]),
 ("M19", "apply takes an unverified verdict's md5", [(r'''    if g["status"] in ("ok", "driver-mismatch") and re.fullmatch(r"[0-9a-f]{32}", g.get("md5") or ""):''', r'''    if re.fullmatch(r"[0-9a-f]{32}", g.get("md5") or ""):''', None)]),
 ("M22", "DeusExIntro.prepare skips the log", [(r'''        await self._stage_glide(box)
        await self._g2on3_ready(box, env)''', r'''        await self._stage_glide(box)''', 2)]),
 ("M23", "UT99Bench.launch_bat bypasses g2on3_env", [(r'''[f'set {k}={v}' for k, v in self.g2on3_env(env).items()]''', r'''[f'set {k}={v}' for k, v in env.items()]''', None)]),
 ("M24", "the log is not kept locally", [(r'''                saved.write_bytes(data)''', r'''                pass''', None)]),
 ("M25", "an unclosed game's log read anyway", [(r'''        elif not reachable:''', r'''        elif False:''', None)]),
 ("M26", "an unreadable log taken for no log", [(r'''                if there:
                    why = f"g2on3's log''', r'''                if False:
                    why = f"g2on3's log''', None)]),
 ("M27", "a relative path accepted", [(r'''            if not _winpath_absolute(g["loaded"]):''', r'''            if False:''', None)]),
 ("M28", "the loaded file not hashed on the box", [(r'''                ident = await file_identity(box, g["loaded"])''', r'''                ident = {"size": "", "md5": "-"}''', None)]),
 ("M29", "ok accepted without an md5", [(r'''                if g["status"] == "ok" and not g["md5"]:''', r'''                if False:''', None)]),
 ("M30", "check inside the timed window", [(r'''    t_launch = time.time()
    last_poll = 0.0''', r'''    t_launch = time.time()
    await g2on3_after_cell(box, title, args, "early", "", "", True, None)
    last_poll = 0.0''', None)]),
 ("M31", "check before the close", [("    unkillable = False\n", "    unkillable = False\n    await g2on3_after_cell(box, title, args, \"early\", \"\", \"\", True, None)\n", None)]),
 ("M32", "failed cells lose the verdict", [(r'''        apply_g2on3(row, g2, set_status=False)     # the failure stays the status''', r'''        pass''', None)]),
 ("M33", "measured cells lose the verdict", [("    apply_g2on3(row, g2)\n", "    pass\n", None)]),
 ("M34", "driver-unverified not flagged in the fps line", [('                                                       "driver-unverified",\n', '', None)]),
 ("M35", "every eff record carries glide3x_source", [(r'''    if src:
        out["glide3x_source"] = src''', r'''    out["glide3x_source"] = src''', None)]),
 ("M36", "the claim line drops the source", [(r'''                    + (f" - {eff['glide3x_source']}" if eff.get("glide3x_source") else ""))''', r'''                    )''', None)]),
 ("M37", "the false comment restored", [(new_c, old_c, None)]),
 ("M38", "unverified line drops its md5 word", [(r'''                f"{g['expected']}: glide3x.dll md5 UNVERIFIED")''', r'''                f"{g['expected']}")''', None)]),
 ("M39", "the line ignores the md5 read back", [(r'''    md5 = (g.get("md5") or "")[:12] or "UNREAD"''', r'''    md5 = "UNREAD"''', None)]),
 ("M40", "versions.json does not get the verdict", [(r'''    if versions is not None:
        versions.setdefault("g2on3", {})''', r'''    if False:
        versions.setdefault("g2on3", {})''', None)]),
 ("M41", "a raising check loses the row", [(r'''    except Exception as e:      # noqa: BLE001 - the cell's row must survive its own check''', r'''    except ZeroDivisionError as e:      # noqa: BLE001 - the cell's row must survive its own check''', None)]),
 ("M44", "reachable not passed to the check", [(r'''row.get("glide3x_md5", ""), not unkillable, versions)''', r'''row.get("glide3x_md5", ""), True, versions)''', None)]),
 ("M45", "no claim-diff note", [(r'''        if g["status"] == "ok" and re.fullmatch(r"[0-9a-f]{32}", claim) and g.get("md5") != claim:''', r'''        if False:''', None)]),
 ("M46", "Unreal1.launch_bat bypasses g2on3_env", [(r'''for k, v in self.g2on3_env(env).items():''', r'''for k, v in env.items():''', None)]),
 # ---- round 1's mutants whose text moved in round 2, re-aimed at the same holes ----
 ("M01", "+ours: FX_G2ON3_GLIDE3 not added", [(r"""        elif not g3_keys and self.local_glide:
            add["FX_G2ON3_GLIDE3"]""", r"""        elif False:
            add["FX_G2ON3_GLIDE3"]""", None)]),
 ("M02", "auto FX_G2ON3_LOG beats an explicit one", [(r"""        if not log_keys:
            add["FX_G2ON3_LOG"] = self.g2on3_log""", r"""        if True:
            add["FX_G2ON3_LOG"] = self.g2on3_log""", None), (r"""        return {**add, **env}, plan""", r"""        return {**env, **add}, plan""", None)]),
 ("M03", "auto FX_G2ON3_GLIDE3 beats an explicit one", [(r"""        if g3:
            expected = g3
        elif not g3_keys and self.local_glide:""", r"""        if False:
            expected = g3
        elif self.local_glide:""", None), (r"""        return {**add, **env}, plan""", r"""        return {**env, **add}, plan""", None)]),
 ("M04", "blank FX_G2ON3_GLIDE3 read as not set", [(r"""        elif not g3_keys and self.local_glide:""", r"""        elif not g3 and self.local_glide:""", None)]),
 ("M20", "prepare does not delete the log", [(r"""        out = await box.exec_(f'cmd /c if exist "{log_}\\*" (echo V56K-G2ON3-LOG-IS-A-FOLDER) '
                              f'else (del /f /q "{log_}")')""", r"""        out = ''""", None)]),
 ("M21", "prepare does not prove the log gone", [(r"""        if await _IdTech3Bench._exists(box, log_):
            raise RetroProtocolError(""", r"""        if False:
            raise RetroProtocolError(""", None)]),
 ("M42", "the banner not read from the game log", [(r"""    return found[-1] if found and found[-1] else None""", r"""    return None""", None)]),
 ("M43", "the FIRST banner taken", [(r"""    return found[-1] if found and found[-1] else None""", r"""    return found[0] if found and found[0] else None""", None)]),
 # ---- round 2: the review's findings ----
 ("N01", "a relative / driveless value taken", [(r"""    if not re.match(r"[A-Za-z]:\\", v):
        return""", r"""    if False:
        return""", None)]),
 ("N02", "wildcards and cmd characters taken", [(r"""    if bad:
        return f"holds""", r"""    if False:
        return f"holds""", None)]),
 ("N03", "a trailing backslash taken", [(r"""    if v.endswith("\\"):""", r"""    if False:""", None)]),
 ("N04", "a log name with no extension taken", [(r"""    elif not re.search(r"\.[A-Za-z0-9]{1,8}$", v.rsplit("\\", 1)[-1]):""", r"""    elif False:""", None)]),
 ("N05", "a Glide 3 not ending in .dll taken", [(r"""        if not v.casefold().endswith(".dll"):""", r"""        if False:""", None)]),
 ("N06", "white space at an end taken", [(r"""    if v != v.strip():""", r"""    if False:""", None)]),
 ("N07", "forward slashes taken", [(r"""    if "/" in v:""", r"""    if False:""", None)]),
 ("N08", "an empty folder name taken", [(r"""    if "\\\\" in v:""", r"""    if False:""", None)]),
 ("N09", "env names matched case-sensitively", [(r"""    keys = [k for k in (env or {}) if str(k).upper() == name.upper()]""", r"""    keys = [k for k in (env or {}) if str(k) == name]""", None)]),
 ("N10", "the FIRST spelling's value taken", [(r"""    return keys, (env[keys[-1]] if keys else None)""", r"""    return keys, (env[keys[0]] if keys else None)""", None)]),
 ("N11", "a name spelled twice taken", [(r"""            if len(keys) > 1:""", r"""            if False:""", None)]),
 ("N12", "no value checked at all", [(r"""        for name in G2ON3_ENV_NAMES:""", r"""        for name in ():""", None)]),
 ("N13", "values refused on the OpenGL/D3D lanes too", [(r"""        if self.api != "glide":
            return []
        out = []""", r"""        out = []""", None)]),
 ("N14", "prepare trusts main alone (no check of its own)", [(r"""        if probs:
            self._g2on3 = None""", r"""        if False:
            self._g2on3 = None""", None)]),
 ("N15", "prepare deletes before it checks", [(r"""        probs = self.g2on3_env_problems(env)
        if probs:""", r"""        await box.exec_(f'cmd /c del /f /q "{cmd_env_value(env, "FX_G2ON3_LOG")[1] or self.g2on3_log}"')
        probs = self.g2on3_env_problems(env)
        if probs:""", None)]),
 ("N16", "the del not guarded against a folder", [(r"""        out = await box.exec_(f'cmd /c if exist "{log_}\\*" (echo V56K-G2ON3-LOG-IS-A-FOLDER) '
                              f'else (del /f /q "{log_}")')""", r"""        out = await box.exec_(f'cmd /c del /f /q "{log_}"')""", None)]),
 ("N17", "the folder marker ignored", [(r"""        if "V56K-G2ON3-LOG-IS-A-FOLDER" in (out or ""):""", r"""        if False:""", None)]),
 ("N18", "the folder test on the bare name (a file reads as a folder)", [(r"""if exist "{log_}\\*" (echo""", r"""if exist "{log_}" (echo""", None)]),
 ("N19", "main: --env KEY with no '=' not refused", [(r"""    if bad_env:
        ap.error""", r"""    if False:
        ap.error""", None)]),
 ("N20", "main: the UE1 values not checked", [(r"""    if g2on3_probs:
        ap.error""", r"""    if False:
        ap.error""", None)]),
 ("N21", "main: Deus Ex not checked", [(r"""UE1_TIDS = ("ut", "ut99", "unrealgold", "deusex")""", r"""UE1_TIDS = ("ut", "ut99", "unrealgold")""", None)]),
 ("N22", "main's helper never reports", [(r"""        if probs:
            out.append(f"{t.tid}: """, r"""        if False:
            out.append(f"{t.tid}: """, None)]),
 ("N23", "loaded taken as drawn (no window needed)", [(r"""    if not opens:
        return done("driver-unverified",""", r"""    if False:
        return done("driver-unverified",""", None)]),
 ("N24", "a failed window (ctx 0) taken as drawn", [(r"""    if int(opens[-1], 16) == 0:""", r"""    if False:""", None)]),
 ("N25", "the FIRST window judged", [(r"""    if int(opens[-1], 16) == 0:""", r"""    if int(opens[0], 16) == 0:""", None)]),
 ("N26", "a raising check ignores the banner (round 1)", [(r"""        g = g2on3_verdict(None, plan.get("expected", "?"), glide2_banner(raw),
                          getattr(title, "local_glide", False))""", r"""        g = g2on3_verdict(None, plan.get("expected", "?"))""", None)]),
 ("N27", "a raising check forgets +ours", [(r"""        g = g2on3_verdict(None, plan.get("expected", "?"), glide2_banner(raw),
                          getattr(title, "local_glide", False))""", r"""        g = g2on3_verdict(None, plan.get("expected", "?"), glide2_banner(raw), False)""", None)]),
 ("N28", "a raising not-g2on3 check says nothing of the failure", [(r"""            g["extra"] = [f"(and {failed})"]""", r"""            pass""", None)]),
 ("N29", "an earlier attempt's log left in place", [(r"""        moved = _g2on3_set_aside(args.outdir, stem)""", r"""        moved = None""", None)]),
 ("N30", "an earlier attempt's log copied, not moved", [(r"""        old.rename(dest)""", r"""        dest.write_bytes(old.read_bytes())""", None)]),
 ("N31", "a second earlier log written over the first", [(r"""        while dest.exists():
            n += 1""", r"""        while False:
            n += 1""", None)]),
 ("N32", "versions.json without the window count", [(r"""                                   "over", "opens", "ctx", "refused",""", r"""                                   "over", "refused",""", None)]),
 ("N33", "the auto log added beside a case-variant", [(r"""        if not log_keys:
            add["FX_G2ON3_LOG"]""", r"""        if "FX_G2ON3_LOG" not in env:
            add["FX_G2ON3_LOG"]""", None)]),
 ("N34", "glide3_from_env case-sensitive", [(r"""                "glide3_from_env": bool(g3_keys), "glide3_env": g3}""", r"""                "glide3_from_env": "FX_G2ON3_GLIDE3" in env, "glide3_env": g3}""", None)]),
 ("N35", "log_from_env case-sensitive", [(r"""                "log_from_env": bool(log_keys),""", r"""                "log_from_env": "FX_G2ON3_LOG" in env,""", None)]),
 ("N36", "a refused cell keeps its stale plan", [(r"""            self._g2on3 = None
            raise RetroProtocolError("g2on3: " """, r"""            raise RetroProtocolError("g2on3: " """, None)]),
 ("N37", "a window open read from any grSstWin line", [(r"""G2ON3_OPEN_RE = re.compile(r"(?m)^grSstWinOpen\([^\r\n]*\) -> ctx ([0-9A-Fa-f]+)[ \t\r]*$")""", r"""G2ON3_OPEN_RE = re.compile(r"(?m)^grSstWin(?:Open|Close)[^\r\n]*?([0-9A-Fa-f]+)[ \t\r]*$")""", None)]),

 # ---- round 2b: an earlier attempt's versions.json entry follows its log into diag/ ----
 ("P01", "earlier entries not re-pointed", [(r"""                if earlier.get("log_saved") == str(moved[0]):
                    earlier["log_saved"] = str(moved[1]) if moved[1] else None""", r"""                if earlier.get("log_saved") == str(moved[0]):
                    pass""", None)]),
 ("P02", "a deleted log re-pointed to the string 'None'", [(r"""                    earlier["log_saved"] = str(moved[1]) if moved[1] else None""", r"""                    earlier["log_saved"] = str(moved[1])""", None)]),
 ("P03", "every earlier entry re-pointed, whatever it named", [(r"""                if earlier.get("log_saved") == str(moved[0]):""", r"""                if True:""", None)]),
 ("P04", "a deleted log reported as left in place", [(r"""            return old, None""", r"""            return old, old""", None)]),
 ("P05", "a moved log reported as left in place", [(r"""        return old, dest""", r"""        return old, old""", None)]),
 # ---- the reviewer's four survivors of round 1 ----
 ("R01", "only the LAST over line judged", [(r"""    wrong = [p for p in out["over"] if""", r"""    wrong = [p for p in out["over"][-1:] if""", None)]),
 ("R02", "NOT FOUND judged only without an over line", [("    if nf:\n", "    if nf and not over:\n", None)]),
 ("R03", "the data path forgets +ours", [(r"""                g = g2on3_verdict(data.decode("latin-1", "replace"), plan["expected"], banner,
                                  self.local_glide)""", r"""                g = g2on3_verdict(data.decode("latin-1", "replace"), plan["expected"], banner,
                                  False)""", None)]),
 ("R04", "run_one hands the check no game log", [(r"""    g2 = await g2on3_after_cell(box, title, args, run_stem(title.tid, res, depth, cfg), raw,""", r"""    g2 = await g2on3_after_cell(box, title, args, run_stem(title.tid, res, depth, cfg), "",""", None)]),
]
only = set(sys.argv[1:])
results = []
for mid, desc, reps in M:
    if only and mid not in only:
        continue
    text = src
    for old, new, nth in reps:
        n = text.count(old)
        if nth is None:
            assert n == 1, (mid, n, old[:80])
            text = text.replace(old, new)
        else:
            assert n > nth, (mid, n)
            i = -1
            for _ in range(nth + 1):
                i = text.index(old, i + 1)
            text = text[:i] + new + text[i + len(old):]
    ast.parse(text)
    P.write_text(text)
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=no",
                            "-rf", TEST], cwd=W, capture_output=True, text=True, timeout=600)
    finally:
        P.write_bytes(good)
        assert hashlib.md5(P.read_bytes()).hexdigest() == GOOD_MD5, "RESTORE FAILED"
    failed = sorted({ln.split("::", 1)[1].split(" ")[0] for ln in r.stdout.splitlines()
                     if ln.startswith("FAILED ")})
    verdict = "killed" if r.returncode != 0 and failed else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    results.append((mid, desc, verdict, failed))
    print(f"{mid} {verdict:8s} {desc}: {len(failed)} test(s) failed: {', '.join(f.replace('test_', '', 1)[:48] for f in failed)}", flush=True)
assert hashlib.md5(P.read_bytes()).hexdigest() == GOOD_MD5
print(f"restored: {P} md5 {GOOD_MD5}")
print(f"killed {sum(1 for r in results if r[2] == 'killed')}/{len(results)}")
