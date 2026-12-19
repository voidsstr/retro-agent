"""The Win98 VM tools must power-cycle the VM they were pointed at.

2026-12-19: dostrial.py was run against the second build VM (W98_UNIT=w98dx7,
W98_VMDIR=vm98-dx7) and, when the guest's shutdown hung, it stopped and
started a hard-coded 'w98box' with the default VM folder - booting a fresh
86Box on the FIRST VM's disk, which another session was using. sweep.py's
reset_vm() already honoured W98_UNIT/W98_VMDIR/W98_DISPLAY; dostrial now goes
through the same names.
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..', 'scripts', 'vm', 'win98')


def code(name):
    """The file without comments and docstrings' prose lines that merely
    mention the old name - only string literals passed to systemctl or
    systemd-run matter."""
    return open(os.path.join(TOOLS, name)).read()


class VmToolsUseTheirOwnUnit(unittest.TestCase):
    def test_no_tool_starts_or_stops_a_literal_unit(self):
        for name in ('dostrial.py', 'sweep.py', 'trial.py', 'vmclose.py'):
            p = os.path.join(TOOLS, name)
            if not os.path.exists(p):
                continue
            src = code(name)
            # a literal unit in a systemctl/systemd-run argv is the bug
            self.assertNotRegex(src, r"'--unit=w98box'", name)
            self.assertNotRegex(src, r"\[\s*'systemctl',\s*'--user',\s*'(stop|start|restart)',\s*'w98", name)

    def test_dostrial_power_cycle_uses_sweep_unit_and_forwards_the_vm(self):
        src = code('dostrial.py')
        m = re.search(r"def power_cycle\(\):(.*?)\n\n\n", src, re.S)
        self.assertIsNotNone(m, 'dostrial.power_cycle() is gone')
        body = m.group(1)
        self.assertIn('sweep.UNIT', body)
        self.assertIn('W98_VMDIR', body)
        self.assertIn('W98_DISPLAY', body)


class SlotGuard(unittest.TestCase):
    """2026-12-19, second half: the unit name cannot say whether the DISK is
    free - another session ran vm98 under its own unit (w98sup). start_vm()
    must refuse when any 86Box holds the --vmpath or the display is live."""

    def setUp(self):
        import sys
        sys.path.insert(0, TOOLS)
        import sweep
        self.sweep = sweep

    def _run(self, pgrep_out, lock_pid=None, alive=True):
        import unittest.mock as m
        import subprocess
        res = subprocess.CompletedProcess([], 0, stdout=pgrep_out, stderr='')
        real_exists = os.path.exists

        def exists(p):
            if p.startswith('/proc/'):
                return alive
            return real_exists(p)
        opener = m.mock_open(read_data='%s\n' % lock_pid) if lock_pid else None
        with m.patch.object(self.sweep.subprocess, 'run', return_value=res), \
                m.patch.object(self.sweep.os.path, 'exists', side_effect=exists):
            if opener:
                with m.patch('builtins.open', opener):
                    return self.sweep.vm_slot_busy('/vms/vm98', ':22')
            with m.patch('builtins.open', side_effect=OSError):
                return self.sweep.vm_slot_busy('/vms/vm98', ':22')

    def test_refuses_when_another_86box_holds_the_disk(self):
        out = '123 /x/86Box --vmpath /vms/vm98 --rompath /r --noconfirm\n'
        self.assertIn('already running', self._run(out))

    def test_other_vm_does_not_block(self):
        out = '123 /x/86Box --vmpath /vms/vm98-dx7 --rompath /r\n'
        self.assertEqual('', self._run(out))

    def test_refuses_on_live_display_lock(self):
        self.assertIn('taken', self._run('', lock_pid=4242, alive=True))

    def test_stale_display_lock_is_not_a_refusal(self):
        self.assertEqual('', self._run('', lock_pid=4242, alive=False))

    def test_start_vm_raises_instead_of_starting(self):
        import unittest.mock as m
        with m.patch.object(self.sweep, 'vm_slot_busy', return_value='86Box is already running on x'), \
                m.patch.object(self.sweep.time, 'sleep'), \
                m.patch.object(self.sweep.subprocess, 'run') as run:
            with self.assertRaises(SystemExit):
                self.sweep.start_vm()
            self.assertFalse(any('systemd-run' in str(c) for c in run.call_args_list))


class SweepSkipsRealDos(unittest.TestCase):
    """2026-12-19: the sweep launched CyberRace, a real-DOS title; its shortcut
    restarted the VM into DOS, the agent vanished and the sweep power-cycled
    the VM mid-game and then gave up. A launcher with RDGAME.BAT beside it is
    skipped and pointed at dostrial.py --pif."""

    def setUp(self):
        import sys
        sys.path.insert(0, TOOLS)
        import sweep
        self.sweep = sweep

    def _ask(self, listing=None, exc=None):
        import asyncio
        import json as _j
        import unittest.mock as m

        async def fake(c, line, binary=False):
            self.assertEqual(line, 'DIRLIST C:\\GAMES\\DOS-CY~1')
            if exc:
                raise exc
            return _j.dumps(listing)
        with m.patch.object(self.sweep, 'cmd', side_effect=fake):
            return asyncio.run(self.sweep.is_real_dos(None, 'C:\\GAMES\\DOS-CY~1\\Play CyberRace.bat'))

    def test_rdgame_beside_the_launcher_is_real_dos(self):
        self.assertTrue(self._ask([{'name': 'Play CyberRace.bat'}, {'name': 'rdgame.bat'}]))

    def test_ordinary_title_is_swept(self):
        self.assertFalse(self._ask([{'name': 'Play Doom.bat'}, {'name': 'DOOM.EXE'}]))

    def test_unreadable_dir_is_swept_not_skipped(self):
        self.assertFalse(self._ask(exc=RuntimeError('ERR')))


if __name__ == '__main__':
    unittest.main()
