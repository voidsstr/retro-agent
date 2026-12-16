"""ra-pxe: bare metal to a playable retro PC.

The unattended imaging path as one top-to-bottom story, for the retro-agent
README: PXE boot (proxyDHCP, TFTP, BINL) -> the unattended Windows XP install
that lands the agent and 493 driver directories -> the agent's first logon
(auto-login, the activation guard, the driver passes) -> GAMESYNC -> the
desktop.

Three phase bands. In each row the TARGET PC's step is on the left and what
serves it - the dev host's PXE server or a share on the NAS - is on the
right, with its arrow pointing into the step it feeds.

Every fact drawn is a row of data/ra-pxe.json (file, line, verbatim quote).
Each quote is checked with verify_quote when the figure is built, every
number printed comes from a row's 'value', and a row no node draws fails the
build - so the figure cannot drift from the files it cites.

    python3 docs/readme/src/build.py --only ra_pxe
    python3 docs/readme/src/render.py ra-pxe
"""

from build import DataError, rows_of, verify_quote
from svgkit import Figure

NAME = 'ra-pxe'
DATA = 'ra-pxe'

# Geometry: a 592-wide step column and a 264-wide supplier column inside the
# full-width phase bands, joined by a 48-unit corridor for the arrows.
BAND_X, BAND_W = 32, 936
STEP_X, STEP_W = 48, 592
FEED_X, FEED_W = 688, 264
ROW_H, ROW_GAP = 72, 24
BAND_TOP, BAND_BOTTOM, BAND_GAP = 40, 16, 24


class Facts:
    """The data rows by id: checked against their files, and every one drawn."""

    def __init__(self, name):
        rows = rows_of(name)
        bad = [r for r in rows if not verify_quote(r)]
        if bad:
            raise DataError('%s: %d quote(s) no longer at their line: %s' % (
                name, len(bad), '; '.join('%s (%s:%s)' % (r['id'], r['file'], r['line'])
                                          for r in bad)))
        self.rows = {r['id']: r for r in rows}
        if len(self.rows) != len(rows):
            raise DataError('%s: duplicate row ids' % name)
        self.used = set()

    def cite(self, *ids):
        """Mark rows as drawn (a fact on the figure rests on them)."""
        for i in ids:
            if i not in self.rows:
                raise DataError('%s: no row %r' % (DATA, i))
            self.used.add(i)

    def v(self, i):
        """The number a row carries, as the figure prints it."""
        self.cite(i)
        value = self.rows[i].get('value')
        if value is None:
            raise DataError('%s: row %r carries no value' % (DATA, i))
        return str(value)

    def check_all_drawn(self):
        unused = sorted(set(self.rows) - self.used)
        if unused:
            raise DataError('%s: rows no node draws (draw them or delete them): %s'
                            % (DATA, ', '.join(unused)))


