"""The host side of apply-at-launch favourites, pinned against the AGENT'S OWN C.

The host stages a finished favourites file plus the fingerprints it is willing
to see replaced; the agent (agent/shared/favapply.h, agent 1.104.0) reads that
index at game launch and puts the file back. Two programs, one file format and
one fingerprint function - so these tests COMPILE THE HEADER and check the
Python against it, rather than checking Python against Python.

What this is here to stop:
  * a fingerprint that means one thing in sync.py and another in the agent,
    which would silently turn every target "foreign" and apply nothing, or -
    far worse - turn somebody's edited config into "a state we wrote";
  * an index line the C parser skips, which looks exactly like "the host never
    staged anything";
  * the launch hook being wired to call the agent DIRECTLY, which on a box
    whose agent is not running starts a full agent in the launcher's console
    and never returns the game;
  * `-fav` being handled below main()'s single-instance mutex, where the
    launcher's process exits having done nothing and reports success.
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "scripts", "gameindex"))

import db       # noqa: E402
import sync     # noqa: E402

HEADER = os.path.join(ROOT, "agent", "shared", "favapply.h")


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _cc():
    for cand in (os.environ.get("CC"), "gcc", "cc", "clang"):
        if cand and shutil.which(cand):
            return cand
    return None


class FingerprintMatchesTheAgent(unittest.TestCase):
    """sync.fingerprint() and fa_crc32()+length must agree byte for byte."""

    @classmethod
    def setUpClass(cls):
        cls.cc = _cc()
        if not cls.cc:
            raise unittest.SkipTest("no host C compiler - the mirror did NOT run")
        cls.tmp = tempfile.mkdtemp(prefix="favapply-")
        src = os.path.join(cls.tmp, "fp.c")
        with open(src, "w") as f:
            f.write(r'''
#include <stdio.h>
#include <string.h>
#include "favapply.h"
int main(int argc, char **argv)
{
    int i;
    for (i = 1; i < argc; i++) {
        unsigned long n = (unsigned long)strlen(argv[i]);
        printf("%lu:%08lx\n", n,
               fa_crc32(0, (const unsigned char *)argv[i], n));
    }
    return 0;
}
''')
        cls.bin = os.path.join(cls.tmp, "fp")
        subprocess.run([cls.cc, "-std=c11", "-O0", "-Wall",
                        "-I", os.path.dirname(HEADER), src, "-o", cls.bin],
                       check=True)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "tmp", None):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_two_implementations_agree(self):
        samples = ["", "a", "123456789",
                   'seta server1 "81.205.81.173:7777"\r\n',
                   "// --- BEGIN retro-fleet favorites ---\r\n" * 7,
                   # ASCII only: argv is carried as UTF-8, so a byte >= 0x80
                   # here would compare two different byte strings and say
                   # nothing about either implementation.
                   "".join(chr(32 + (c % 95)) for c in range(1, 400))]
        want = [sync.fingerprint(s.encode("latin-1")) for s in samples]
        got = subprocess.run([self.bin] + samples, capture_output=True,
                             text=True, check=True).stdout.split()
        self.assertEqual(got, want)


class TheIndexFileParsesInTheAgent(unittest.TestCase):
    """Every line stage_index_text() writes must come back out of the C parser,
    with the same fields - and every comment line must be skipped."""

    @classmethod
    def setUpClass(cls):
        cls.cc = _cc()
        if not cls.cc:
            raise unittest.SkipTest("no host C compiler - the mirror did NOT run")
        cls.tmp = tempfile.mkdtemp(prefix="favapply-idx-")
        src = os.path.join(cls.tmp, "idx.c")
        with open(src, "w") as f:
            f.write(r'''
#include <stdio.h>
#include <string.h>
#include "favapply.h"
int main(void)
{
    char line[2048];
    while (fgets(line, sizeof(line), stdin)) {
        fa_entry_t e;
        int i;
        if (!fa_parse_line(line, &e)) { printf("SKIP\n"); continue; }
        printf("%s|%s|%s|%lu:%08lx|", e.gamedir, e.target, e.payload,
               e.want_len, e.want_crc);
        for (i = 0; i < e.naccept; i++)
            printf("%s%lu:%08lx", i ? "," : "", e.acc_len[i], e.acc_crc[i]);
        printf("\n");
    }
    return 0;
}
''')
        cls.bin = os.path.join(cls.tmp, "idx")
        subprocess.run([cls.cc, "-std=c11", "-O0", "-Wall",
                        "-I", os.path.dirname(HEADER), src, "-o", cls.bin],
                       check=True)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "tmp", None):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_a_staged_index_round_trips(self):
        rows = [
            {"gamedir": r"C:\Games\Quake3",
             "target": r"C:\Games\Quake3\baseq3\autoexec.cfg",
             "payload": r"C:\RETRO_AGENT\FAVS\auto1234.fav",
             "want": "4096:deadbeef",
             "accepts": "900:00c0ffee,1200:00000001"},
            {"gamedir": r"C:\Games\UnrealTournament",
             "target": r"C:\Games\UnrealTournament\System\UnrealTournament.ini",
             "payload": r"C:\RETRO_AGENT\FAVS\unre5678.fav",
             "want": "70000:0000abcd",
             "accepts": ""},
        ]
        text = sync.stage_index_text(rows)
        out = subprocess.run([self.bin], input=text, capture_output=True,
                             text=True, check=True).stdout.splitlines()
        parsed = [l for l in out if l != "SKIP"]
        # every comment/banner line skipped, every data line parsed
        self.assertEqual(len(parsed), 2, out)
        self.assertEqual(out.count("SKIP"), len(text.splitlines()) - 2)
        self.assertEqual(
            parsed[0],
            r"C:\Games\Quake3|C:\Games\Quake3\baseq3\autoexec.cfg|"
            r"C:\RETRO_AGENT\FAVS\auto1234.fav|4096:deadbeef|"
            "900:00c0ffee,1200:00000001")
        self.assertTrue(parsed[1].endswith("70000:0000abcd|"), parsed[1])

    def test_a_row_missing_a_field_is_never_written_at_all(self):
        """Half an entry in the index is worse than none: the agent would skip
        it anyway, and the operator would be left reading a line that looks
        staged."""
        rows = [{"gamedir": "", "target": r"C:\x\a.cfg", "payload": "p",
                 "want": "1:0", "accepts": ""},
                {"gamedir": r"C:\x", "target": r"C:\x\a.cfg", "payload": "p",
                 "want": "", "accepts": ""}]
        text = sync.stage_index_text(rows)
        out = subprocess.run([self.bin], input=text, capture_output=True,
                             text=True, check=True).stdout.splitlines()
        self.assertEqual([l for l in out if l != "SKIP"], [])


class PayloadNames(unittest.TestCase):
    def test_a_payload_name_is_83_safe_and_per_target(self):
        a = sync.payload_name(r"C:\Games\Quake3\baseq3\autoexec.cfg")
        b = sync.payload_name(r"C:\Games\Quake2\baseq2\autoexec.cfg")
        for n in (a, b):
            stem, _, ext = n.partition(".")
            # Win9x is in the fleet and the agent opens this with CreateFileA
            self.assertLessEqual(len(stem), 8, n)
            self.assertEqual(ext, "fav")
            self.assertTrue(re.fullmatch(r"[a-z0-9]+", stem), n)
        self.assertNotEqual(a, b)
        # stable: the index and the uploaded file must keep agreeing
        self.assertEqual(a, sync.payload_name(r"C:\Games\Quake3\baseq3\autoexec.cfg"))
        # and case/slash-insensitive, because these are Windows paths and the
        # same file must never stage twice under two names
        self.assertEqual(a, sync.payload_name("c:/games/quake3/baseq3/AUTOEXEC.CFG"))


class AcceptedStates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="favapply-db-")
        self.con = db.connect(os.path.join(self.tmp, "t.db"))

    def tearDown(self):
        self.con.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_accepts_dedupe_drop_the_want_and_cap(self):
        kept = db.record_staged(self.con, "1.2.3.4", r"C:\x\a.cfg", r"C:\x",
                                r"C:\p.fav", "10:aaaa",
                                ["9:bbbb", "9:bbbb", "10:aaaa", "8:cccc"])
        # the payload's OWN fingerprint is never an "accept": that is the
        # settled case, and listing it would make a settled file look like
        # something to rewrite
        self.assertEqual(kept, ["9:bbbb", "8:cccc"])
        many = db.record_staged(self.con, "1.2.3.4", r"C:\x\a.cfg", r"C:\x",
                                r"C:\p.fav", "10:aaaa",
                                ["%d:0000000%d" % (i, i % 10) for i in range(40)])
        self.assertEqual(len(many), db.MAX_ACCEPT)
        row = db.staged_row(self.con, "1.2.3.4", r"C:\x\a.cfg")
        self.assertEqual(row["accepts"].split(","), many)
        self.assertEqual(len(db.staged_for(self.con, "1.2.3.4")), 1)


class TheLibrarysOwnCopy(unittest.TestCase):
    """GAMESYNC copies the library file back over ours byte for byte, so its
    fingerprint is the one unrecognised state the agent can be told about in
    advance - instead of the first revert on each box having to wait for the
    host's next pass."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="favapply-lib-")
        os.makedirs(os.path.join(self.root, "Quake3", "baseq3"))
        with open(os.path.join(self.root, "Quake3", "baseq3", "autoexec.cfg"),
                  "wb") as f:
            f.write(b"seta r_mode \"-1\"\r\n")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_it_fingerprints_the_file_the_library_actually_ships(self):
        fp = sync.library_fingerprint(r"C:\Games\Quake3\baseq3\autoexec.cfg",
                                      r"C:\Games\Quake3", root=self.root)
        self.assertEqual(fp, sync.fingerprint(b"seta r_mode \"-1\"\r\n"))
        # a trailing separator on the install folder is not a difference
        self.assertEqual(
            sync.library_fingerprint(r"C:\Games\Quake3\baseq3\autoexec.cfg",
                                     "c:/games/quake3/", root=self.root), fp)

    def test_a_gamedir_below_the_title_folder_still_finds_the_title(self):
        """An Unreal title's favourites live in <title>\\System, and that folder
        is the gamedir the host records. Taking its last component as the title
        looked for a library title called "System" and answered None for every
        Unreal ini on the fleet (FAVS.TXT on .124 and .240, 2026-12-20)."""
        os.makedirs(os.path.join(self.root, "UnrealGold", "System"))
        ini = b"[Engine.Engine]\r\nGameRenderDevice=D3DDrv.D3DRenderDevice\r\n"
        with open(os.path.join(self.root, "UnrealGold", "System", "Unreal.ini"),
                  "wb") as f:
            f.write(ini)
        target = r"C:\Games\UnrealGold\System\Unreal.ini"
        for gamedir in (r"C:\Games\UnrealGold\System", r"C:\Games\UnrealGold",
                        "c:/games/unrealgold/system/"):
            self.assertEqual(
                sync.library_fingerprint(target, gamedir, root=self.root),
                sync.fingerprint(ini), gamedir)
        # the deepest title that ships the file wins: a library title that
        # happens to share a subfolder's name but does not hold the file is
        # passed over, never matched
        os.makedirs(os.path.join(self.root, "System"))
        self.assertEqual(
            sync.library_fingerprint(target, r"C:\Games\UnrealGold\System",
                                     root=self.root), sync.fingerprint(ini))

    def test_the_walk_never_leaves_the_library_or_counts_a_support_folder(self):
        os.makedirs(os.path.join(self.root, "_patches", "baseq3"))
        with open(os.path.join(self.root, "_patches", "baseq3", "autoexec.cfg"),
                  "wb") as f:
            f.write(b"not a title\r\n")
        for target, gamedir in [
                # "." and ".." anywhere: _ci_path tries a plain join first
                (r"C:\Games\Quake3\..\Quake3\baseq3\autoexec.cfg",
                 r"C:\Games\Quake3\..\Quake3"),
                (r"C:\Games\.\Quake3\baseq3\autoexec.cfg", r"C:\Games\.\Quake3"),
                (r"C:\Games\Quake3\baseq3\.\autoexec.cfg", r"C:\Games\Quake3"),
                # a support folder is never a title, however it is reached
                (r"C:\Games\_patches\baseq3\autoexec.cfg", r"C:\Games\_patches"),
                # a folder, not a file
                (r"C:\Games\Quake3\baseq3", r"C:\Games\Quake3"),
        ]:
            self.assertIsNone(
                sync.library_fingerprint(target, gamedir, root=self.root),
                (target, gamedir))

    def test_anything_it_cannot_read_is_None_and_never_an_accepted_state(self):
        """None means 'I cannot say'. Letting it become an accepted state would
        make the agent overwrite a config it has never seen."""
        for target, gamedir in [
                # the library does not ship this file (a vdf we update, never
                # create), the title is not in the library at all, the target
                # is not inside the folder, and a traversal attempt
                (r"C:\Games\Quake3\cstrike\x.vdf", r"C:\Games\Quake3"),
                (r"C:\Games\NoSuchTitle\a.cfg", r"C:\Games\NoSuchTitle"),
                (r"C:\Games\Quake3\baseq3\autoexec.cfg", r"C:\Games\Other"),
                (r"C:\Games\Quake3\..\..\etc\passwd", r"C:\Games\Quake3"),
                (r"C:\Games\Quake3\baseq3\autoexec.cfg", ""),
        ]:
            self.assertIsNone(
                sync.library_fingerprint(target, gamedir, root=self.root),
                (target, gamedir))


