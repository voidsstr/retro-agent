/*
 * vcr_3dregs.h - the 3D register block of the Banshee / Voodoo3 / VSA-100
 * (BAR0 + 0x200000), as the display driver's Direct3D HAL uses it.
 *
 * Offsets: offsetof() over the open 3dfx Glide release's SstRegs (h3regs.h),
 * computed, not transcribed. Bit fields: its h3defs.h (SST_*), renamed. Both
 * are the GPL release this stack is built on (voodoo-cleanroom/FORKS.md).
 *
 * Chip field: address bits [13:10] of a 3D register pick the unit - 0 writes
 * the FBI and every TMU at once, 0x800 TMU0 alone. Texture registers are
 * written to TMU0 (TMU1, where there is one, keeps passing its input through).
 */
#ifndef VCR_3DREGS_H
#define VCR_3DREGS_H

#define V3D_BASE                0x200000u
#define V3D_TMU0                0x000800u   /* chip field: TMU0 only */
#define V3D_TMU1                0x001000u   /* chip field: TMU1 only */
/* chip field 0x6 << 10 = V3D_TMU0 | V3D_TMU1: both TMUs, NOT the FBI - where
 * the spec sends the 2PPC exit's nopCMDs (SPEC L2840) and the vendor HAL its
 * per-flush ones (D6DP2.C), and the field vcrdd_3d.c's nopCMD before a
 * compressed texture state already writes (spelled V3D_TMU0 + V3D_TMU1 there) */
#define V3D_TMU01               0x1800

#define V3D_STATUS              0x000
#define V3D_FBZCOLORPATH        0x104
#define V3D_FOGMODE             0x108
#define V3D_ALPHAMODE           0x10c
#define V3D_FBZMODE             0x110
#define V3D_LFBMODE             0x114
#define V3D_CLIPLEFTRIGHT       0x118
#define V3D_CLIPBOTTOMTOP       0x11c
#define V3D_NOPCMD              0x120
#define V3D_FASTFILLCMD         0x124
#define V3D_FOGCOLOR            0x12c
#define V3D_ZACOLOR             0x130
#define V3D_CHROMAKEY           0x134
#define V3D_CHROMARANGE         0x138   /* write-only; at a TMU chip field: texture chroma substitution */
#define V3D_C0                  0x144
#define V3D_C1                  0x148
#define V3D_FOGTABLE            0x160
#define V3D_RENDERMODE          0x1e0   /* VSA-100 only (reserved on Banshee/Voodoo3) */
#define V3D_STENCILMODE         0x1e4   /* VSA-100 only: SST_STENCIL_* (h3defs.h) */
#define V3D_STENCILOP           0x1e8   /* VSA-100 only: SST_STENCIL_*_OP */
#define V3D_COLBUFFERADDR       0x1ec
#define V3D_COLBUFFERSTRIDE     0x1f0
#define V3D_AUXBUFFERADDR       0x1f4
#define V3D_AUXBUFFERSTRIDE     0x1f8
/* VSA-100 only, the multi-chip / extended-combine block (h5 h3regs.h SstRegs:
 * fbiStencilFail 0x1fc, then these - offsetof(), computed against the GPL
 * header, not transcribed) */
#define V3D_CLIPLEFTRIGHT1      0x200   /* the second clip rectangle: acts only with its bit 31 */
#define V3D_CLIPBOTTOMTOP1      0x204   /* (SST_ENRECTCLIP1) or renderMode's guard band (bit 21) */
#define V3D_COMBINEMODE         0x208   /* SST_CM_*: FBI and every TMU */
#define V3D_SLICTRL             0x20c   /* the miniport's; the display driver writes only 0, in the Reset3D reset */
#define V3D_AACTRL              0x210   /* SST_AA_CONTROL_* */
#define V3D_CHIPMASK            0x214   /* bit n: chip n takes what follows */
#define V3D_SSETUPMODE          0x260
#define V3D_SVX                 0x264
#define V3D_SVY                 0x268
#define V3D_SARGB               0x26c   /* packed A R G B, FBI + TMUs (spec register table): sent
                                     * instead of sRed..sAlpha only with Diag\D3DFastSetup
                                     * bit 0 (vcr_vtxplan.h, vcrdd_3d.c vertex_seq) */
