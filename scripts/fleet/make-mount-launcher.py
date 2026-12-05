#!/usr/bin/env python3
"""
Generate a title's resilient disc-mount launcher from the ONE canonical template.

WHY THIS EXISTS
---------------
"Play Red Faction.bat" is the fleet's mount launcher ("template v2") and it is
~300 lines of hard-won cmd.exe: it finds Daemon Tools OR WinCDEmu without a
hard-coded path, issues exactly ONE mount switch (spraying switches at Daemon
Tools 3.x raises a MODAL dialog that then blocks every later daemon.exe call),
waits for the drive letter, suppresses AutoPlay, kills the disc's autorun, and
reports "no mounter installed" and "a mounter ran but no drive appeared" as
DIFFERENT failures because they are different calls to action.

By 2026-08-31 that file had been hand-copied into three titles. A fourth and
fifth copy is how a fix lands in one launcher and not the others - so the
template is read from the source title and only the per-title parts are
substituted. Diff a generated file against the template and the ONLY changes
should be the ones this script makes.

The per-title parts are exactly five things:
  * the header title line                (cosmetic, but it names the file)
  * the FLEETRES block                   (per-engine resolution handling)
  * the six set "..." variables          (GTITLE IMAGE VOLID MARKER GAME GAMEARGS)
  * the autorun taskkill list            (what this disc's AUTORUN.INF starts)
  * an optional pre-launch step

USAGE
    make-mount-launcher.py --spec <spec.json> --out <Play Title.bat>
    make-mount-launcher.py --check <existing.bat> --spec <spec.json>
    make-mount-launcher.py --all <library>         # every launcher in LAUNCHERS
    make-mount-launcher.py --check-all <library>   # which of them differ

--all is how a template change ships: it renders every pair in LAUNCHERS and
writes each through ONE libwrite writer - on the read-only /mnt share that is
one verified sharewrite put per file, read back through /mnt before the next,
and the run stops at the first file that does not land. It prints the md5 of
every launcher it leaves on the share, written or unchanged. It never creates
a title (libwrite refuses) and never touches _deploy_generation.txt: the
launchers reach a box at its next GAMESYNC RESET + START.

MARKER: pick a file that exists ONLY on this disc. AUTORUN.INF and INSTALL.EXE
are on essentially every game CD ever pressed; using one made the Descent II
launcher "find" a mounted StarCraft disc and start the game against it.
"""
import argparse, hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import libwrite  # noqa: E402  (one verified file per write - see libwrite.py)
DEFAULT_TEMPLATE = os.path.join(
    HERE, '..', '..', 'provisioning', 'discmount', 'mount-launcher-template.bat')
SPECS_DIR = os.path.join(HERE, '..', '..', 'provisioning', 'discmount', 'specs')

