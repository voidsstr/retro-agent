/*
** h5tlsfast.h - [retro3dfx TLSFAST] whether GR_DCL_GC may read Glide's
** thread-local GC pointer straight out of the thread's TEB.
**
** Pure C with no Glide types, so the retro-agent repo's
** tests/native/test_h5_tlsfast.c compiles THIS file.
**
** Every Glide entry point starts with GR_DCL_GC, which fetches the current
** context through getThreadValueFast() (fxglide.h). For the mingw build that
** was TlsGetValue(_GlideRoot.tlsIndex): a call through kernel32's import
** table on every API entry, and twice per triangle on the C triangle path
** (grDrawTriangle, then internal_trisetup). On the V5 6000 in RtCW at
** 1024x768x16, 74 of 2,156 profile samples (3.4 % of the frame) were
** TlsGetValue (retro-agent vcr-kmd/evidence/perf_1219/cull).
**
** On Windows NT (2000, XP) TlsGetValue for an index below 64 returns
** TEB->TlsSlots[index], the inline array at TEB + 0xE10, and FS holds the
** TEB's base, so the same value is one load: fs:[0xE10 + 4 * index]. That
** is _GlideRoot.tlsOffset (gthread.c, WNT_TLS_INDEX_TO_OFFSET), and the asm
** triangle setup (xdrawtri.asm, xdraw3.asm) has always read it that way.
** Slots 64 and up live behind TEB->TlsExpansionSlots, and Windows 9x lays
** its thread data out differently, so those keep TlsGetValue.
**
** The rule, decided once in initThreadStorage() after the index is
** allocated: the direct read is used only when
**   - FX_GLIDE_TLSFAST is not "0" (the kill switch: "0" restores
**     TlsGetValue everywhere, exactly the old code),
**   - the OS is not Windows 9x, and
**   - the index is below H5TLS_SLOTS_INLINE (TLS_OUT_OF_INDEXES, 0xFFFFFFFF,
**     is not, so a failed TlsAlloc never takes it).
** Anything else - including the state before initThreadStorage() has run,
** and after freeThreadStorage() - reads through TlsGetValue.
*/
#ifndef H5TLSFAST_H
#define H5TLSFAST_H

/* TLS_MINIMUM_AVAILABLE: the inline TlsSlots of an NT TEB */
#define H5TLS_SLOTS_INLINE    64UL
/* offsetof(TEB, TlsSlots) on 32-bit NT; gthread.c's WNT_TEB_TLS_OFFSET */
#define H5TLS_NT_SLOTS_OFFSET 0xE10UL

/* 1: GR_DCL_GC reads fs:[H5TLS_NT_SLOTS_OFFSET + 4 * index]; 0: TlsGetValue */
static __inline int
h5tls_fast_ok(unsigned long index, int osWin9x, const char *env)
{
  if (env && env[0] == '0' && env[1] == '\0') return 0;  /* FX_GLIDE_TLSFAST=0 */
  if (osWin9x) return 0;
  return index < H5TLS_SLOTS_INLINE;
}

/* the byte offset of TlsSlots[index] from the TEB's base (index < 64) */
static __inline unsigned long
h5tls_nt_slot_offset(unsigned long index)
{
  return H5TLS_NT_SLOTS_OFFSET + 4UL * index;
}

#endif /* H5TLSFAST_H */
