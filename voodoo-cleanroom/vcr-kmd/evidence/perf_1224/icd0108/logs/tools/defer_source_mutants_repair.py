"""Run every test in tests/python/test_icd_defer_source.py against a deliberate mutant of what it guards.

(The review repair's copy of logs/tools/defer_source_mutants.py, 2026-12-24: the branch is four commits -
736d51c on 413c1b2 - the runs log is test_icd_defer_source.RUNS_LOG, and glFlush's check and the superseded
release DLL 6ed90f9e have their own mutants. The original produced logs/defer/mutants/source_test_mutants.txt.)

Clean-room lane, ICD 0.1.108-defer (lever D). Host only: no fleet box, no VM, no share write.

Each test runs twice: as it is (it must pass: GREEN), then with one mutant in place (it must fail: RED).
A mutant is the state a later change could leave behind - a fork source with one fault, a preprocessed
tree with one fault, the debug DLL in the release's place, an evidence log with another verdict, a
launcher line that sets a switch - put where the test reads it, and taken out again afterwards:
  - fork sources: the module's source cache for the pin (_SRCS), the same text a fork commit would give;
  - preprocessed trees: the pin's export with drivers/glide copied and edited (the test file's _mutant);
  - evidence: the module's _ev reader;
  - the launcher mutant: one line appended to voodoo-cleanroom/tools/glide3rec_gen.py (tracked, this
    worktree's own uncommitted change) and the file's bytes put back, md5 checked, in a finally block; and
    the search's pathspecs without ":(glob)", and without voodoo-cleanroom/tools (the module's LAUNCH_PATHS);
  - the planted-fault tests themselves: the check they exercise replaced by one that finds nothing.
A test that skips in either run is reported SKIPPED, which proves nothing.

Usage: PYTHONDONTWRITEBYTECODE=1 TMPDIR=<scratch> python3 defer_source_mutants.py <retro-agent worktree> <out file>
"""
import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2])
sys.path.insert(0, str(ROOT / "tests" / "python"))
import test_icd_defer_source as T  # noqa: E402

lines = []


def outcome(fn, *args):
    try:
        fn(*args)
        return "pass", ""
    except AssertionError as e:
        return "fail", (str(e).splitlines() or ["assert"])[0][:220]
    except BaseException as e:   # pytest.skip raises an OutcomeException (a BaseException)
        if type(e).__name__ == "Skipped":
            return "skip", str(e)[:220]
        raise


def case(test, mutant, fn, args, setup, undo):
    """run fn(*args) as it is, then with setup() applied (undo() afterwards, whatever happens)"""
    base, why0 = outcome(fn, *args)
    try:
        setup()
        mut, why = outcome(fn, *args)
    finally:
        undo()
    verdict = ("RED" if (base, mut) == ("pass", "fail") else
               "SKIPPED" if "skip" in (base, mut) else
               "NOT CAUGHT" if mut == "pass" else f"BASE {base.upper()}")
    lines.append(f"{verdict:10s} {test}  <-  {mutant}")
    lines.append(f"           as it is: {base}{(' - ' + why0) if why0 else ''}")
    lines.append(f"           mutant:   {mut} - {why}")
    return verdict


def src_mutant(name):
    f, old, new, _, _ = T.SRC_MUTANTS[name]
    orig = T._srcs(T.PIN)
    T._SRCS[T.PIN] = T._edit(orig, f, old, new)


def src_undo():
    T._SRCS.pop(T.PIN, None)
    T._srcs(T.PIN)