def ra_pxe():
    F = Facts(DATA)
    f = Figure(NAME, title='Bare metal to a playable retro PC',
               subtitle="PXE boot, an unattended Windows XP install and the agent's first "
                        "logon - nobody at the keyboard",
               source='Source: docs/pxe-failure-catalogue.md, scripts/pxe/README.md and '
                      "stage-oem.sh, the agent's drvprefs.h, drvstore.h, clockguard.h, "
                      'licstatus.c, gamegate.h and gameres.h; every fact with its file and '
                      'line in docs/readme/src/data/ra-pxe.json.', logo=None)
    F.cite('blank_disk')

    leg = f.legend(['hardware', 'neutral', 'agent'], y=108, kind='node')
    y = leg.y2 + BAND_GAP

    def band(top, rows, label):
        h = BAND_TOP + rows * ROW_H + (rows - 1) * ROW_GAP + BAND_BOTTOM
        g = f.group(BAND_X, top, BAND_W, h, label)
        return g, [top + BAND_TOP + i * (ROW_H + ROW_GAP) for i in range(rows)]

    def step(top, title, detail, role):
        return f.node(STEP_X, top, STEP_W, ROW_H, title, detail, role=role, wrap_detail=True)

    def feed(top, title, detail, role, into):
        n = f.node(FEED_X, top, FEED_W, ROW_H, title, detail, role=role, wrap_detail=True)
        f.edge([n.left, into.right])
        return n

    # ---- 1. Network boot: the dev host answers, nothing on the disk yet -----
    g1, (r1,) = band(y, 1, 'Network boot · before Windows exists')
    F.cite('router_dhcp', 'proxydhcp', 'tftp_chain', 'binl')
    s1 = step(r1, '1 · PXE boot: proxyDHCP, TFTP, BINL',
              'The router gives the IP and proxyDHCP the boot file; TFTP serves '
              'startrom.n12, ntldr (setupldr) and winnt.sif; BINL names the NIC driver.',
              'hardware')
    F.cite('pxe_service')
    feed(r1, 'PXE server · dev host', 'retro-pxe.service on %s' % F.v('pxe_ports'),
         'agent', s1)

    # ---- 2. The unattended XP install --------------------------------------
    g2, (r2, r3) = band(g1.y2 + BAND_GAP, 2, 'Unattended Windows XP install')
    F.cite('textmode_smb1', 'wipe', 'oem_copy')
    s2 = step(r2, '2 · Text-mode setup · %s' % F.v('textmode_time'),
              'XP over SMB1 from the NAS; the WIPE=1 answer file repartitions the disk; '
              '$OEM$\\$1 → C:\\ lands the agent and %s driver directories (%s).'
              % (F.v('driver_dirs'), F.v('driver_gb')), 'neutral')
    F.cite('fleet_image', 'fleet_i386', 'oem_tree', 'driverpacks')
    feed(r2, 'Fleet image · NAS', 'XPSP3-FLEET: I386 plus $OEM$; C:\\D is DriverPacks',
         'neutral', s2)
    F.cite('cmdlines', 'run_key', 'autologon', 'devicepath')
    s3 = step(r3, '3 · GUI setup · %s' % F.v('gui_time'),
              'From the disk, after a reboot. At T-12 cmdlines.txt merges retroagent.reg: '
              'the Run key, auto-login with no AutoLogonCount, DevicePath → C:\\D.', 'neutral')
    F.cite('hold_loader', 'hold_reboot')
    feed(r3, 'PXE hold · dev host',
         "%s from the loader download: setup's reboots boot the disk" % F.v('hold_6h'),
         'agent', s3)

    # ---- 3. First logon: the agent finishes the job --------------------------
    g3, (r4, r5, r6) = band(g2.y2 + BAND_GAP, 3, "The agent's first logon")
    F.cite('auto_logs_on', 'newimage_flag', 'wpa_restore', 'wpa_provisioning', 'clock_guard')
    s4 = step(r4, '4 · Auto-login starts retro_agent.exe',
              'newimage.flag marks a fresh image. Activation guard: a saved activation of '
              'this same box is restored, and the clock fix never uses up the grace.', 'agent')
    F.cite('wpa_dbl', 'wpa_keyed', 'wpa_share')
    feed(r4, 'Saved activations · NAS', "each box's own wpa.dbl, keyed by its hardware",
         'neutral', s4)
    F.cite('missing_from_cd', 'prefer_force', 'prefer_rank', 'prefer_before_reclaim',
           'index_after_reclaim')
    s5 = step(r5, '5 · Driver passes',
              "Missing drivers from C:\\D, PREFER.TXT forced over XP's ranking, then C:\\D "
              "reclaimed; after that, missing ones come from the share's index.", 'agent')
    F.cite('drvindex', 'own_matcher')
    feed(r5, 'Driver index · NAS', "DRVINDEX, built with the agent's own matcher",
         'neutral', s5)
    F.cite('gamesync', 'gate', 'gate_stops', 'install_reg', 'resolution', 'shortcuts')
    s6 = step(r6, '6 · GAMESYNC',
              'The staged titles the capability gate says this hardware can run: copied, '
              'install.reg merged, a resolution for this monitor, a shortcut each.', 'agent')
    F.cite('library', 'staged', 'launch_txt')
    feed(r6, 'Games-Library · NAS', 'installed trees with launch.txt and install.reg',
         'neutral', s6)

    # ---- the result -----------------------------------------------------------
    F.cite('wallpaper', 'autoarrange')
    end = f.node(BAND_X, g3.y2 + BAND_GAP, BAND_W, 56, '7 · A playable retro PC',
                 'fleet wallpaper and theme, game icons auto-arranged, the agent listening '
                 'on TCP %s' % F.v('agent_port'), role='agent', align='center')

    for a, b in ((s1, s2), (s2, s3), (s3, s4), (s4, s5), (s5, s6), (s6, end)):
        f.edge([a.bottom, (a.bottom.x, b.y)])

    f.note('Step 1, before Windows exists: the router hands out the address, the dev '
           "host's proxyDHCP answers with the boot file, TFTP serves startrom.n12, ntldr "
           'and winnt.sif, and BINL tells setupldr which NIC driver to load.')
    f.note('Step 2: text-mode setup copies XP from the NAS fleet image over SMB1 in %s; '
           'the WIPE=1 answer file repartitions the disk, and $OEM$ lands the agent and '
           '%s driver directories (%s) in C:\\D.'
           % (F.v('textmode_time'), F.v('driver_dirs'), F.v('driver_gb')))
    f.note('Step 3: GUI setup runs from the disk for %s; at T-12 it merges the agent\'s '
           'Run key, permanent auto-login and DevicePath. The dev host holds the box for '
           '%s from the loader download, so setup\'s reboots boot the disk instead of '
           're-imaging.' % (F.v('gui_time'), F.v('hold_6h')))
    f.note('Steps 4 to 6, at first logon: auto-login starts the agent, which restores '
           'this box\'s own saved activation if it has one and never lets the clock fix '
           'use up the activation grace; '
           'installs missing drivers from C:\\D and the PREFER.TXT drivers XP\'s ranking '
           'passes over, reclaims C:\\D, and after that takes missing drivers from the '
           'share\'s index; then GAMESYNC copies the staged titles this hardware can run '
           'and sets each one up for this monitor.')
    f.note('Step 7: a playable retro PC with the fleet wallpaper and theme, its game icons '
           'auto-arranged and the agent listening on TCP %s.' % F.v('agent_port'))
    F.check_all_drawn()
    return f


FIGURES = [ra_pxe]
