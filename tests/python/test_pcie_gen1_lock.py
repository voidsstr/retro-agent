r"""RMPcieLinkSpeed = 0x8000000A holds an NVIDIA card at PCIe Gen1 - and must keep meaning that.

WHY THIS EXISTS
---------------
.186 (ASUS P5QL/EPU, Intel P43, BIOS 0408, Windows 7 x64) with an MSI GTX 1650
(TU117) started its NVIDIA driver on about 2 boots in 7. The rest were Code 43,
and both good starts failed later: a hard hang right after logon, and a TDR /
0x116 after 8.5 hours. Setting the driver's own registry value
RMPcieLinkSpeed = 0x8000000A, and changing nothing else, gave 5 of 5 reboots at
Code 0, 1920x1080 at 60 Hz, link x16 Gen1, and Doom 3 timedemo loops with the
link at Gen1 through every P-state change (2026-12-15; fleetbook
turing-on-intel-p43-pcie-gen1-lock).

THE TRAP THESE TESTS PIN: the fields are ALLOW_GENn, not "max gen". In NVIDIA's
nvrm_registry.h each 2-bit field reads 0 = default, 1 = ENABLE, 2 = DISABLE, so
"Gen1 only" is spelled DISABLE Gen2 + DISABLE Gen3 = 0xA. The plausible-looking
0x1 or 0x80000001 ENABLES Gen2 - the opposite of the fix - and nothing on the
box says so until the Code 43s and hangs come back.

The script must also fail LOUDLY (a read-back that does not match reaches a
non-zero exit), touch only NVIDIA display keys - including the Code 43 stub
Control\Video\{GUID}\0000 that holds only "Device Description" - and change
nothing on an argument it does not know.

Boxes run the copy on the share (Files/Utility/Drivers/NVIDIA-472.12-win7-x64/), so the
last test fails when the repo copy and the published copy drift apart.
"""
import hashlib
import os
import re

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CMD = os.path.join(REPO, "provisioning", "win64", "pcie-gen1-lock.cmd")
SHARE = "/mnt/retro-share"
SHARE_COPY = os.path.join(SHARE, "Files", "Utility", "Drivers", "NVIDIA-472.12-win7-x64", "pcie-gen1-lock.cmd")

# NVIDIA open-gpu-kernel-modules src/nvidia/interface/nvrm_registry.h,
# NV_REG_STR_RM_PCIE_LINK_SPEED "RMPcieLinkSpeed": GEN2-GEN5 and LOCK_AT_LOAD are
# identical in 515.43.04 and main; ALLOW_GEN6 (9:8) is in main only.
FIELDS = {
    "ALLOW_GEN2": (1, 0),
    "ALLOW_GEN3": (3, 2),
    "ALLOW_GEN4": (5, 4),
    "ALLOW_GEN5": (7, 6),
    "ALLOW_GEN6": (9, 8),
    "LOCK_AT_LOAD": (31, 31),
}
DEFAULT, ENABLE, DISABLE = 0, 1, 2


def field(value, name):
    hi, lo = FIELDS[name]
    return (value >> lo) & ((1 << (hi - lo + 1)) - 1)


def _raw():
    with open(CMD, "rb") as f:
        return f.read()


def _lines():
    return _raw().decode("ascii").splitlines()


def _code():
    """The script without its rem comments, which quote the very value and
    switches these tests look for."""
    return "\n".join(line for line in _lines() if not line.strip().lower().startswith("rem"))


def _label_body(label):
    """The lines of one :label, up to the next label."""
    out, inside = [], False
    for line in _code().splitlines():
        s = line.strip()
        if s.startswith(":") and not s.startswith("::"):
            if inside:
                break
            inside = s[1:].split()[0].lower() == label
            continue
        if inside and s:
            out.append(s)
    assert out, "no :%s label in the script" % label
    return out


def _written_value():
    """The one value the script writes: name, type and data, from its only reg add."""
    code = _code()
    adds = re.findall(r"(?im)^\s*reg\s+add\s+\S+\s+/v\s+(\S+)\s+/t\s+(\S+)\s+/d\s+(\S+)", code)
    assert len(adds) == 1 and len(re.findall(r"(?i)\s/d\s+\S+", code)) == 1, (
        "expected exactly one value written, found %r" % (adds,))
    name, typ, val = adds[0]
    assert name.lower() == "rmpcielinkspeed" and typ.upper() == "REG_DWORD", adds[0]
    return int(val, 0)


def test_it_exists_and_every_line_is_crlf():
    raw = _raw()
    assert raw.count(b"\n") > 20
    assert raw.count(b"\r\n") == raw.count(b"\n"), (
        "every line must end CRLF: cmd can miss a goto label in a bare-LF batch file")


def test_the_value_disallows_gen2_and_gen3_and_locks_at_load():
    v = _written_value()
    assert v == 0x8000000A
    assert field(v, "ALLOW_GEN2") == DISABLE
    assert field(v, "ALLOW_GEN3") == DISABLE
    assert field(v, "LOCK_AT_LOAD") == 1
    for gen in ("ALLOW_GEN4", "ALLOW_GEN5", "ALLOW_GEN6"):
        assert field(v, gen) == DEFAULT, f"{gen}: TU117 has no Gen4+, leave it at default"


def test_the_tempting_spellings_of_gen1_enable_gen2_instead():
    for wrong in (0x1, 0x80000001):
        assert field(wrong, "ALLOW_GEN2") == ENABLE, hex(wrong)
    # 0x2 alone disallows Gen2 but leaves Gen3 at default and the lock off
    assert field(0x2, "ALLOW_GEN3") == DEFAULT and field(0x2, "LOCK_AT_LOAD") == 0