class TheLibraryMovedOn(unittest.TestCase):
    """The library's copy is accepted IN ADVANCE only while our payload still
    carries it. A fix to a file we manage changes that copy; accepting the new
    one anyway let FAVAPPLY put the OLD file back at every launch - the Quake II
    renderer fix on .240, 2026-12-20 (sync.carries_the_library)."""

    SERVERS = [{"addr": "192.168.1.132:27910", "hostname": "Fleet Q2"},
               {"addr": "10.0.0.9:27910", "hostname": "Elsewhere"}]
    # The shape of Quake2Complete's baseq2\autoexec.cfg before and after the fix:
    # the old one set the renderer and a mode, the new one sets neither.
    OLD = ('bind w "+forward"\r\n// ---- renderer ----\r\nset vid_ref "gl"\r\n'
           'set gl_driver "opengl32"\r\nset gl_mode "6"\r\nset vid_fullscreen "1"\r\n'
           'exec fleetres.cfg\r\n')
    NEW = ('bind w "+forward"\r\n// ---- renderer: on the command line ----\r\n'
           'exec fleetres.cfg\r\n')

    def _render(self, engine, base, servers=None):
        import favorites
        text, _ = favorites.render(engine, self.SERVERS if servers is None
                                   else servers, base)
        return text.replace("\n", "\r\n").encode("latin-1")

    def test_a_payload_rendered_from_the_library_carries_it(self):
        for lib in (self.OLD, self.NEW):
            self.assertTrue(sync.carries_the_library(
                "q2", self._render("q2", lib), lib.encode("latin-1")))
        # whichever servers the payload lists: the favourites are ours
        self.assertTrue(sync.carries_the_library(
            "q2", self._render("q2", self.NEW, self.SERVERS[:1]),
            self.NEW.encode("latin-1")))

    def test_a_payload_rendered_from_an_older_library_does_not(self):
        stale = self._render("q2", self.OLD)
        self.assertFalse(sync.carries_the_library(
            "q2", stale, self.NEW.encode("latin-1")))
        # ...and the converse: the library may not go BACK either
        self.assertFalse(sync.carries_the_library(
            "q2", self._render("q2", self.NEW), self.OLD.encode("latin-1")))

    def test_the_other_writers_keep_everything_but_their_own_entries(self):
        ini = ("[Engine.Engine]\r\nGameRenderDevice=D3DDrv.D3DRenderDevice\r\n"
               "[UBrowser.UBrowserFavoritesFact]\r\nFavoriteCount=0\r\n")
        vdf = ('"Filters"\r\n{\r\n\t"favorites"\r\n\t{\r\n\t}\r\n'
               '\t"history"\r\n\t{\r\n\t}\r\n}\r\n')
        servers = [{"addr": "192.168.1.132:7777", "hostname": "Fleet",
                    "query_port": 7778}]
        for engine, lib, changed in (
                ("unreal", ini, ini.replace("D3DDrv.D3DRenderDevice",
                                            "GlideDrv.GlideRenderDevice")),
                ("goldsrc", vdf, vdf.replace('"history"', '"lan"'))):
            ours = self._render(engine, lib, servers)
            self.assertTrue(sync.carries_the_library(
                engine, ours, lib.encode("latin-1")), engine)
            self.assertFalse(sync.carries_the_library(
                engine, ours, changed.encode("latin-1")), engine)

    def test_what_cannot_be_worked_out_is_never_accepted(self):
        lib = self.NEW.encode("latin-1")
        payload = self._render("q2", self.NEW)
        self.assertFalse(sync.carries_the_library(None, payload, lib))
        self.assertFalse(sync.carries_the_library("q3cache", payload, lib))
        self.assertFalse(sync.carries_the_library("q2", payload, None))
        self.assertFalse(sync.carries_the_library(
            "goldsrc", b'"unterminated', b'"unterminated'))   # the writer refuses it

    def test_a_full_accepted_list_never_pushes_the_librarys_copy_off(self):
        """The list is capped at db.MAX_ACCEPT, newest first, and the library's
        copy used to be appended LAST: a target re-rendered every pass filled
        the list with its own older payloads and the cap cut the one entry that
        lets FAVAPPLY repair a GAMESYNC revert at the next launch."""
        import asyncio
        tmp = tempfile.mkdtemp(prefix="favapply-cap-")
        try:
            os.makedirs(os.path.join(tmp, "lib", "Quake2Complete", "baseq2"))
            new = self.NEW.encode("latin-1")
            with open(os.path.join(tmp, "lib", "Quake2Complete", "baseq2",
                                   "autoexec.cfg"), "wb") as f:
                f.write(new)
            con = db.connect(os.path.join(tmp, "t.db"))
            ip, gd = "192.168.1.124", r"C:\Games\Quake2Complete"
            target = gd + r"\baseq2\autoexec.cfg"
            full = ["%d:0000000%d" % (100 + i, i) for i in range(db.MAX_ACCEPT)]
            db.record_staged(con, ip, target, gd, sync.STAGE_DIR + "\\x.fav",
                             "1:00000000", full)

            class Box:
                files = {}

                async def send_command(self, cmd, binary_payload=None):
                    if cmd.startswith("UPLOAD "):
                        self.files[cmd[7:]] = bytes(binary_payload)
                    return 0, b"OK"

                async def command_binary(self, cmd, timeout=None):
                    raise RuntimeError("not found")

            fresh = self._render("q2", self.NEW)
            # rendered from the previous payload, as every later pass is: the
            # same file holding last pass's servers
            prev = self._render("q2", self.NEW, servers=self.SERVERS[:1])
            self.assertNotEqual(prev, fresh)
            note = asyncio.run(sync.stage_favorites(
                Box(), con, ip, target, gd, fresh, prev, engine="q2",
                library_root=os.path.join(tmp, "lib")))
            self.assertIsNone(note)
            accepts = db.staged_row(con, ip, target)["accepts"].split(",")
            self.assertEqual(len(accepts), db.MAX_ACCEPT)
            self.assertIn(sync.fingerprint(new), accepts)
            self.assertEqual(accepts[0], sync.fingerprint(prev))
            self.assertEqual(accepts[1], sync.fingerprint(new))
            con.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_stage_favorites_strikes_a_copy_it_accepted_before(self):
        """The .240 sequence: the library's new copy got into the accepted list
        while the payload was the old file; the next staging must take it OUT,
        and only a payload rendered from that copy may put it back."""
        import asyncio
        tmp = tempfile.mkdtemp(prefix="favapply-moved-")
        try:
            os.makedirs(os.path.join(tmp, "lib", "Quake2Complete", "baseq2"))
            new = self.NEW.encode("latin-1")
            with open(os.path.join(tmp, "lib", "Quake2Complete", "baseq2",
                                   "autoexec.cfg"), "wb") as f:
                f.write(new)
            con = db.connect(os.path.join(tmp, "t.db"))
            ip, gd = "192.168.1.240", r"C:\Games\Quake2Complete"
            target = gd + r"\baseq2\autoexec.cfg"
            stale = self._render("q2", self.OLD)

            class Box:
                def __init__(self):
                    self.files = {}

                async def send_command(self, cmd, binary_payload=None):
                    if cmd.startswith("UPLOAD "):
                        self.files[cmd[7:]] = bytes(binary_payload)
                    return 0, b"OK"

                async def command_binary(self, cmd, timeout=None):
                    data = self.files.get(cmd[9:])
                    if data is None:
                        raise RuntimeError("not found")
                    return data

            box = Box()
            # what the old code recorded: the new library copy accepted while
            # the payload is still the old autoexec plus favourites
            db.record_staged(con, ip, target, gd, sync.STAGE_DIR + "\\x.fav",
                             sync.fingerprint(stale),
                             ["9:00000000", sync.fingerprint(new)])

            def stage(payload):
                note = asyncio.run(sync.stage_favorites(
                    box, con, ip, target, gd, payload, payload, engine="q2",
                    library_root=os.path.join(tmp, "lib")))
                self.assertIsNone(note)
                return db.staged_row(con, ip, target)["accepts"].split(",")

            accepts = stage(stale)
            self.assertNotIn(sync.fingerprint(new), accepts)
            self.assertIn("9:00000000", accepts)    # nothing else is touched
            index = box.files[sync.STAGE_INDEX].decode("latin-1")
            self.assertNotIn(sync.fingerprint(new), index)

            fresh = self._render("q2", self.NEW)
            self.assertIn(sync.fingerprint(new), stage(fresh))
            # without the engine, no copy is ever accepted
            self.assertNotIn(sync.fingerprint(new), [a for a in asyncio.run(
                sync.stage_favorites(box, con, ip, target, gd, fresh, fresh,
                                     library_root=os.path.join(tmp, "lib"))
                ) or []] + db.staged_row(con, ip, target)["accepts"].split(","))
            con.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TheLaunchHook(unittest.TestCase):
    def test_fleetres_bat_goes_through_favapply_cmd_not_the_agent(self):
        mod = _load(os.path.join(ROOT, "scripts", "fleet", "stage-fleetres.py"),
                    "stage_fleetres")
        bat = mod.FLEETRES_BAT
        live = [l for l in bat.splitlines()
                if l.strip() and not l.strip().lower().startswith("rem")]
        hook = [l for l in live if "FAVAPPLY.CMD" in l]
        self.assertEqual(len(hook), 1, live[-6:])
        line = hook[0]
        # guarded by `if exist`, so a box with no hook staged is untouched
        self.assertTrue(line.lstrip().lower().startswith("if exist"), line)
        self.assertIn('"%~dp0"', line)
        # and NEVER the agent directly - see the module docstring
        self.assertEqual([l for l in live if "retro_agent.exe" in l], [])
        self.assertEqual([l for l in live if "-fav" in l], [])

    def test_nothing_the_hook_expands_carries_a_parenthesis(self):
        """A `)` inside an expanded value closes a cmd.exe block early - this
        project has paid for that three times, twice in a value rather than a
        filename."""
        body = sync.HOOK_BODY.decode("latin-1")
        self.assertNotIn("(", body)
        self.assertNotIn(")", body)
        self.assertNotIn("(", sync.HOOK_CMD)
        self.assertNotIn(")", sync.HOOK_CMD)

    def test_the_hook_is_removed_from_a_box_whose_agent_is_too_old(self):
        import asyncio

        class FakeOld:
            def __init__(self):
                self.sent = []

            async def command_text(self, cmd, timeout=None):
                self.sent.append(cmd)
                if cmd.startswith("FAVAPPLY"):
                    raise RuntimeError("Unknown command: FAVAPPLY")
                return "OK"

            async def command_binary(self, cmd, timeout=None):
                raise RuntimeError("no")

            async def send_command(self, cmd, binary_payload=None):
                self.sent.append(cmd)
                return 0, b"OK"

        c = FakeOld()
        note = asyncio.run(sync.stage_launch_hook(c, None, "1.2.3.4"))
        self.assertIn("predates FAVAPPLY", note)
        self.assertTrue(any(s.startswith("DELETE ") for s in c.sent), c.sent)
        # it must NOT have uploaded a hook an old agent would mishandle
        self.assertFalse(any(s.startswith("UPLOAD") for s in c.sent), c.sent)


class TheAgentSource(unittest.TestCase):
    def test_fav_mode_is_handled_above_the_single_instance_mutex(self):
        """The serving agent holds that mutex, so a launcher's second process
        would take the `already running` branch and exit having done nothing -
        while returning to the launcher exactly like a success."""
        src = open(os.path.join(ROOT, "agent", "src", "main.c")).read()
        body = src[src.index("int main(int argc, char *argv[])"):]
        fav = body.index("favapply_cli(")
        mutex = body.index("CreateMutexA(NULL, FALSE, AGENT_INSTANCE_MUTEX)")
        self.assertLess(fav, mutex,
                        "-fav is handled below the single-instance mutex")

    def test_favapply_is_registered_as_a_command_that_reconfigures_the_host(self):
        src = open(os.path.join(ROOT, "agent", "src", "handlers.c")).read()
        row = [l for l in src.splitlines() if '"FAVAPPLY"' in l]
        self.assertEqual(len(row), 1, row)
        self.assertRegex(row[0], r"handle_favapply,\s*1\s*\}")


if __name__ == "__main__":
    unittest.main()
