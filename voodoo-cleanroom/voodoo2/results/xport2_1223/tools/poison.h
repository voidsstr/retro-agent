/* SPDX-License-Identifier: MIT */
/* every name the packed-colour code (GLIDE_PACKED_RGB=1) defines in fxglide.h: one use of any
   of them in a compiled line is an error */
#pragma GCC poison RGBA_COMP RGBA_COMP_CLAMP fBiasHi fBiasLo
#pragma GCC poison kPackBiasA kPackBiasR kPackBiasG kPackBiasB
#pragma GCC poison kPackShiftA kPackShiftR kPackShiftG kPackShiftB
#pragma GCC poison kPackMaskA kPackMaskR kPackMaskG kPackMaskB