def main():
    with tempfile.TemporaryDirectory(dir=None) as wk:
        lines.append(f"test file: {Path(T.__file__).resolve()}")
        lines.append(f"fork clone: {T._clone()}  pin {T.PIN}  base {T.INT}")
        work = Path(wk)
        base_p, base = T.check_preprocessed(T._tree(work, T.INT), T._compiled(T.INT))
        pin_p, pin = T.check_preprocessed(T._tree(work, T.PIN), T._compiled(T.PIN), base)
        census = (base_p, base, pin_p, pin)
        lines.append(f"preprocessed census: pin problems {len(pin_p)}, base problems {len(base_p)}")
        lines.append("")

        # the commits
        extra = "M\t" + T.GLIDE + "/fxapi.c"
        case("test_the_branch_is_four_commits_on_the_integration_head",
             "the last commit is said to change fxapi.c as well (CHANGED)", T.test_the_branch_is_four_commits_on_the_integration_head, (),
             lambda: T.CHANGED[(T.KT, T.PIN)].append(extra), lambda: T.CHANGED[(T.KT, T.PIN)].remove(extra))
        cut = [f for f in T._compiled(T.PIN) if f != "fxlsplit.c"]
        case("test_the_build_compiles_the_seventeen_driver_files_the_log_names",
             "the pin's build list without fxlsplit.c (a Makefile.mgw that dropped it)",
             T.test_the_build_compiles_the_seventeen_driver_files_the_log_names, (),
             lambda: T._COMPILED.__setitem__(T.PIN, cut), lambda: T._COMPILED.pop(T.PIN, None))

        # the source checks, each against the planted fault it names
        for test, mut in (("test_the_gate_names_every_glide_function_the_icd_imports", "gate_missing_a_name"),
                          ("test_fxg_h_brings_the_gate_to_every_file_but_the_glide_wrapper", "fxdefer_not_included"),
                          ("test_every_direct_glide_call_line_names_a_gated_function", "ungated_import"),
                          ("test_every_direct_glide_call_line_names_a_gated_function", "paren_in_a_macro"),
                          ("test_the_shadow_block_points_six_names_at_wrappers_that_call_the_gate", "shadow_before_undef"),
                          ("test_the_delay_lines_own_calls_are_made_where_nothing_is_held", "make_outside_flushing"),
                          ("test_every_extension_call_goes_through_a_pointer_the_hook_wraps", "unhooked_pointer"),
                          ("test_every_call_through_a_glide_pointer_comes_after_a_gate", "pointer_without_gate"),
                          ("test_every_call_through_a_glide_pointer_comes_after_a_gate", "address_passed_on"),
                          ("test_every_call_through_a_glide_pointer_comes_after_a_gate", "new_pointer"),
                          ("test_the_switches_are_read_from_the_environment_only_and_default_off", "defer_on_by_default"),
                          ("test_each_knob_reaches_only_its_own_calls_in_the_source", "white_on_fog"),
                          ("test_each_knob_reaches_only_its_own_calls_in_the_source", "knob_in_a_macro"),
                          ("test_glflush_makes_what_is_held_and_calls_no_glide_function", "glflush_hook_gone"),
                          ("test_glflush_makes_what_is_held_and_calls_no_glide_function", "glflush_calls_glide")):
            case(test, f"fork source with SRC_MUTANTS[{mut!r}]", getattr(T, test), (),
                 lambda m=mut: src_mutant(m), src_undo)

        # the preprocessed scan, against a mutant tree
        for test, mut in (("test_after_the_preprocessor_every_glide_call_is_the_gates_expansion", "pp_undef_a_gate"),
                          ("test_after_the_preprocessor_every_glide_call_is_the_gates_expansion", "pp_template_bare"),
                          ("test_every_extension_call_after_the_preprocessor_is_a_hooked_pointer", "pp_unhooked_member")):
            edits, _ = T.PP_MUTANTS[mut]
            mp, mc = T.check_preprocessed(T._mutant(work, mut, edits), T._compiled(T.PIN), base)
            holder = [census]
            case(test, f"the pin's tree with PP_MUTANTS[{mut!r}]", lambda: getattr(T, test)(holder[0]), (),
                 lambda mp=mp, mc=mc: holder.__setitem__(0, (base_p, base, mp, mc)),
                 lambda: holder.__setitem__(0, census))

        # the other files in the tree
        def plant_other():
            texts = T._others(T.PIN)
            texts["src/mesa/main/context.c"] += "\nstatic void planted(void) { grFlush(); }\n"
            T._OTHERS[T.PIN] = texts
        case("test_no_other_file_in_the_tree_calls_glide", "a grFlush() call planted in src/mesa/main/context.c",
             T.test_no_other_file_in_the_tree_calls_glide, (), plant_other, lambda: T._OTHERS.pop(T.PIN, None))

        # a launcher line that sets a switch, in a tracked file the search covers
        tool = ROOT / "voodoo-cleanroom" / "tools" / "glide3rec_gen.py"
        keep = tool.read_bytes()
        md5 = hashlib.md5(keep).hexdigest()

        def plant_tool():
            tool.write_bytes(keep + b'os.environ["RETROGL_DEFER"] = "940"   # deliberate mutant, removed at once\n')

        def undo_tool():
            tool.write_bytes(keep)
            assert hashlib.md5(tool.read_bytes()).hexdigest() == md5, "glide3rec_gen.py was NOT put back"
        case("test_no_launcher_generator_or_panel_sets_the_switches",
             "glide3rec_gen.py with a line that sets RETROGL_DEFER=940 (bytes put back after, md5 " + md5[:8] + ")",
             T.test_no_launcher_generator_or_panel_sets_the_switches, (), plant_tool, undo_tool)
        lines.append(f"           glide3rec_gen.py after the run: md5 {hashlib.md5(tool.read_bytes()).hexdigest()[:8]}")

        # the search's pathspec without ":(glob)": git's "*" crosses "/", so voodoo-cleanroom/*.sh reaches the
        # evidence scripts, which set the switches on purpose (they would read as launchers once committed)
        keep_paths = T.LAUNCH_PATHS

        def plant_paths():
            T.LAUNCH_PATHS = tuple(x.replace(":(glob)", "") for x in keep_paths)
            assert T.LAUNCH_PATHS != keep_paths

        def undo_paths():
            T.LAUNCH_PATHS = keep_paths
        case("test_no_launcher_generator_or_panel_sets_the_switches",
             "the launcher search's pathspecs without :(glob) (voodoo-cleanroom/*.sh then reaches the evidence scripts)",
             T.test_no_launcher_generator_or_panel_sets_the_switches, (), plant_paths, undo_paths)

        def plant_narrow():     # a search that no longer reaches the tools (it would find nothing there)
            T.LAUNCH_PATHS = tuple(x for x in keep_paths if x != "voodoo-cleanroom/tools")
            assert T.LAUNCH_PATHS != keep_paths
        case("test_no_launcher_generator_or_panel_sets_the_switches",
             "the launcher search's pathspecs without voodoo-cleanroom/tools",
             T.test_no_launcher_generator_or_panel_sets_the_switches, (), plant_narrow, undo_paths)

        # the DLL: the debug build in the release's place
        keep_dll = (T.DLL, T.DLL_MD5)

        def plant_dll():
            T.DLL, T.DLL_MD5 = T.DLL_DEBUG, T.DLL_DEBUG_MD5

        def undo_dll():
            T.DLL, T.DLL_MD5 = keep_dll
        case("test_the_release_dll_has_the_bases_imports_no_sse2_and_no_new_fpu_control",
             "the debug build 9f63b38a (make FXDF_CHECK=1) as the release",
             T.test_the_release_dll_has_the_bases_imports_no_sse2_and_no_new_fpu_control, (), plant_dll, undo_dll)

        def plant_old():        # the superseded release (413c1b2, no fxDDFlush) in the repaired one's place
            T.DLL, T.DLL_MD5 = T.DLL_OLD, T.DLL_OLD_MD5
        case("test_the_release_dll_has_the_bases_imports_no_sse2_and_no_new_fpu_control",
             "the superseded release 6ed90f9e (413c1b2, Driver.Flush NULL) as the release",
             T.test_the_release_dll_has_the_bases_imports_no_sse2_and_no_new_fpu_control, (), plant_old, undo_dll)

        # the evidence, read through _ev
        real_ev = T._ev

        def ev_with(rel, fn):
            def setup():
                T._ev = lambda r: fn(real_ev(r)) if r == rel else real_ev(r)

            return setup

        def undo_ev():
            T._ev = real_ev
        runs = T.RUNS_LOG
        held = lambda t: t.replace("== pin c0 env={} rc=0\n", "== pin c0 env={} rc=0\nLOG RETROGL_DEFER=940 x\n", 1)  # noqa: E731
        case("test_no_switch_set_means_nothing_is_held_and_nothing_is_logged",
             "the runs log with a switch line in the no-switch run", T.test_no_switch_set_means_nothing_is_held_and_nothing_is_logged,
             (), ev_with(runs, held), undo_ev)

        def hash_flip(t):
            i = t.index("== pin c0prof env=")
            j = t.index("hash=", i)
            return t[:j + 5] + ("0" if t[j + 5] != "0" else "1") + t[j + 6:]
        case("test_the_counters_do_not_change_the_glide_stream_in_the_evidence",
             "the runs log with one counters-on sequence's stream hash changed",
             T.test_the_counters_do_not_change_the_glide_stream_in_the_evidence, (), ev_with(runs, hash_flip), undo_ev)
        case("test_each_knob_changes_only_its_own_calls_in_the_recorded_streams",
             "knob_V1_K2.txt with one more changed slot",
             T.test_each_knob_changes_only_its_own_calls_in_the_recorded_streams, (),
             ev_with("logs/defer/knobs/knob_V1_K2.txt", lambda t: t.replace("36: 724, 37: 570}", "36: 724, 37: 570, 40: 1}")),
             undo_ev)
        case("test_the_evidence_folder_holds_what_its_md5sums_say", "MD5SUMS with its first md5 changed",
             T.test_the_evidence_folder_holds_what_its_md5sums_say, (),
             ev_with("MD5SUMS", lambda t: ("0" if t[0] != "0" else "1") + t[1:]), undo_ev)

        # the planted-fault tests: the check each exercises replaced by one that finds nothing
        for name in sorted(T.SRC_MUTANTS):
            entry = T.SRC_MUTANTS[name]

            def blind(name=name, entry=entry):
                T.SRC_MUTANTS[name] = entry[:3] + (lambda *a: [],) + entry[4:]

            case(f"test_each_source_check_reports_its_planted_fault[{name}]", f"{entry[3].__name__} finds nothing",
                 T.test_each_source_check_reports_its_planted_fault, (name,), blind,
                 lambda name=name, entry=entry: T.SRC_MUTANTS.__setitem__(name, entry))
        real_pp = T.check_preprocessed
        for name in sorted(T.PP_MUTANTS):
            def pp_blind():
                T.check_preprocessed = lambda *a, **k: ([], {})

            def pp_undo():
                T.check_preprocessed = real_pp
            case(f"test_the_preprocessed_scan_reports_its_planted_fault[{name}]", "check_preprocessed finds nothing",
                 T.test_the_preprocessed_scan_reports_its_planted_fault, (work, census, name), pp_blind, pp_undo)

    red = sum(1 for ln in lines if ln.startswith("RED "))
    other = [ln for ln in lines if ln[:10].strip() in ("NOT CAUGHT", "SKIPPED") or ln.startswith("BASE ")]
    lines.append("")
    lines.append(f"summary: {red} RED, {len(other)} not proven")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if not other else 1


if __name__ == "__main__":
    sys.exit(main())
