/* SPDX-License-Identifier: MIT */
/*
 * mgl_transport.h - mglx's declaration of the private FIFO transport, ABI 1 (plan section
 * 9.1), and of the packet 3 header fields step C writes (WP0; used by WP8's emit_pkt.c).
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * The fork's half (fxV2XGetTransport) is GPL and lives in the fork (WP8). This file is our
 * own declaration of the same layout. mglx never links that function: it looks it up with
 * GetProcAddress(GetModuleHandleA("glide2x.dll"), MGL_TRANSPORT_EXPORT) after every
 * grSstWinOpen, and uses step B when the lookup or the call returns NULL. A static import
 * would stop mglx loading on 3dfx's stock glide2x, so none is declared here.
 *
 * The packet 3 values come from the Voodoo 2 spec (section 11.3, and 5.69 for the sSetupMode
 * bits). tests/python/test_minigl_build.py checks them against the fork's cvgdefs.h;
 * test_minigl_packet.c (WP8) checks the emitters against them.
 */
#ifndef MGL_TRANSPORT_H
#define MGL_TRANSPORT_H

#include "mgl_glide.h"

#define FXV2X_ABI 1
#define MGL_TRANSPORT_EXPORT "_fxV2XGetTransport@4"

/* 44 bytes on i686. Every pointer stays valid from grSstWinOpen to grSstWinClose only. */
typedef struct FxV2XTransport {
    FxU32   abi;                  /* FXV2X_ABI */
    FxU32   size;                 /* sizeof(FxV2XTransport) */
    FxU32 **fifoPtr;              /* the next FIFO dword to write */
    FxI32  *fifoRoom;             /* bytes left before makeRoom is needed */
    const FxU32 *cullStripHdr;    /* sMode<<22 | paramMask | 3: cull, sign and ping-pong as
                                     Glide set them */
    const FxU32 *paramMask;       /* header bits 21:10, plus the packed-colour bit 28 */
    const FxI32 *vertexBytes;     /* bytes per vertex in a packet: (2 + parameters) * 4 */
    const FxU32 *stateSerial;     /* changes whenever Glide rebuilds the layout or the header */
    FxU32   flags;                /* FXV2X_FLAG_* */
    void (MGL_GRAPI *makeRoom)(FxI32 bytes);   /* make fifoRoom >= bytes; may wrap the FIFO,
                                                  so re-read *fifoPtr after it */
    void (MGL_GRAPI *forget)(void);            /* drop Glide's vertex continuation */
} FxV2XTransport;

/* 44 bytes in the DLL (32-bit pointers); a 64-bit host build of a pure module is larger */
_Static_assert(sizeof(void *) != 4 || sizeof(FxV2XTransport) == 44,
               "FxV2XTransport is 44 bytes on Win32 (ABI 1, plan section 9.1)");

/* flags bit 0: Glide's vertex continuation (V2TC) is built in and live. Then forget() must
 * be called before the next public grDraw* call after mglx has written packets. */
#define FXV2X_FLAG_V2TC (1u << 0)

/* the export: NULL unless abiWanted is 1 and a window is open. It is also NULL when the
 * init code left the CMDFIFO without hole counting in memory - SSTV2_CMDFIFO_NOHOLES or
 * SSTV2_CMDFIFO_DIRECT set (fork 9d82302: the header-last order needs hole counting) - and
 * when FX_V2_CMD_TRANSPORT is 0 */
typedef const FxV2XTransport *(MGL_GRAPI *MglGetTransportFn)(FxU32 abiWanted);

/* ---- packet 3 (triangle) headers ----------------------------------------------------------
 * A packet is 1 + k * N dwords: the header, then k vertices of N = *vertexBytes / 4 dwords.
 * The header goes LAST: the chip's hole counter releases the packet only when every dword
 * up to the header's end is written (spec 11.3.1.2), which is why a packet with any vertex
 * word written can never be taken back (plan section 9.1). */
