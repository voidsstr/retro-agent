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


if __name__ == '__main__':
    unittest.main()
