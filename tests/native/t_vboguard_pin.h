/* t_vboguard.h - [retro3dfx 0.1.95] the vertex-buffer guard and RETROGL_VBO,
 * the decisions only. Pure C: no GL headers - the host tests (retro-agent
 * tests/native/test_icd_vboguard.c) compile this file as it is.
 *
 * THE DEFECT. DOOM 3 1.3's ARB interaction path (neo/renderer/draw_arb.cpp,
 * RB_ARB_DrawInteraction) binds the light's lighting cache - 12 bytes a
 * vertex - as GL_ARRAY_BUFFER for its bump pass, and then sets the diffuse
 * pass's vertex-COLOUR pointer with that buffer still bound:
 *
 *    idDrawVert *ac = (idDrawVert *)vertexCache.Position(tri->ambientCache);
 *    ...
 *    qglTexCoordPointer(3, GL_FLOAT, sizeof(lightingCache_t),
 *       ((lightingCache_t *)vertexCache.Position(tri->lightingCache))->...);
 *    ...
 *    qglColorPointer(4, GL_UNSIGNED_BYTE, sizeof(idDrawVert), (void *)&ac->color);
 *
 * With vertex buffers, Position() binds the buffer and returns an OFFSET, so
 * &ac->color - the colour's offset in the surface's AMBIENT cache (60-byte
 * idDrawVert, colour at +56) - is taken as an offset into the LIGHTING cache.
 * A card reads some other bytes as colours. Mesa reads the buffer's store in
 * system memory, past its end: on .124 (2026-12-17, retro-agent voodoo-
 * cleanroom/vcr-kmd/evidence/perf_1217/d3sky) DOOM 3 died in this ICD at two
 * outdoor viewpoints - terrain blends by vertex colour - once in the
 * compaction's gather (t_array_api.c TNLC_GATHER) and once in Mesa's array
 * import (math/m_trans_tmp.h, _trans_4_GLubyte_4f_raw). In-range or not, the
 * colours are wrong: that pass reads light vectors as colours.
 *
 * THE GUARD (every process, always on). GL leaves a draw that reads past a
 * buffer undefined; the driver must not take the process down with it. Before
 * a draw reads its vertices [0, hi], every enabled conventional array in a
 * buffer object is checked against the buffer's size NOW (tnlv_check). Mesa's
 * own bound (main/varray.c update_array, _MaxElement) cannot be used: it is
 * computed when the pointer is set - a later glBufferData resizes the store -
 * as (size - offset) / stride into a GLuint, which wraps to about 4 billion
 * "valid" vertices when the offset is already past the end (tnlv_mesa_max
 * below: DOOM 3 does exactly that when the ambient cache was a per-frame one,
 * at a large offset in its shared buffer, and the offset lands in a small
 * lighting cache), and it is only consulted with Const.CheckArrayBounds,
 * which is off outside the X server:
 *   TNLV_OK      in range, or in client memory (the application's pointer);
 *   TNLV_CURRENT any array but the position runs past its buffer: for this
 *                draw it reads its current value (glColor & co, what a
 *                disabled array reads: array_cache/ac_context.c
 *                _ac_fallbacks_init), and is put back after the draw;
 *   TNLV_DROP    the POSITION array runs past its buffer: the draw is
 *                dropped (there is no current position to draw).
 * Counted; the first of each kind is named in C:\retrogl.log (fx: fxapi.c).
 * The arithmetic is 64-bit: hi x stride passes 2^32 for a 4M-vertex range of
 * 1 KB vertices.
 *
 * RETROGL_VBO (the switch). The guard keeps DOOM 3 alive with vertex buffers,
 * but its vertex colours stay wrong. Without GL_ARB_vertex_buffer_object
 * DOOM 3 keeps its vertex cache in its own memory and Position() returns a
 * real POINTER - &ac->color is then the ambient cache's own colour, the
 * colours the art has. A software T&L gains nothing from a vertex buffer: its
 * "store" is system memory too, filled by a copy.
 *   unset / "doom3" = advertised, except to the processes RETROGL_EMULATE
 *                     names (fxdoom3.h fxem_scope: by default an image called
 *                     doom3*.exe) - the default;
 *   "1" / "on"      = advertised to every process (0.1.94);
 *   "0" / "off"     = advertised to none.
 * (yes/true and no/false are 1 and 0.) Each word matches in either case with
 * blanks around it ignored; an empty value is unset; any other value means
 * the default, and the log says so.
 * Read ONCE at the first board open with the other switches (fx: fxsetup.c
 * fxDoom3ReadSwitches), before the extension string is built (fxdd.c).
 */
#ifndef T_VBOGUARD_H
#define T_VBOGUARD_H

/* what a draw does with one array (tnlv_check) */
#define TNLV_OK      0
#define TNLV_CURRENT 1
#define TNLV_DROP    2

/* RETROGL_VBO */
#define TNLV_VBO_OFF   0
#define TNLV_VBO_DOOM3 1
#define TNLV_VBO_ON    2

typedef unsigned long long tnlv_u64;