#: Every spec and the library launcher it renders (relative to the library
#: root). The ONE place that pairing is written down: --all and --check-all
#: walk it, and tests/python/test_mount_launcher_template.py derives its
#: drift check from it and FAILS on a spec that is in neither this map nor
#: UNSHIPPED. Until 2026-12-04 the pairing lived only in two tests, which
#: listed 13 and 6 of the 20 - MOHAA's launcher was in neither, and the
#: template banner named a regenerate-everything script that never existed.
LAUNCHERS = (
    ('RedFaction.json', 'RedFaction/Play Red Faction.bat'),
    ('SoldierOfFortune2.json', 'SoldierOfFortune2/Play Soldier of Fortune II.bat'),
    ('BF1942.json', 'BF1942/Play Battlefield 1942.bat'),
    ('Descent2.json', 'Descent2/Play Descent 2 - original Win95.bat'),
    ('MaxPayne.json', 'MaxPayne/Play Max Payne.bat'),
    ('Shogo.json', 'Shogo/Play Shogo.bat'),
    ('StarCraft.json', 'StarCraft/Play StarCraft.bat'),
    ('SystemShock2.json', 'SystemShock2/Play System Shock 2.bat'),
    ('JediAcademy.json', 'JediAcademy/Play Jedi Academy.bat'),
    ('JediAcademy-Multiplayer.json', 'JediAcademy/Play Jedi Academy - Multiplayer.bat'),
    ('SoldierOfFortune-Play.json', 'SoldierOfFortune/Play Soldier of Fortune.bat'),
    ('SoldierOfFortune-Host.json', 'SoldierOfFortune/Host Soldier of Fortune - LAN.bat'),
    ('SoldierOfFortune-Join.json', 'SoldierOfFortune/Join Soldier of Fortune - LAN.bat'),
    ('MOHAA.json', 'MOHAA/Play Medal of Honor.bat'),
    ('SeriousSamFirstEncounter-Play.json',
     'SeriousSamFirstEncounter/Play Serious Sam - The First Encounter.bat'),
    ('SeriousSamFirstEncounter-Host.json',
     'SeriousSamFirstEncounter/Host Serious Sam TFE - LAN.bat'),
    ('SeriousSamFirstEncounter-Join.json',
     'SeriousSamFirstEncounter/Join Serious Sam TFE - LAN.bat'),
    ('SeriousSamSecondEncounter-Play.json',
     'SeriousSamSecondEncounter/Play Serious Sam - The Second Encounter.bat'),
    ('SeriousSamSecondEncounter-Host.json',
     'SeriousSamSecondEncounter/Host Serious Sam TSE - LAN.bat'),
    ('SeriousSamSecondEncounter-Join.json',
     'SeriousSamSecondEncounter/Join Serious Sam TSE - LAN.bat'),
)

#: Specs that deliberately render NO library launcher, each with its reason.
#: StarCraft's BroodWar\Play Brood War.bat is NOT here and NOT in LAUNCHERS:
#: it is a 2026-08-29 hand copy of an older template with no spec at all
#: (it still runs the substring label test and the foreground daemon.exe
#: mount); giving it a spec needs a hardware test first.
UNSHIPPED = {
    'HalfLife-BlueShift.json':
        'retail Blue Shift is SecuROM-wrapped (Data Position Measurement), '
        'which no image here carries; its tree stays in Files\\tmp\\'
        'blueshift-build, so the library has no title for it',
}

VAR_NAMES = ('GTITLE', 'IMAGE', 'VOLID', 'MARKER', 'GAME', 'GAMEARGS',
             'REQUIREDISC')


def load_template(path):
    with open(path, 'r', encoding='latin-1', newline='') as f:
        return f.read()


BANNER_END = 'rem @@TEMPLATE_BANNER_END@@'


