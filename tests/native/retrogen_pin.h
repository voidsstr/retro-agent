/* retrogen.h - [retro3dfx 0.1.94] the DATA GENERATION of a buffer object
 * (gl_buffer_object.RetroGen, main/mtypes.h). Pure C: no GL headers, no Mesa
 * types - the host tests (retro-agent tests/native/test_icd_tnlreuse.c)
 * compile this file as it is.
 *
 * RETROGL_TNL_REUSE (tnl/t_reuse.h) hands a draw the transformed positions of
 * the draw before it when both read the same vertices the same way, and it
 * names "the same vertices" without copying them: the buffer object, the
 * array's place in it, and this number. main/bufferobj.c gives an object a
 * fresh generation when it is created and at every path that can change its
 * bytes - glBufferData, glBufferSubData, glMapBuffer and glUnmapBuffer (a
 * mapped buffer is never keyed). So two draws with the same generation read
 * the same bytes.
 *
 * ONE counter for every object, so an object created at the address of a
 * deleted one can never take a generation the old one had; 64 bits, so it
 * cannot wrap (2^64 writes); and never 0, which no object carries.
 *
 * It lives in main/, not tnl/: core Mesa does not include the tnl module.
 */
#ifndef RETROGEN_H
#define RETROGEN_H

/* the next generation from *counter: never 0, never one handed out before */
static __inline unsigned long long
retro_gen_next(unsigned long long *counter)
{
   if (++*counter == 0)
      ++*counter;
   return *counter;
}

#endif /* RETROGEN_H */
