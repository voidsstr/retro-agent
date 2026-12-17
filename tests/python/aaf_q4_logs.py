"""Two C:\\glideaa.log files our h5 Glide's AA resolve filter wrote ON .124 - a helper for
tests/python/test_v56k_aa_round.py and test_v56k_aa_round_stop.py, not a test.

The Quincunx track's attended rounds B (qx_sharp, "Q4 sharper": chip 1 filtered) and C
(qx_smooth, "Q4 smoother": chips 1 and 3 filtered) of 2026-12-16, V5 6000 at cfg 7 (4x),
Quake III 800x600x32, the Glide fork retro3dfx-quincunx 1addbe8 (build 13812fea): that track's
evidence cells B_qx_sharp_cfg7/q3_800x32_glideaa.log (md5 64b64a618cb2910e55d2629c1176463e) and
C_qx_smooth_cfg7/q3_800x32_glideaa.log (md5 8410ffe5843f95e75d936214da124188), verbatim (CRLF, as
the DLL writes them).

The 094g integration's final review (2026-12-16) judged the round tool's verdict against these
and against them EDITED with the DLL's own failure strings (h5aafilter.h / hwcaaf.c); the
`with_*` helpers below make those edits - a failure written exactly as the DLL writes it.
"""
import re

CRLF = "\r\n"

Q4_SHARP_800x32 = (
    '2026-12-16 15:40:21.953 pid=332 caps: RETRO3DFX_CAPS 1 RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=stock RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_smooth RETRO3DFX_DEFAULT:FX_GLIDE_AA_FILTER=stock RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=0 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=auto RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.25 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.5 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.75 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.0 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.5 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-2.0 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=* RETRO3DFX_DEFAULT:FX_GLIDE_AA_LOD_BIAS=0 RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=0 RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=1 RETRO3DFX_DEFAULT:FX_GLIDE_AA8_ROOKS=0' + CRLF +
    '2026-12-16 15:40:21.953 pid=332 open: FX_GLIDE_AA_FILTER=qx_sharp FX_GLIDE_AA_LOD_BIAS=(unset) FX_GLIDE_AA8_ROOKS=(unset) Diag\\AaFilter=(absent)0 | board 0: 4 chips (board 4), 4 samples, SLI 1, 1 sample(s)/chip, analog 1, 800x600, origin lower-left' + CRLF +
    '2026-12-16 15:40:21.953 pid=332 open: chip0 master (DAC, analog pair) found cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00020820 size=00258320 end=0025731f stride=00190019' + CRLF +
    '2026-12-16 15:40:21.953 pid=332 open: chip1 feeder -> chip 0 found cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019' + CRLF +
    '2026-12-16 15:40:21.953 pid=332 open: chip2 analog pair (DAC) found cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019' + CRLF +
    '2026-12-16 15:40:21.953 pid=332 open: chip3 feeder -> chip 2 found cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019' + CRLF +
    '2026-12-16 15:40:21.953 pid=332 open: Q4 sharper (4 chips, cfg 7, chip 1 filtered) - filtered chips 0x2, filter bilinear, phase x 40190 y 4012c, step fffff, pulse off, thold left as the kernel wrote it' + CRLF +
    '2026-12-16 15:40:21.953 pid=332 step: aafilter: scaler writes (reg=chip val=new vidProcCfg) chip=1 val=026fc181' + CRLF +
    '2026-12-16 15:40:21.968 pid=332 step: aafilter: scaler written (reg=chip) chip=1 val=00000000' + CRLF +
    '2026-12-16 15:40:21.968 pid=332 open: chip0 master (DAC, analog pair) point (not written) read back cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00020820 size=00258320 end=0025731f stride=00190019 -> unchanged' + CRLF +
    '2026-12-16 15:40:21.968 pid=332 open: chip1 feeder -> chip 0 BILINEAR wrote cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c | read back cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c thold=00010410 size=00258320 end=0025731f stride=00190019 -> ok' + CRLF +
    '2026-12-16 15:40:21.968 pid=332 open: chip2 analog pair (DAC) point (not written) read back cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019 -> unchanged' + CRLF +
    '2026-12-16 15:40:21.968 pid=332 open: chip3 feeder -> chip 2 point (not written) read back cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019 -> unchanged' + CRLF +
    '2026-12-16 15:40:21.968 pid=332 open: ACTIVE Q4 sharper (4 chips, cfg 7, chip 1 filtered) (5 register writes)' + CRLF +
    "2026-12-16 15:40:21.968 pid=332 jitter: row 11 now carries the table's samples (lower-left origin, y flipped): chip0 x=0c y=08 aaCtrl=0103040c | chip1 x=10 y=00 aaCtrl=00040010 | chip2 x=08 y=0c aaCtrl=01820608 | chip3 x=04 y=04 aaCtrl=00810204" + CRLF +
    '2026-12-16 15:40:21.968 pid=332 jitter: FX_GLIDE_AA_CLIP off for this open (row 0 and column 0 are drawn; set FX_GLIDE_AA_CLIP to choose)' + CRLF +
    '2026-12-16 15:40:58.203 pid=332 close: chip1 feeder -> chip 0 before the restore cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c thold=00010410 size=00258320 end=0025731f stride=00190019 -> still the resolve filter' + CRLF +
    '2026-12-16 15:40:58.203 pid=332 step: aafilter: scaler restore (reg=chip val=vidProcCfg) chip=1 val=026d0181' + CRLF +
    '2026-12-16 15:40:58.203 pid=332 step: aafilter: scaler restored (reg=chip) chip=1 val=00000000' + CRLF +
    '2026-12-16 15:40:58.203 pid=332 close: chip1 feeder -> chip 0 restored, read back cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019 -> ok (stock scaler)' + CRLF +
    '2026-12-16 15:40:58.203 pid=332 close: Q4 sharper (4 chips, cfg 7, chip 1 filtered) done, 0 suspend/resume toggle(s)' + CRLF
)