def substitute(tpl, spec):
    # The template file carries a banner explaining that it IS the template.
    # That note belongs in the repo, not in every game tree, so it is stripped
    # here - which is also why a generated launcher round-trips byte-identical
    # against the hand-written one it was derived from.
    i = tpl.find(BANNER_END)
    if i < 0:
        raise SystemExit('template is missing its %s sentinel' % BANNER_END)
    out = tpl[i + len(BANNER_END):].lstrip('\r\n')

    # 1. header title line
    out = re.sub(r'(?m)^(rem  )@@TITLE@@( - resilient disc-image mount.*)$',
                 lambda m: m.group(1) + spec['title'] + m.group(2), out)

    # 2. FLEETRES block
    fr = spec.get('fleetres_block', '').rstrip('\r\n')
    if fr:
        out = out.replace('@@FLEETRES@@', fr)
    else:
        # Three staged launchers have no FLEETRES block at all. Substituting an
        # empty string would leave the blank lines that framed it, so the whole
        # framed region goes instead - a generated file must be byte-identical
        # to the hand-written one it replaces, or the round-trip test that is
        # the only real assurance here becomes untrustworthy.
        out = re.sub(r'\r?\n@@FLEETRES@@\r?\n\r?\n', '\r\n', out, count=1)
        out = out.replace('@@FLEETRES@@', '')

    # 3. the six variables
    for name in VAR_NAMES:
        # REQUIREDISC defaults to 1 (refuse rather than launch discless) - the
        # conservative half. A title that genuinely runs without its disc says
        # so explicitly in its spec.
        default = '1' if name == 'REQUIREDISC' else ''
        val = spec['vars'].get(name, default)
        out = out.replace('@@VAR_%s@@' % name, val)

    # 4. autorun kill list
    out = out.replace('@@AUTOKILL@@', spec.get('autokill', 'autorun.exe setup.exe'))

    # 5. optional pre- and post-launch steps.
    #
    # Both see %DISCDRV%, which is the drive letter carrying THIS title's disc
    # and is UNDEFINED when none mounted. That is what lets a spec say "only if
    # a disc is present" honestly - e.g. a LAN host that starts a dedicated
    # server unconditionally and a local client only when there is a disc, so a
    # box with no mounter at all can still host for the others.
    pre = spec.get('prelaunch', 'rem (none)').rstrip('\r\n')
    out = out.replace('@@PRELAUNCH@@', pre)
    post = spec.get('postlaunch', 'rem (none)').rstrip('\r\n')
    out = out.replace('@@POSTLAUNCH@@', post)

    leftover = re.findall(r'@@[A-Z_]+@@', out)
    if leftover:
        raise SystemExit('template placeholders left unsubstituted: %s' % sorted(set(leftover)))
    return out


def crlf(text):
    """Windows .bat files: normalise to CRLF, exactly once."""
    return text.replace('\r\n', '\n').replace('\r', '\n').replace('\n', '\r\n')


def render(spec_path, template=DEFAULT_TEMPLATE):
    """The launcher text (CRLF) a spec file generates from the template."""
    with open(spec_path) as f:
        spec = json.load(f)
    return crlf(substitute(load_template(template), spec))


def _read_launcher(path):
    with open(path, 'r', encoding='latin-1', newline='') as f:
        return f.read()


def check_all(library, template=DEFAULT_TEMPLATE, specs_dir=SPECS_DIR, out=print):
    """0 when every LAUNCHERS launcher in `library` is what its spec renders,
    else 1 (a launcher that is missing counts as different)."""
    bad = 0
    for spec_name, rel in LAUNCHERS:
        path = os.path.join(library, *rel.split('/'))
        want = render(os.path.join(specs_dir, spec_name), template)
        if not os.path.isfile(path):
            out('MISSING  %s  (from %s)' % (rel, spec_name))
            bad += 1
        elif crlf(_read_launcher(path)) != want:
            out('DIFFERS  %s  (from %s)' % (rel, spec_name))
            bad += 1
        else:
            out('OK       %s' % rel)
    out('%d of %d launcher(s) differ from the template + spec'
        % (bad, len(LAUNCHERS)))
    return 1 if bad else 0