#define V3D_SRED                0x270   /* float, 0..255 */
#define V3D_SGREEN              0x274
#define V3D_SBLUE               0x278
#define V3D_SALPHA              0x27c
#define V3D_SVZ                 0x280
#define V3D_SOOWFBI             0x284
#define V3D_SOOW0               0x288
#define V3D_SSOW0               0x28c
#define V3D_STOW0               0x290
#define V3D_SOOW1               0x294
#define V3D_SSOW1               0x298
#define V3D_STOW1               0x29c
#define V3D_SDRAWTRICMD         0x2a0
#define V3D_SBEGINTRICMD        0x2a4
#define V3D_TEXTUREMODE         0x300
#define V3D_TLOD                0x304
#define V3D_TDETAIL             0x308
#define V3D_TEXBASEADDR         0x30c

/* fbzColorPath */
#define CP_RGBSEL_ITER          (0u << 0)
#define CP_RGBSEL_TMU           (1u << 0)
#define CP_RGBSEL_C1            (2u << 0)
#define CP_ASEL_ITER            (0u << 2)
#define CP_ASEL_TMU             (1u << 2)
#define CP_ASEL_C1              (2u << 2)
#define CP_LOCAL_C0             (1u << 4)       /* 0: iterated */
#define CP_ALOCAL_C0            (1u << 5)       /* 0: iterated */
#define CP_CC_ZERO_OTHER        (1u << 8)
#define CP_CC_SUB_CLOCAL        (1u << 9)
#define CP_CC_M(v)              ((unsigned)(v) << 10)
#define   CC_M_ONE              0u              /* with REVERSE: zero */
#define   CC_M_CLOCAL           1u
#define   CC_M_AOTHER           2u
#define   CC_M_ALOCAL           3u
#define   CC_M_ATMU             4u
#define   CC_M_RGBTMU           5u
#define CP_CC_REVERSE           (1u << 13)      /* factor = m, not 1 - m */
#define CP_CC_ADD_CLOCAL        (1u << 14)
#define CP_CC_ADD_ALOCAL        (1u << 15)
#define CP_CC_INVERT            (1u << 16)
#define CP_CCA_ZERO_OTHER       (1u << 17)
#define CP_CCA_SUB_CLOCAL       (1u << 18)
#define CP_CCA_M(v)             ((unsigned)(v) << 19)
#define CP_CCA_REVERSE          (1u << 22)
#define CP_CCA_ADD_CLOCAL       (1u << 23)
#define CP_CCA_ADD_ALOCAL       (1u << 24)
#define CP_CCA_INVERT           (1u << 25)
#define CP_PARMADJUST           (1u << 26)
#define CP_TEXTURE              (1u << 27)

/* fbzMode */
#define FZ_RECTCLIP             (1u << 0)
#define FZ_CHROMAKEY            (1u << 1)
#define FZ_STIPPLE              (1u << 2)       /* never set by the HAL (h3defs.h SST_ENSTIPPLE) */
#define FZ_WBUFFER              (1u << 3)
#define FZ_DEPTH                (1u << 4)
#define FZ_ZFUNC(f)             ((unsigned)(f) << 5)    /* LT=1 EQ=2 GT=4 */
#define FZ_DITHER               (1u << 8)
#define FZ_RGBWRITE             (1u << 9)
#define FZ_ZAWRITE              (1u << 10)
#define FZ_DITHER2X2            (1u << 11)
#define FZ_STIPPLEPATTERN       (1u << 12)      /* never set by the HAL (SST_ENSTIPPLEPATTERN) */
#define FZ_ZBIAS                (1u << 16)
#define FZ_YORIGIN              (1u << 17)
#define FZ_ALPHABUFFER          (1u << 18)

/* alphaMode */
#define AM_ATEST                (1u << 0)
#define AM_AFUNC(f)             ((unsigned)(f) << 1)
#define AM_BLEND                (1u << 4)
#define AM_RGBSRC(f)            ((unsigned)(f) << 8)
#define AM_RGBDST(f)            ((unsigned)(f) << 12)
#define AM_ASRC(f)              ((unsigned)(f) << 16)
#define AM_ADST(f)              ((unsigned)(f) << 20)
#define AM_AREF(r)              ((unsigned)(r) << 24)
#define   BF_ZERO               0u
#define   BF_SRCALPHA           1u
#define   BF_COLOR              2u      /* source factor: DEST colour; dest factor: SRC colour */
#define   BF_DSTALPHA           3u
#define   BF_ONE                4u
#define   BF_INVSRCALPHA        5u
#define   BF_INVCOLOR           6u
#define   BF_INVDSTALPHA        7u
#define   BF_SATURATE           0xfu    /* source factor only */

/* fogMode */
#define FM_ENABLE               (1u << 0)       /* Afog*Cfog + (1-Afog)*Color, Afog from the W table */
#define FM_DITHER               (1u << 6)

