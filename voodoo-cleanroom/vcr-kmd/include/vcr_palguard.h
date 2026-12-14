/*
 * vcr_palguard.h - an 8 bpp palette must not reach the colour table while a
 * Glide program owns the chip (display/vcrdd.c DrvSetPalette, display/
 * vcrdd_escape.c HWCRLSEXCLUSIVE). Win32-free: tests/native/
 * test_vcr_kmd_palguard.c compiles it as is.
 *
 * Why (2026-12-14, the inverted colours on .124 - most likely cause, its code
 * links confirmed, its XP step not yet observed on the card):
 *   - Glide's "DDraw communication hack" (h5 minihwc/win_mode.c setVideoMode)
 *     asks DirectDraw for an 8 bpp display whenever Glide's resolution equals
 *     the SAVED desktop's, so that the mode set at close is a real one. FLEETRES
 *     hands a 4:3 CRT the largest 4:3 mode not above the saved desktop - with a
 *     4:3 desktop that is the desktop's own mode - so with .124's desktop at
 *     1024x768 every Quake III session (and every other Glide title at that
 *     resolution) ran over a 1024x768x8 PDEV - the ring shows
 *     "DirectDraw exclusive 1", "mode 52: 1024x768x8@100", then "SLI/AA on".
 *   - The Glide overlay reads colour-table bank 0, not bypassed (minihwc.c
 *     hwcInitVideoOverlaySurface), and at 15-32 bpp the table is a per-channel
 *     lookup: red through entry[r].red, green through entry[g].green, blue
 *     through entry[b].blue. An 8 bpp PDEV's palette lives in the same bank 0
 *     of chip 0 (VcrDdLoadPalette -> IOCTL_VIDEO_SET_COLOR_REGISTERS -> VcrHwSetClut),
 *     and in SLI the slaves take the master's DAC writes.
 *   - GDI accepts a SetDeviceGammaRamp at 8 bpp without our gamma hook (the
 *     cap is optional when palettized; the ring shows the ramp stored and
 *     re-applied to the next 32 bpp PDEV) - applying it, or any palette
 *     realization during the session, is a DrvSetPalette. With no guard that
 *     palette (3-3-2 cube + 20 system colours) lands in the overlay's bank:
 *     red becomes an 8-step staircase, green a period-32 sawtooth, blue a
 *     period-4 sawtooth - a brown wall 6b4a2b comes out 6d48ff, a near-black
 *     shadow magenta, near-white green (test_vcr_kmd_palguard.c). Engine
 *     screenshots, ddglide's LFB grabs and fbshot all read memory BEFORE the
 *     table, which is why every capture looked right.
 *   - 3dfx's own NT display driver drops exactly this write while Glide holds
 *     the board (GLIDE_EXCLUSION in DrvSetPalette and HWSetPalette).
 *
 * The guard (Diag\PalGuard = 1, read at every IOCTL_VCR_INFO - default OFF
 * until it has run on the card, like every new kernel behaviour of this
 * lane): DrvSetPalette still copies the colours into the PDEV's palette, but
 * writes the hardware only when no Glide program owns the chip; the owner's
 * release, whose RESTORE_MODE mode set loads an identity table, then loads the
 * PDEV's palette again at 8 bpp. With the switch off both paths are the build
 * before it, write for write. The log line about a palette write under a Glide
 * owner is written either way (INFO, once per owner): it is what tells this
 * fault from another at LogLevel 2.
 */
#ifndef VCR_PALGUARD_H
#define VCR_PALGUARD_H

/* May DrvSetPalette write the colour table now? Only an 8 bpp PDEV has a
 * palette at all; with the guard on, not while a Glide program owns the chip. */
static __inline int vcr_pal_may_load(unsigned bpp, unsigned long exclusive_pid, int guard)
{
    if (bpp != 8)
        return 0;
    return !(guard && exclusive_pid);
}

/* After a release whose RESTORE_MODE succeeded (an identity table is in the
 * chip now): load the PDEV's palette again? 8 bpp with the guard on. */
static __inline int vcr_pal_reload_at_release(unsigned bpp, int guard)
{
    return guard && bpp == 8;
}

/* Log a palette write made while a Glide program owns the chip? Once per
 * owner: `logged_for` is the owner the last such line named. */
static __inline int vcr_pal_log_owner_write(unsigned long exclusive_pid, unsigned long logged_for)
{
    return exclusive_pid != 0 && exclusive_pid != logged_for;
}

#endif /* VCR_PALGUARD_H */