def write_all(library, template=DEFAULT_TEMPLATE, specs_dir=SPECS_DIR,
              via_smb=False, out=print, writer=None):
    """Render every LAUNCHERS pair and write it into `library`, one verified
    file at a time, stopping at the first that does not land. Prints the md5
    of what each launcher holds afterwards. Returns 0, 2 (refused before any
    write) or 3 (a write failed - see the banner)."""
    rendered = []
    for spec_name, rel in LAUNCHERS:
        if '(' in rel or ')' in rel:
            raise SystemExit('refusing: a generated filename must not contain ( or ) - '
                             'the agent cannot launch it (CLAUDE.md): %s' % rel)
        path = os.path.join(library, *rel.split('/'))
        if not os.path.isdir(os.path.dirname(path)):
            out('refusing: %s has no title folder %s - this tool never creates a '
                'title' % (rel, os.path.dirname(path)))
            return 2
        text = render(os.path.join(specs_dir, spec_name), template)
        rendered.append((rel, path, text.encode('latin-1')))
    try:
        w = writer or libwrite.writer_for(library, via_smb=via_smb)
    except libwrite.LibWriteError as e:
        out(str(e))
        return 2
    try:
        with w:
            for rel, path, data in rendered:
                did = w.write_bytes(path, data)
                # Read back through the path the library is READ by (for the
                # share that is /mnt, a different mount from the one written
                # through) and name the md5 that is really there.
                with open(path, 'rb') as f:
                    landed = f.read()
                if landed != data:
                    raise libwrite.LibWriteError(
                        '%s reads back as md5 %s, %d bytes - want %s, %d bytes'
                        % (rel, hashlib.md5(landed).hexdigest(), len(landed),
                           hashlib.md5(data).hexdigest(), len(data)))
                out('%s %s  md5 %s  %d bytes'
                    % ('wrote    ' if did else 'unchanged', rel,
                       hashlib.md5(landed).hexdigest(), len(landed)))
    except libwrite.LibWriteError as e:
        out(libwrite.failure_banner(e, w))
        return 3
    out('%d launcher(s): %d written, %d unchanged (%s backend)'
        % (len(rendered), len(w.written), len(rendered) - len(w.written), w.kind))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--spec')
    ap.add_argument('--template', default=DEFAULT_TEMPLATE)
    ap.add_argument('--out')
    ap.add_argument('--check', metavar='BAT',
                    help='compare an existing launcher against what the spec would generate')
    ap.add_argument('--all', metavar='LIBRARY',
                    help='regenerate and write every launcher in LAUNCHERS into LIBRARY')
    ap.add_argument('--check-all', metavar='LIBRARY',
                    help='report which LAUNCHERS launchers in LIBRARY differ (exit 1 if any)')
    libwrite.add_arguments(ap)
    args = ap.parse_args()

    if args.check_all:
        return check_all(args.check_all, args.template)
    if args.all:
        return write_all(args.all, args.template, via_smb=args.via_smb)
    if not args.spec:
        ap.error('--spec is required (or use --all / --check-all)')

    text = render(args.spec, args.template)

    if args.check:
        with open(args.check, 'r', encoding='latin-1', newline='') as f:
            have = f.read()
        if crlf(have) == text:
            print('OK: %s matches the template + spec' % args.check)
            return 0
        print('DIFFERS: %s is not what the template + spec generates' % args.check)
        return 1

    if not args.out:
        sys.stdout.write(text)
        return 0
    if '(' in os.path.basename(args.out) or ')' in os.path.basename(args.out):
        raise SystemExit('refusing: a generated filename must not contain ( or ) - '
                         'the agent cannot launch it (CLAUDE.md)')
    data = text.encode('latin-1')
    # An unchanged launcher is left alone: rewriting identical bytes still
    # bumps its write time, and GAMESYNC would then recopy it to every box.
    if os.path.isfile(args.out):
        with open(args.out, 'rb') as f:
            if f.read() == data:
                print('unchanged %s (%d bytes)' % (args.out, len(data)))
                return 0
    # args.out on the read-only /mnt share (or --via-smb) publishes through
    # sharewrite.py and is verified through /mnt before this returns.
    try:
        w = libwrite.writer_for(os.path.dirname(os.path.abspath(args.out)),
                                via_smb=args.via_smb)
    except libwrite.LibWriteError as e:
        print(str(e), file=sys.stderr)       # a usage error: nothing was tried
        return 2
    try:
        with w:
            did = w.write_bytes(args.out, data)
    except libwrite.LibWriteError as e:
        print(libwrite.failure_banner(e, w), file=sys.stderr)
        return 3
    print('%s %s (%d bytes, %s backend)'
          % ('wrote' if did else 'unchanged', args.out, len(data), w.kind))
    return 0


if __name__ == '__main__':
    sys.exit(main())