#define MGL_PKT3_TYPE          3u                       /* bits 2:0: packet type 3 */
#define MGL_PKT3_CMD_SHIFT     3                        /* bits 5:3: the command */
#define MGL_PKT3_BDDBDD        (0u << MGL_PKT3_CMD_SHIFT) /* independent triangles */
#define MGL_PKT3_BDDDDD        (1u << MGL_PKT3_CMD_SHIFT) /* start a strip or a fan */
#define MGL_PKT3_DDDDDD        (2u << MGL_PKT3_CMD_SHIFT) /* continue it */
#define MGL_PKT3_NVERT_SHIFT   6                        /* bits 9:6: vertices in the packet */
#define MGL_PKT3_NVERT_MAX     15
#define MGL_PKT3_PMASK_SHIFT   10                       /* bits 21:10: parameter mask */
#define MGL_PKT3_SMODE_SHIFT   22                       /* bits 27:22: sSetupMode bits 21:16 */
#define MGL_PKT3_FAN           (1u << 22)               /* sSetupMode 16: fan, not strip */
#define MGL_PKT3_CULL          (1u << 23)               /* sSetupMode 17: culling on */
#define MGL_PKT3_CULL_NEG      (1u << 24)               /* sSetupMode 18: cull sign; an odd
                                                           strip restart flips it */
#define MGL_PKT3_NOPINGPONG    (1u << 25)               /* sSetupMode 19: no ping-pong
                                                           (independent triangles) */
#define MGL_PKT3_PACKEDCOLOR   (1u << 28)               /* colour as one ARGB dword */

/* the parameter bits (sSetupMode 7:0) as they sit in a header */
#define MGL_PKT3_P_RGB  (1u << (MGL_PKT3_PMASK_SHIFT + 0))
#define MGL_PKT3_P_A    (1u << (MGL_PKT3_PMASK_SHIFT + 1))
#define MGL_PKT3_P_Z    (1u << (MGL_PKT3_PMASK_SHIFT + 2))
#define MGL_PKT3_P_WFBI (1u << (MGL_PKT3_PMASK_SHIFT + 3))
#define MGL_PKT3_P_W0   (1u << (MGL_PKT3_PMASK_SHIFT + 4))
#define MGL_PKT3_P_ST0  (1u << (MGL_PKT3_PMASK_SHIFT + 5))
#define MGL_PKT3_P_W1   (1u << (MGL_PKT3_PMASK_SHIFT + 6))
#define MGL_PKT3_P_ST1  (1u << (MGL_PKT3_PMASK_SHIFT + 7))

/* The three header forms of plan section 9.1, in one place. hdr is *tp->cullStripHdr, k the
 * vertices in this packet (1..15; a multiple of 3 for independent triangles). */
static inline FxU32 mgl_pkt3_hdr_start(FxU32 hdr, unsigned k, int fan, int odd)
{
    FxU32 h = hdr | ((FxU32)k << MGL_PKT3_NVERT_SHIFT) | MGL_PKT3_BDDDDD;
    if (fan)
        h |= MGL_PKT3_FAN;
    if (odd)
        h ^= MGL_PKT3_CULL_NEG;   /* keeps the winding, and so the cull sign, of the strip */
    return h;
}

static inline FxU32 mgl_pkt3_hdr_cont(FxU32 hdr, unsigned k, int fan)
{
    return hdr | (fan ? MGL_PKT3_FAN : 0u) | ((FxU32)k << MGL_PKT3_NVERT_SHIFT)
               | MGL_PKT3_DDDDDD;
}

static inline FxU32 mgl_pkt3_hdr_tris(FxU32 hdr, unsigned k)
{
    return hdr | MGL_PKT3_NOPINGPONG | ((FxU32)k << MGL_PKT3_NVERT_SHIFT) | MGL_PKT3_BDDBDD;
}

#endif /* MGL_TRANSPORT_H */