def test_the_read_back_looks_for_the_value_it_writes():
    m = re.findall(r'findstr /i "(0x[0-9A-Fa-f]+)"', _code())
    assert m, "the script must read RMPcieLinkSpeed back, not trust reg add"
    assert {int(x, 16) for x in m} == {_written_value()}


def test_a_failed_read_back_reaches_a_failure_exit():
    """Control flow, not just strings: a mismatch goes to :bad, :bad counts it,
    a count reaches :failed before any success exit, and :failed exits 1."""
    check = _label_body("check")
    assert any("reg query %1 /v rmpcielinkspeed" in l.lower() and
               l.lower().endswith('findstr /i "0x8000000a" >nul || goto :bad') for l in check), check
    assert any(l.lower().endswith("&& goto :bad") and "rmpcielinkspeed" in l.lower()
               for l in _label_body("checkundo")), "after undo, a value still present must be a failure"
    assert any(l.lower() == "set /a bad+=1" for l in _label_body("bad"))
    code = _code().lower()
    for needed in ("exit /b 0", "if %found% equ 0 goto :none", "if %bad% gtr 0 goto :failed"):
        assert needed in code, "missing: %s" % needed
    first_ok = code.index("exit /b 0")
    assert code.index("if %found% equ 0 goto :none") < first_ok, "no-key case must exit before success"
    assert code.index("if %bad% gtr 0 goto :failed") < first_ok, "a failed key must exit before success"
    assert "exit /b 1" in _label_body("failed")[-1].lower()
    assert "exit /b 2" in _label_body("none")[-1].lower()


def test_it_targets_nvidia_display_keys_only_and_filters_before_any_write():
    code = _code()
    low = code.lower()
    assert "control\\class\\{4d36e968-e325-11ce-bfc1-08002be10318}" in low, "display class"
    assert "control\\video" in low
    one = [l.lower() for l in _label_body("one")]
    nvidia_id = 'reg query %1 /v matchingdeviceid 2>nul | findstr /i "ven_10de" >nul && goto :nvidia'
    other_id = "reg query %1 /v matchingdeviceid >nul 2>&1 && goto :eof"
    stub = 'reg query %1 /v "device description" 2>nul | findstr /i "nvidia" >nul || goto :eof'
    assert one[:3] == [nvidia_id, other_id, stub], (
        "an NVIDIA MatchingDeviceId goes on; any other MatchingDeviceId stops; a key with none is "
        "taken only when its Device Description names NVIDIA - the Code 43 Video stub: %r" % one[:3])
    # every write, delete and count happens after that filter
    assert low.index(nvidia_id) < low.index("set /a found+=1") < low.index("reg add") < low.index("reg delete")


def test_an_unknown_argument_changes_nothing():
    low = _code().lower()
    assert "set mode=\n" in low + "\n" or re.search(r"(?m)^set mode=$", low), "MODE must start empty"
    assert 'if "%~1"=="" set mode=set' in low
    assert 'if /i "%~1"=="check" set mode=check' in low
    assert 'if /i "%~1"=="undo" set mode=undo' in low
    guard = "if not defined mode goto :usage"
    assert guard in low and low.index(guard) < low.index("call :walk"), (
        "the unknown-argument exit must come before the first walk")
    usage = [l.lower() for l in _label_body("usage")]
    assert any("nothing changed" in l for l in usage) and usage[-1] == "exit /b 3"


def test_the_header_documents_the_real_exit_codes_and_the_nvidia_smi_path():
    head = "\n".join(l for l in _lines() if l.lower().startswith("rem"))
    for n in (0, 1, 2, 3):
        assert re.search(r"\b%d = " % n, head), "exit %d is not documented in the header" % n
        assert "exit /b %d" % n in _code().lower(), "the header documents exit %d the script never returns" % n
    assert '"C:\\Program Files\\NVIDIA Corporation\\NVSMI\\nvidia-smi.exe"' in head, (
        "nvidia-smi is not on PATH on a Windows 7 standard driver - give the full path")


def test_no_percent_sign_in_a_rem_line():
    for line in _lines():
        if line.strip().lower().startswith("rem"):
            assert "%" not in line, f"cmd expands % even in a rem line; a '%~' there aborts the script: {line!r}"


def test_no_parentheses_in_echoed_text():
    """CLAUDE.md: a ( or ) in text cmd expands inside a block closes the block."""
    for line in _code().splitlines():
        low = line.lower()
        if "echo " in low:
            text = line[low.index("echo ") + 5:]
            assert "(" not in text and ")" not in text, line


def _md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def test_the_published_copy_is_the_repo_copy():
    if not os.path.isdir(os.path.join(SHARE, "Files", "Utility")):
        pytest.skip(f"SHARE NOT MOUNTED at {SHARE}: the published pcie-gen1-lock.cmd was NOT compared")
    assert os.path.isfile(SHARE_COPY), f"missing from the share: {SHARE_COPY}"
    assert _md5(SHARE_COPY) == _md5(CMD), (
        "the share copy - the one boxes run - differs from the repo: publish with "
        "scripts/fleet/sharewrite.py put provisioning/win64/pcie-gen1-lock.cmd "
        "'Files/Utility/Drivers/NVIDIA-472.12-win7-x64/pcie-gen1-lock.cmd'")