/* textureMode (TMU) */
#define TM_PERSPECTIVE          (1u << 0)
#define TM_MINFILTER            (1u << 1)       /* bilinear */
#define TM_MAGFILTER            (1u << 2)
#define TM_CLAMPW               (1u << 3)
#define TM_CLAMPS               (1u << 6)
#define TM_CLAMPT               (1u << 7)
#define TM_FORMAT(f)            ((unsigned)(f) << 8)
#define   TF_RGB565             10u
#define   TF_ARGB1555           11u
#define   TF_ARGB4444           12u
/* VSA-100 only (h5 h3defs.h SST_ARGB8888 = 15 << SST_TFORMAT_SHIFT). 0x12 is
 * Glide's API token GR_TEXFMT_ARGB_8888, which grTexSource translates to 15
 * before it writes textureMode - never the register value */
#define   TF_ARGB8888           15u
/* VSA-100 compressed textures: textureMode bit 31 set, then the format field
 * says which (h5 h3defs.h SST_COMPRESSED_TEXTURES, SST_FXT1/SST_DXT1..5) */
#define TM_COMPRESSED           (1u << 31)
#define   TF_CMP_FXT1           0u
#define   TF_CMP_DXT1           1u
#define   TF_CMP_DXT23          2u      /* DXT2 and DXT3: explicit 4-bit alpha */
#define   TF_CMP_DXT45          3u      /* DXT4 and DXT5: interpolated alpha */
/* the TMU's own combine: local = its texture, other = the TMU upstream's
 * output. REPLACE: local; PASS: other; MULT: other x local; ADD: other + local.
 * (h3defs.h SST_TC_* / SST_TCA_*: zero_other 12/21, mselect 14/23 (1 = clocal),
 * reverse 17/26, add_clocal 18/27) */
#define TM_TC_REPLACE           ((1u << 12) | (1u << 18))
#define TM_TCA_REPLACE          ((1u << 21) | (1u << 27))
#define TM_TC_PASS              0u
#define TM_TCA_PASS             0u
#define TM_TC_MULT              ((1u << 14) | (1u << 17))
#define TM_TCA_MULT             ((1u << 23) | (1u << 26))
#define TM_TC_ADD               (1u << 18)
#define TM_TCA_ADD              (1u << 27)

/* tLOD */
#define TL_LODMIN(l)            ((unsigned)(l) << 2)        /* 4.2 fixed, lod 0 = 256 texels */
#define TL_LODMAX(l)            ((unsigned)(l) << 8)
#define TL_S_IS_WIDER           (1u << 20)
#define TL_ASPECT(a)            ((unsigned)(a) << 21)       /* log2 of the aspect ratio */
#define TL_TBIG                 (1u << 30)  /* VSA-100: LODs count from 2048 (h5 SST_TBIG) */

/* sSetupMode */
#define SM_RGB                  (1u << 0)
#define SM_A                    (1u << 1)
#define SM_Z                    (1u << 2)
#define SM_WFBI                 (1u << 3)
#define SM_W0                   (1u << 4)
#define SM_ST0                  (1u << 5)
#define SM_W1                   (1u << 6)
#define SM_ST1                  (1u << 7)
#define SM_FAN                  (1u << 16)
#define SM_CULL                 (1u << 17)
#define SM_CULL_NEGATIVE        (1u << 18)
#define SM_NO_PINGPONG          (1u << 19)

/* renderMode (VSA-100, h5 h3defs.h SST_RM_*): the 3D pixel depth and the
 * per-channel WRITE ENABLES - left 0 (or at a Glide session's 32 bpp) the
 * chip draws nothing, or the wrong format */
#define RM_16BPP                0u
#define RM_32BPP                2u
#define RM_RGBA_WRITE           (0xfu << 17)
/* clear in every renderMode the HAL writes (vcr_rtfmt.h vcr_rt_rendermode
 * writes the register whole): Glide's default guard band, the dither rotation */
#define RM_GUARDBAND            (1u << 21)      /* SST_RM_ENGUARDBAND */
#define RM_DITHER_ROTATION      (1u << 25)      /* SST_RM_DITHER_ROTATION */

/* stencilMode (VSA-100, h5 h3defs.h SST_STENCIL_*): the HAL writes 0 only */
#define STM_WMASK               (0xffu << 16)   /* SST_STENCIL_WMASK */
#define STM_ENABLE              (1u << 24)      /* SST_STENCIL_ENABLE */

/* colBufferStride / auxBufferStride: bit 15 clear = linear, stride in bytes */
#define BS_LINEAR_STRIDE(b)     ((unsigned)(b) & 0x3fffu)

#endif /* VCR_3DREGS_H */