Q4_SMOOTH_800x32 = (
    '2026-12-16 15:50:01.843 pid=1936 caps: RETRO3DFX_CAPS 1 RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=stock RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_smooth RETRO3DFX_DEFAULT:FX_GLIDE_AA_FILTER=stock RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=0 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=auto RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.25 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.5 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.75 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.0 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.5 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-2.0 RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=* RETRO3DFX_DEFAULT:FX_GLIDE_AA_LOD_BIAS=0 RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=0 RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=1 RETRO3DFX_DEFAULT:FX_GLIDE_AA8_ROOKS=0' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: FX_GLIDE_AA_FILTER=qx_smooth FX_GLIDE_AA_LOD_BIAS=(unset) FX_GLIDE_AA8_ROOKS=(unset) Diag\\AaFilter=(absent)0 | board 0: 4 chips (board 4), 4 samples, SLI 1, 1 sample(s)/chip, analog 1, 800x600, origin lower-left' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: chip0 master (DAC, analog pair) found cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00020820 size=00258320 end=0025731f stride=00190019' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: chip1 feeder -> chip 0 found cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: chip2 analog pair (DAC) found cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: chip3 feeder -> chip 2 found cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: Q4 smoother (4 chips, cfg 7, chips 1 and 3 filtered) - filtered chips 0xa, filter bilinear, phase x 40190 y 4012c, step fffff, pulse off, thold left as the kernel wrote it' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 step: aafilter: scaler writes (reg=chip val=new vidProcCfg) chip=1 val=026fc181' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 step: aafilter: scaler written (reg=chip) chip=1 val=00000000' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 step: aafilter: scaler writes (reg=chip val=new vidProcCfg) chip=3 val=026fc181' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 step: aafilter: scaler written (reg=chip) chip=3 val=00000000' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: chip0 master (DAC, analog pair) point (not written) read back cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00020820 size=00258320 end=0025731f stride=00190019 -> unchanged' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: chip1 feeder -> chip 0 BILINEAR wrote cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c | read back cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c thold=00010410 size=00258320 end=0025731f stride=00190019 -> ok' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: chip2 analog pair (DAC) point (not written) read back cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019 -> unchanged' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: chip3 feeder -> chip 2 BILINEAR wrote cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c | read back cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c thold=00010410 size=00258320 end=0025731f stride=00190019 -> ok' + CRLF +
    '2026-12-16 15:50:01.843 pid=1936 open: ACTIVE Q4 smoother (4 chips, cfg 7, chips 1 and 3 filtered) (10 register writes)' + CRLF +
    "2026-12-16 15:50:01.859 pid=1936 jitter: row 11 now carries the table's samples (lower-left origin, y flipped): chip0 x=0a y=0a aaCtrl=0142850a | chip1 x=12 y=7e aaCtrl=0fc4bf12 | chip2 x=06 y=06 aaCtrl=00c18306 | chip3 x=0e y=02 aaCtrl=0043810e" + CRLF +
    '2026-12-16 15:50:01.859 pid=1936 jitter: FX_GLIDE_AA_CLIP off for this open (row 0 and column 0 are drawn; set FX_GLIDE_AA_CLIP to choose)' + CRLF +
    '2026-12-16 15:50:37.484 pid=1936 close: chip1 feeder -> chip 0 before the restore cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c thold=00010410 size=00258320 end=0025731f stride=00190019 -> still the resolve filter' + CRLF +
    '2026-12-16 15:50:37.484 pid=1936 close: chip3 feeder -> chip 2 before the restore cfg=026fc181 dudx=000fffff dvdy=000fffff dudxOfs=64040190 dvdyOfs=0004012c thold=00010410 size=00258320 end=0025731f stride=00190019 -> still the resolve filter' + CRLF +
    '2026-12-16 15:50:37.484 pid=1936 step: aafilter: scaler restore (reg=chip val=vidProcCfg) chip=1 val=026d0181' + CRLF +
    '2026-12-16 15:50:37.484 pid=1936 step: aafilter: scaler restored (reg=chip) chip=1 val=00000000' + CRLF +
    '2026-12-16 15:50:37.500 pid=1936 step: aafilter: scaler restore (reg=chip val=vidProcCfg) chip=3 val=026d0181' + CRLF +
    '2026-12-16 15:50:37.500 pid=1936 step: aafilter: scaler restored (reg=chip) chip=3 val=00000000' + CRLF +
    '2026-12-16 15:50:37.500 pid=1936 close: chip1 feeder -> chip 0 restored, read back cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019 -> ok (stock scaler)' + CRLF +
    '2026-12-16 15:50:37.500 pid=1936 close: chip3 feeder -> chip 2 restored, read back cfg=026d0181 dudx=00000000 dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 end=0025731f stride=00190019 -> ok (stock scaler)' + CRLF +
    '2026-12-16 15:50:37.500 pid=1936 close: Q4 smoother (4 chips, cfg 7, chips 1 and 3 filtered) done, 0 suspend/resume toggle(s)' + CRLF
)


