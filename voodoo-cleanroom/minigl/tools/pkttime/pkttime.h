/* SPDX-License-Identifier: MIT */
/*
 * pkttime.h - the batch recording pktrec.c writes and pkttime.c replays (plan section 3.3,
 * WP8/WP12: time step C's emitter bodies without Glide or a chip). Part of mglx
 * (voodoo-cleanroom/minigl), MIT licence: see ../../README.md.
 *
 * A recording is a 64-byte head, then records, each a 4-byte tag and its body:
 *   'X'  PktRecXf, then sizeof(MglXf) bytes: the context's transform block (c->xf), written
 *        before the first batch and again whenever it differs (mgl_fold's xf_serial, and the
 *        texture scales and TMU map, which move without it)
 *   'B'  PktRecBatch, then n MglSlot: one mgl_emit_pkt call - its arguments, the context
 *        fields step C reads, Glide's layout as the transport showed it, and what the call
 *        returned and counted (so a replay can prove it ran the same work)
 *   'E'  PktRecEnd: the last record; a file without one was cut short and is refused
 * All values are little-endian 32-bit words; the slots and the transform are the structures
 * of mgl.h as mingw lays them out (the head records their sizes and pkttime refuses others).
 */
#ifndef PKTTIME_H
#define PKTTIME_H

#define PKTREC_MAGIC0 0x584c474du     /* "MGLX" */
#define PKTREC_MAGIC1 0x31544b50u     /* "PKT1" */
#define PKTREC_TAG_X  0x58u
#define PKTREC_TAG_B  0x42u
#define PKTREC_TAG_E  0x45u

typedef struct PktRecHead {
    FxU32 magic[2];
    FxU32 version;              /* 1 */
    FxU32 head_bytes;           /* 64 */
    FxU32 slot_bytes;           /* sizeof(MglSlot): 48 */
    FxU32 xf_bytes;             /* sizeof(MglXf): 132 */
    FxU32 batch_bytes;          /* sizeof(PktRecBatch) */
    FxU32 frame_lo, frame_hi;   /* the frames recorded: lo <= frame <= hi, as MGLX_PKTREC_FRAMES
                                   gave them (its first and last bounds) */
    char  mglx[28];             /* the recorder's MGLX_GIT, NUL-terminated */
} PktRecHead;

typedef struct PktRecXf {
    FxU32 xf_serial;
} PktRecXf;

typedef struct PktRecBatch {
    FxU32 frame;                /* mgl_stats.frames + 1: the frame being drawn */
    FxU32 prim, n;              /* mgl_emit_pkt's arguments (n slots follow) */
    FxU32 shade_model, enables, cull_face, front_face;  /* c->gl */
    FxU32 em_cull, origin, odd; /* c->em.cull, c->wg.origin, c->vx.odd */
    FxU32 pmask, hdr;           /* *paramMask, *cullStripHdr */
    FxI32 vbytes;               /* *vertexBytes */
    FxU32 xf_serial;            /* c->xf_serial */
    FxI32 ret;                  /* what mgl_emit_pkt returned */
    FxU32 pkts, verts, refused, culled;  /* mgl_stats deltas over the call */
} PktRecBatch;

typedef struct PktRecEnd {
    FxU32 batches, xfs;         /* records written */
    FxU32 skipped;              /* calls in the frame window not written (a full disk) */
} PktRecEnd;

#endif