/* Bytes of one component of a vertex array of GL type `type` (the GL enum's
 * value); 0 = not an array type. GL_DOUBLE counts: glVertexPointer and
 * glTexCoordPointer take it, and Mesa's _mesa_sizeof_type (main/image.c)
 * does not know it - a guard built on that would drop every valid double
 * position array in a buffer object. 0x9999 is Mesa's own GL_BOOLEAN, the type
 * glEdgeFlagPointer stores (main/varray.c): one GLboolean, a byte - without it
 * every edge-flag array in a buffer object read its current value (review). */
static __inline unsigned int
tnlv_type_size(unsigned int type)
{
   switch (type) {
   case 0x1400u: case 0x1401u: return 1;   /* GL_BYTE, GL_UNSIGNED_BYTE */
   case 0x1402u: case 0x1403u: return 2;   /* GL_SHORT, GL_UNSIGNED_SHORT */
   case 0x1404u: case 0x1405u: return 4;   /* GL_INT, GL_UNSIGNED_INT */
   case 0x1406u: return 4;                 /* GL_FLOAT */
   case 0x140Au: return 8;                 /* GL_DOUBLE */
   case 0x140Bu: return 2;                 /* GL_HALF_FLOAT_ARB */
   case 0x9999u: return 1;                 /* Mesa's GL_BOOLEAN (edge flags) */
   default: return 0;
   }
}

/* Bytes an array's vertices [0, hi] need from the start of its buffer:
 * offset + hi x stride + one element. */
static __inline tnlv_u64
tnlv_need(tnlv_u64 offset, unsigned int hi, unsigned int strideB, unsigned int esz)
{
   return offset + (tnlv_u64) hi * strideB + esz;
}

/* What a draw reading vertices [0, hi] does with one ENABLED array.
 * name = its buffer object (0 = client memory: never checked); has_data = the
 * buffer has a store (glBufferData ran); size = the store's bytes; offset =
 * the array pointer, an offset into the buffer; strideB = bytes between
 * vertices; esz = one element's bytes (components x type size; 0 = a type
 * that cannot be sized: treated as past the end); position = the array is
 * the vertex position. */
static __inline int
tnlv_check(unsigned int name, int has_data, tnlv_u64 size, tnlv_u64 offset,
           unsigned int hi, unsigned int strideB, unsigned int esz, int position)
{
   if (!name)
      return TNLV_OK;
   if (has_data && esz && tnlv_need(offset, hi, strideB, esz) <= size)
      return TNLV_OK;
   return position ? TNLV_DROP : TNLV_CURRENT;
}

/* Mesa 6.2's own bound, main/varray.c update_array - for the tests only, to
 * show what it gets wrong: the count of elements "inside" the buffer, as a
 * GLuint (_MaxElement). An offset past the end makes the quotient negative,
 * and the assignment makes it about 4 billion. */
static __inline unsigned int
tnlv_mesa_max(long size, long offset, long strideB)
{
   return (unsigned int) ((size - offset) / strideB);
}

/* the word matcher: either case, blanks around it ignored */
static __inline int
tnlv_word(const char *e, const char *w)
{
   const char *end;

   while (*e == ' ' || *e == '\t')
      e++;
   for (end = e; *end; end++)
      ;
   while (end > e && (end[-1] == ' ' || end[-1] == '\t'))
      end--;
   for (; *w; w++, e++) {
      char c;
      if (e == end)
         return 0;
      c = *e;
      if (c >= 'A' && c <= 'Z')
         c = (char) (c - 'A' + 'a');
      if (c != *w)
         return 0;
   }
   return e == end;
}

/* RETROGL_VBO (NULL = unset) -> TNLV_VBO_*; *known = 0 for a value that is
 * none of the words (that value means the default, TNLV_VBO_DOOM3). "all" and
 * "none" are RETROGL_EMULATE's words for every process and no process. */
static __inline int
tnlv_vbo_mode(const char *e, int *known)
{
   int mode = TNLV_VBO_DOOM3, k = 1;

   if (!e || tnlv_word(e, "") || tnlv_word(e, "doom3"))
      mode = TNLV_VBO_DOOM3;
   else if (tnlv_word(e, "1") || tnlv_word(e, "on") || tnlv_word(e, "yes")
            || tnlv_word(e, "true") || tnlv_word(e, "all"))
      mode = TNLV_VBO_ON;
   else if (tnlv_word(e, "0") || tnlv_word(e, "off") || tnlv_word(e, "no")
            || tnlv_word(e, "false") || tnlv_word(e, "none"))
      mode = TNLV_VBO_OFF;
   else
      k = 0;
   if (known)
      *known = k;
   return mode;
}

/* Whether this process is offered GL_ARB_vertex_buffer_object: in_scope =
 * the process is in RETROGL_EMULATE's scope (fxdoom3.h fxem_scope). */
static __inline int
tnlv_vbo_advertised(int mode, int in_scope)
{
   if (mode == TNLV_VBO_ON)
      return 1;
   if (mode == TNLV_VBO_OFF)
      return 0;
   return !in_scope;
}

/* the guard's process totals - draws: [0] an array read its current value,
 * [1] dropped - and the driver's first-event hook (tnl/t_array_api.c) */
extern unsigned long long tnl_vboguard_n[2];
extern void (*tnl_vboguard_note)(int what, unsigned int array, unsigned int hi,
                                 unsigned long long need, unsigned long long size,
                                 unsigned int name, int has_data);

#endif /* T_VBOGUARD_H */
