"""COMMAND.COM traps that silently broke a staged DOS launcher (2026-12-19).

Measured in a Win98 DOS box (scripts/dosgames/README.md, "Hard-won gotchas"):
  * `find ":\\"` - FIND reads \\" as a literal quote, the string runs on to the
    end of the line and FIND then waits on the keyboard: a blank screen forever.
  * `if ... > FILE` - COMMAND.COM opens (and EMPTIES) FILE even when the IF is
    false. Power F1's PF1CFG.BAT wiped its own good path that way.
This lints every DOS batch file tracked in the repo for both, and checks the
lint itself against the two lines that bit.
"""
import os
import re
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

FIND_BACKSLASH_QUOTE = re.compile(r'\bfind(\.exe)?\s+(/\w\s+)*"[^"\r\n]*\\"', re.I)
IF_REDIRECT = re.compile(r'^\s*@?if\b[^\r\n]*?(?<![0-9])>>?\s*(?!nul\b)[^\s&|]+', re.I)


def traps(text):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if re.match(r'^\s*@?rem\b', line, re.I) or line.lstrip().startswith('::'):
            continue
        if FIND_BACKSLASH_QUOTE.search(line):
            out.append((n, 'backslash before the closing quote of a FIND string', line))
        if IF_REDIRECT.search(line):
            out.append((n, 'redirect on an IF line empties the file even when the IF is false', line))
    return out


class LintCatchesWhatBit(unittest.TestCase):
    def test_the_two_lines_that_bit(self):
        self.assertTrue(traps('truename . | find ":\\" > PF1DIR.TXT'))
        self.assertTrue(traps('if errorlevel 1 cd > PF1DIR.TXT'))

    def test_the_fixed_lines_pass(self):
        fixed = ('truename . | find ":" | find /v " " > PF1DIR.TXT\r\n'
                 'find ":" PF1DIR.TXT > nul\r\n'
                 'if not errorlevel 1 goto havepath\r\n'
                 'cd > PF1DIR.TXT\r\n'
                 'if exist X.TXT del X.TXT > nul\r\n'
                 'rem if errorlevel 1 cd > PF1DIR.TXT  (a comment is fine)\r\n')
        self.assertEqual([], traps(fixed))


class TrackedDosBatchesAreClean(unittest.TestCase):
    def test_no_tracked_dos_batch_has_a_trap(self):
        files = subprocess.run(['git', 'ls-files', '*.bat', '*.BAT', '*.Bat'], cwd=ROOT,
                               capture_output=True, text=True).stdout.split()
        dos = [f for f in files if re.search(r'dosgames|rundos|win98|dali', f, re.I)]
        self.assertTrue(dos, 'no DOS batch files found - the lint is checking nothing')
        bad = []
        for f in dos:
            text = open(os.path.join(ROOT, f), encoding='latin-1').read()
            bad += ['%s:%d %s: %s' % (f, n, why, line.strip()) for n, why, line in traps(text)]
        self.assertEqual([], bad)


if __name__ == '__main__':
    unittest.main()