def lines(text):
    return text.split(CRLF)


def replace_line(text, contains, new_tail, nth=0):
    """the nth line holding `contains`, its text from `contains` on replaced by new_tail"""
    out, seen = [], 0
    for ln in lines(text):
        if contains in ln:
            if seen == nth:
                ln = ln[:ln.index(contains)] + new_tail
            seen += 1
        out.append(ln)
    assert seen > nth, contains
    return CRLF.join(out)


def drop_lines(text, pattern):
    return CRLF.join(ln for ln in lines(text) if not re.search(pattern, ln))


def prefix(text):
    """the date, time and pid every line of this log starts with"""
    return re.match(r"\S+ \S+ pid=\d+ ", text).group(0)


def with_close_restore_mismatch(text, chip):
    """the close's restore of `chip` did not read back the stock scaler (h5AafRestoreAll)"""
    return replace_line(text, f"close: chip{chip} ", re.search(
        rf"close: chip{chip} [^\r\n]*restored, read back [^\r\n]*-> ", text).group(0)
        + "MISMATCH - the chip did not take the restore",
        nth=1)


def with_close_not_the_filter(text, chip):
    """before the close's restore, `chip` no longer held the filter (h5AafClose)"""
    old = re.search(rf"close: chip{chip} [^\r\n]*before the restore [^\r\n]*-> ", text).group(0)
    return replace_line(text, f"close: chip{chip} ", old + "NOT what the open wrote", nth=0)


def with_rollback_at_the_open(text):
    """chip 1's write also reached chip 3 (or chip 1 did not latch): the open's read-back
    mismatched, every filtered chip was rolled back and re-read clean - no banner - and the
    open says NOT active (h5AafWriteAll, h5AafRollbackCheck, hwcaaf.c hwcAafOpen)"""
    p = prefix(text)
    out = []
    for ln in lines(text):
        if "open: chip3 feeder -> chip 2 point (not written) read back" in ln:
            ln = ln.replace("-> unchanged", "-> CHANGED - a write reached a chip it was not for")
        if "open: ACTIVE " in ln:
            name = ln.split("open: ACTIVE ", 1)[1].rsplit(" (", 1)[0]
            out += [p + "open: read-back MISMATCH - rolling every filtered chip back",
                    p + "rollback: chip1 feeder -> chip 0 restored, read back cfg=026d0181 dudx=00000000 "
                        "dvdy=00000000 dudxOfs=64000000 dvdyOfs=00000000 thold=00010410 size=00258320 "
                        "end=0025731f stride=00190019 -> ok (stock scaler)",
                    p + "rollback: rolled back - every filtered chip reads its stock scaler again and every "
                        "other chip what it held; the stock jitter and merge stay",
                    p + f"open: {name} NOT active - rolled back to the stock merge"]
            continue
        if ln.split(" pid=", 1)[-1].split(" ", 1)[-1].startswith(
                ("jitter:", "close:", "step: aafilter: scaler restore")):
            continue                                  # never active: no jitter row, no close
        out.append(ln)
    return CRLF.join(out)


def with_resume_failed(text):
    """a swap-time resume that did not read back (h5AafSwap), logged before the close"""
    out, done = [], False
    for ln in lines(text):
        if not done and " close: " in ln:
            out.append(ln[:ln.index(" close: ") + 1] + "resume: FAILED - the filter stays off for the rest "
                       "of this open")
            done = True
        out.append(ln)
    assert done, "no close line to put the resume before"
    return CRLF.join(out)
