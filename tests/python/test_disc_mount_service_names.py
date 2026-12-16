"""The disc-mount probe matches SERVICE names, not product names.

THE DEFECT, measured on .246 on 2026-08-31. `caps_detect()` listed the string
`"WinCDEmu"`, but WinCDEmu's driver is registered as **`BazisVirtualCDBus`** --
only its `DisplayName` reads "WinCDEmu Virtual Bus Driver". So the probe never
matched, and `HWPROFILE` reported `disc_mount:false` on the very box that had
just proved the Serious Sam disc check *using WinCDEmu*.

WHY IT IS NOT COSMETIC. This capability **suppresses shortcuts**: the gate
withholds every disc-needing launcher on a box it believes has no mounter. So
one wrong string meant

  * a machine that could run four disc titles silently received none of their
    shortcuts, and
  * any sweep that launched one directly recorded a **`failed`** cell against a
    title that was never given its disc -- a false failure that then tells the
    next agent not to bother.

Four such cells were found in the database, all from a sweep that bypassed the
gate by running `Play <Game>.bat` directly.

THE RULE: verify the SERVICE name on a box that has the product --

    reg query HKLM\\SYSTEM\\CurrentControlSet\\services /f "<product>" /d /s

-- rather than assuming it matches the product name.

Source-only; no agent build and no fleet needed.
"""
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "agent", "src", "hwprofile.c")


def _mount_svc_list():
    with open(SRC, encoding="utf-8", errors="replace") as f:
        src = f.read()
    m = re.search(r"mount_svc\[\]\s*=\s*\{(.*?)\}", src, re.S)
    assert m, "mount_svc[] is gone from hwprofile.c"
    return [s for s in re.findall(r'"([^"]+)"', m.group(1))]


def test_wincdemu_is_matched_by_its_real_driver_name():
    names = _mount_svc_list()
    assert "BazisVirtualCDBus" in names, (
        "WinCDEmu's driver is registered as BazisVirtualCDBus. Without it the "
        "probe reports disc_mount:false on a box that mounts images fine, the "
        "gate then SUPPRESSES every disc-needing shortcut there, and any sweep "
        "that launches one anyway records a false `failed`.")


def test_the_old_product_name_is_kept_too():
    """Removing it would be an unforced regression on any box that did use it."""
    assert "WinCDEmu" in _mount_svc_list(), (
        "the literal 'WinCDEmu' was dropped; keep it - older builds registered "
        "under that name and it costs one string to stay compatible")


def test_the_daemon_tools_names_survive():
    """The fleet's five DAEMON Tools boxes depend on these."""
    names = _mount_svc_list()
    for svc in ("d347bus", "d347prt", "sptd"):
        assert svc in names, "%s is gone; five fleet boxes detect via d347bus" % svc


def test_the_comment_records_how_to_verify_a_service_name():
    """The trap is general, so the fix has to teach the method, not just patch
    the one string."""
    with open(SRC, encoding="utf-8", errors="replace") as f:
        src = f.read()
    assert "reg query" in src and "services" in src, (
        "hwprofile.c no longer explains how to look up a mounter's real "
        "SERVICE name; the next person adds a product name and it silently "
        "never matches")


def _body(src, name):
    m = re.search(r"^static[\w \*]*\b" + re.escape(name) + r"\s*\([^;]*?\)\s*\{", src, re.M | re.S)
    assert m, "%s is gone from hwprofile.c" % name
    i = src.index("{", m.start())
    d = 0
    for j in range(i, len(src)):
        d += {"{": 1, "}": -1}.get(src[j], 0)
        if d == 0:
            return src[i:j + 1]
    raise AssertionError(name)


def test_windows_9x_finds_a_mounter_by_its_root_enumerated_device():
    """WINDOWS 9x KEEPS NO Services\\<name> KEY FOR A WDM DRIVER - so on Win98
    the service probe can never see a mounter, and every disc title's shortcut
    is suppressed on a box that mounts discs fine.

    Measured in the Win98 SE build VM (a W98BUILD clone with DAEMON Tools 3.47
    installed and mounting - Incoming, Re-Volt and Midtown Madness were played
    off it), 2026-12-16, agent 1.105.0: HKLM\\Enum\\Root\\d347bus\\0000
    (HardwareID D347BUS, driver Class\\System\\0020 = NTMPDriver d347bus.sys,
    DriverVersion 3.47.0.0), no Services\\d347bus, no SOFTWARE\\DT Soft key -
    HWPROFILE said disc_mount:false and GAMESYNC logged "SHORTCUT SUPPRESSED
    ... needs disc_mount" for all three. With the probe below: disc_mount:true,
    evidence "Enum\\Root\\d347bus", and the same GAMESYNC made all three
    shortcuts with no stand-in key (~/.retro-fleet/era243/_dtdetect/)."""
    with open(SRC, encoding="utf-8", errors="replace") as f:
        src = f.read()
    probe = _body(src, "root_device_exists")
    assert '"Enum\\\\Root\\\\%s"' in probe and "key_exists(path)" in probe, (
        "the 9x probe must open HKLM\\Enum\\Root\\<hardware id> - where Win9x "
        "keeps a root-enumerated driver - or Win98 never reports a mounter")
    caps = _body(src, "caps_detect")
    loop = caps[caps.index("for (i = 0; mount_svc[i]; i++)"):]
    loop = loop[:loop.index("break;")]
    assert "service_exists(mount_svc[i])" in loop and "root_device_exists(mount_svc[i]" in loop, (
        "both probes must run over the SAME driver names: a name added for NT "
        "must be found on 9x too, and the reverse")
    assert "evidence = root_key" in loop, (
        "disc_mount_evidence must name the key that matched (Enum\\Root\\d347bus "
        "on Win98), or a 9x hit cannot be told from an NT one in HWPROFILE")


def test_the_9x_probe_matches_the_hardware_id_never_a_description():
    """DAEMON Tools hides from copy protection: on Win98 its bus device's
    DeviceDesc reads "PnP BIOS Extension" and its drive "GENERIC DVD-ROM". A
    probe that looked for "DAEMON" in a description would never match."""
    with open(SRC, encoding="utf-8", errors="replace") as f:
        src = f.read()
    probe = _body(src, "root_device_exists")
    assert "DeviceDesc" not in probe and "DAEMON" not in probe
    assert "PnP BIOS Extension" in src, (
        "keep the measured disguise in the comment - it is why the hardware id "
        "is the only thing to match")
