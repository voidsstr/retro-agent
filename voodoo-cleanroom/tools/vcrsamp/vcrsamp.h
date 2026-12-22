/* vcrsamp.h - the pure logic of vcrsamp.exe, a cross-process sampling
 * profiler for Windows XP (voodoo-cleanroom/tools/vcrsamp/, clean-room lane,
 * 2026-12-21). See README.md beside this file.
 *
 * WHY: the ICD's in-process sampler (fxprof.c, RETROGL_PROF and
 * RETROGL_PROF_STACK) sees only titles that load our ICD. UT99, Unreal Gold
 * and Deus Ex render through Glide (our g2on3 glide2x over our h5 glide3x),
 * System Shock 2 through ddglide, and the D3D titles through the vcr-kmd HAL:
 * none of them has a profiler. vcrsamp samples another process's busiest
 * thread from outside and writes the same files fxprof does, so
 * scripts/benchmarks/icdprof.py reads them unchanged.
 *
 * This header holds everything that is not a Win32 call - command-line
 * splitting and option parsing, the busiest-thread choice from CPU-time
 * deltas, the EBP-chain walk over a copy of the target's stack, the address
 * histogram, the module list, frame bucketing and the profile / .stk writers
 * into a memory buffer - so tests/native/test_vcrsamp.c and
 * tests/python/test_vcrsamp_format.py test the code the exe runs. It uses no C
 * library function: vcrsamp.exe is built with no C runtime (it imports only
 * KERNEL32, PSAPI and WINMM).
 *
 * Every function is static inline so a test can include the header alone.
 */
#ifndef VCRSAMP_H
#define VCRSAMP_H

#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

#define VS_FN static inline

#define VS_VERSION        "1"
#define VS_HZ_MAX         1000u
#define VS_SECS_MAX       3600u
#define VS_WAIT_MAX       86400u
#define VS_NTH_MAX        1000u
#define VS_CHAIN_MAX      32u
#define VS_RAW_MAX        64u
#define VS_SNAP_MIN       64u
#define VS_SNAP_MAX       65536u
#define VS_PICK_MS_MIN    50u
#define VS_PICK_MS_MAX    60000u
#define VS_BUCKET_MS_MAX  60000u
#define VS_FRAMES_MAX     262144u      /* fxprof.c's PROF_STK_FRAMES */
#define VS_STACK_SPAN_MAX 0x4000000u   /* fxprof.c: a stack over 64 MB is not one */
#define VS_HIST_LOG2      18u          /* 262144 slots (fxprof: 65536) */
#define VS_HIST_PROBES    64u          /* fxprof.c's PROF_PROBES */
#define VS_STK_BYTES_MAX  (64u << 20)  /* stack records kept in memory, at most */
#define VS_PATH_MAX       260

/* ---- strings (no C library) -------------------------------------------- */

VS_FN size_t vs_strlen(const char *s)
{
   size_t n = 0;
   while (s[n])
      n++;
   return n;
}

VS_FN int vs_lower(int c)
{
   return (c >= 'A' && c <= 'Z') ? c + ('a' - 'A') : c;
}

VS_FN int vs_streq(const char *a, const char *b)
{
   while (*a && *a == *b) {
      a++;
      b++;
   }
   return *a == *b;
}

VS_FN int vs_streqi(const char *a, const char *b)
{
   while (*a && *b) {
      if (vs_lower((unsigned char) *a) != vs_lower((unsigned char) *b))
         return 0;
      a++;
      b++;
   }
   return *a == *b;
}

/* the part after the last \ / or : */
VS_FN const char *vs_basename(const char *p)
{
   const char *b = p;
   for (; *p; p++)
      if (*p == '\\' || *p == '/' || *p == ':')
         b = p + 1;
   return b;
}

/* Does a process image name (Toolhelp32's szExeFile: the file name on XP, a
 * path on some systems) name the program asked for? Case-insensitive, on
 * basenames, because Windows file names are; "UnrealTournament" without an
 * extension also matches "UnrealTournament.exe". */
VS_FN int vs_name_matches(const char *image, const char *want)
{
   const char *a = vs_basename(image), *b = vs_basename(want), *d;
   size_t i, lb;
   if (!*b)
      return 0;
   if (vs_streqi(a, b))
      return 1;
   for (d = b; *d && *d != '.'; d++)
      ;
   if (*d)
      return 0;                     /* an extension was given and it differs */
   lb = vs_strlen(b);
   for (i = 0; i < lb; i++)
      if (!a[i] || vs_lower((unsigned char) a[i]) != vs_lower((unsigned char) b[i]))
         return 0;
   return vs_streqi(a + lb, ".exe");
}

VS_FN int vs_all_digits(const char *s)
{
   if (!*s)
      return 0;
   for (; *s; s++)
      if (*s < '0' || *s > '9')
         return 0;
   return 1;
}

/* strict: decimal digits, or 0x and hex digits; no sign, no space, no
 * overflow. -> 1 and *out, or 0 */
VS_FN int vs_parse_u32(const char *s, uint32_t *out)
{
   uint64_t v = 0;
   unsigned base = 10, nd = 0;
   if (!s || !*s)
      return 0;
   if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) {
      base = 16;
      s += 2;
   }
   for (; *s; s++) {
      int c = vs_lower((unsigned char) *s), d;
      if (c >= '0' && c <= '9')
         d = c - '0';
      else if (base == 16 && c >= 'a' && c <= 'f')
         d = c - 'a' + 10;
      else
         return 0;
      v = v * base + (unsigned) d;
      if (v > 0xFFFFFFFFu)
         return 0;
      nd++;
   }
   if (!nd)
      return 0;
   *out = (uint32_t) v;
   return 1;
}

/* ---- output buffer and a printf subset ---------------------------------- */

typedef struct {
   char *p;
   size_t len, cap;
   int overflow;                 /* something did not fit: the text is cut */
} vs_buf;

VS_FN void vs_buf_init(vs_buf *b, char *mem, size_t cap)
{
   b->p = mem;
   b->len = 0;
   b->cap = cap;
   b->overflow = 0;
   if (cap)
      mem[0] = '\0';
}

VS_FN void vs_putc(vs_buf *b, char c)
{
   if (b->len + 1 < b->cap) {
      b->p[b->len++] = c;
      b->p[b->len] = '\0';
   } else {
      b->overflow = 1;
   }
}

VS_FN void vs_puts(vs_buf *b, const char *s)
{
   while (*s)
      vs_putc(b, *s++);
}

VS_FN void vs_put_u32(vs_buf *b, uint32_t v)
{
   char t[10];
   int n = 0;
   do {
      t[n++] = (char) ('0' + v % 10u);
      v /= 10u;
   } while (v);
   while (n)
      vs_putc(b, t[--n]);
}

VS_FN void vs_put_u64(vs_buf *b, uint64_t v)
{
   char t[20];
   int n = 0;
   if (v <= 0xFFFFFFFFu) {
      vs_put_u32(b, (uint32_t) v);
      return;
   }
   do {
      t[n++] = (char) ('0' + (unsigned) (v % 10u));
      v /= 10u;
   } while (v);
   while (n)
      vs_putc(b, t[--n]);
}

VS_FN void vs_put_hex8(vs_buf *b, uint32_t v)
{
   int i;
   for (i = 28; i >= 0; i -= 4)
      vs_putc(b, "0123456789abcdef"[(v >> i) & 15u]);
}

VS_FN void vs_put_hex(vs_buf *b, uint32_t v)
{
   int i = 28;
   while (i > 0 && !((v >> i) & 15u))
      i -= 4;
   for (; i >= 0; i -= 4)
      vs_putc(b, "0123456789abcdef"[(v >> i) & 15u]);
}

/* a header value: one token, so spaces, '=' and control characters become _ */
VS_FN void vs_put_word(vs_buf *b, const char *s)
{
   if (!s || !*s) {
      vs_putc(b, '-');
      return;
   }
   for (; *s; s++)
      vs_putc(b, (*s <= ' ' || *s == '=') ? '_' : *s);
}

/* a path at the end of a line: spaces stay, a line break cannot */
VS_FN void vs_put_path(vs_buf *b, const char *s)
{
   if (!s || !*s) {
      vs_putc(b, '?');
      return;
   }
   for (; *s; s++)
      vs_putc(b, (*s == '\r' || *s == '\n') ? '?' : *s);
}

/* %s %d %u %x %08x, %U for a uint64_t, %% */
VS_FN void vs_vfmt(vs_buf *b, const char *f, va_list ap)
{
   while (*f) {
      if (*f != '%') {
         vs_putc(b, *f++);
         continue;
      }
      f++;
      if (*f == 's') {
         const char *s = va_arg(ap, const char *);
         vs_puts(b, s ? s : "(null)");
         f++;
      } else if (*f == 'u') {
         vs_put_u32(b, va_arg(ap, unsigned));
         f++;
      } else if (*f == 'd') {
         int v = va_arg(ap, int);
         if (v < 0) {
            vs_putc(b, '-');
            vs_put_u32(b, 0u - (unsigned) v);
         } else {
            vs_put_u32(b, (unsigned) v);
         }
         f++;
      } else if (*f == 'U') {
         vs_put_u64(b, va_arg(ap, uint64_t));
         f++;
      } else if (*f == 'x') {
         vs_put_hex(b, va_arg(ap, unsigned));
         f++;
      } else if (f[0] == '0' && f[1] == '8' && f[2] == 'x') {
         vs_put_hex8(b, va_arg(ap, unsigned));
         f += 3;
      } else if (*f == '%') {
         vs_putc(b, '%');
         f++;
      } else {
         vs_putc(b, '%');         /* not a conversion: print it as it is */
      }
   }
}

VS_FN void vs_fmt(vs_buf *b, const char *f, ...)
{
   va_list ap;
   va_start(ap, f);
   vs_vfmt(b, f, ap);
   va_end(ap);
}

/* ---- the command line ---------------------------------------------------- */

/* argv from a Win32 command line by the Microsoft C runtime's rules: the
 * program name runs to the first space or tab (or is quoted, with no escape
 * processing); then arguments split at spaces and tabs, "..." groups, 2n
 * backslashes before a quote are n backslashes and the quote toggles
 * grouping, 2n+1 are n backslashes and a literal quote, other backslashes
 * are literal, and "" inside a group is a literal quote. The strings go into
 * buf. -> argc, or -1 when buf or argv is too small. */
VS_FN int vs_split_cmdline(const char *cmd, char *buf, size_t bufsz, char **argv, int maxargv)
{
   size_t o = 0;
   int argc = 0;
   const char *p = cmd;
   if (!cmd)
      return 0;
   if (maxargv < 1 || bufsz < 1)
      return -1;
   argv[argc++] = buf;
   if (*p == '"') {
      p++;
      while (*p && *p != '"') {
         if (o + 1 >= bufsz)
            return -1;
         buf[o++] = *p++;
      }
      if (*p == '"')
         p++;
   } else {
      while (*p && *p != ' ' && *p != '\t') {
         if (o + 1 >= bufsz)
            return -1;
         buf[o++] = *p++;
      }
   }
   buf[o++] = '\0';
   for (;;) {
      int inq = 0;
      while (*p == ' ' || *p == '\t')
         p++;
      if (!*p)
         break;
      if (argc >= maxargv || o >= bufsz)
         return -1;
      argv[argc++] = buf + o;
      for (;;) {
         if (*p == '\\') {
            size_t nb = 0, k, emit;
            while (p[nb] == '\\')
               nb++;
            emit = (p[nb] == '"') ? nb / 2 : nb;
            for (k = 0; k < emit; k++) {
               if (o + 1 >= bufsz)
                  return -1;
               buf[o++] = '\\';
            }
            p += nb;
            if (*p == '"' && (nb & 1)) {
               if (o + 1 >= bufsz)
                  return -1;
               buf[o++] = '"';
               p++;
            }
            continue;               /* an even run leaves the quote to the next turn */
         }
         if (*p == '"') {
            if (inq && p[1] == '"') {
               if (o + 1 >= bufsz)
                  return -1;
               buf[o++] = '"';
               p += 2;
               continue;
            }
            inq = !inq;
            p++;
            continue;
         }
         if (!*p || (!inq && (*p == ' ' || *p == '\t')))
            break;
         if (o + 1 >= bufsz)
            return -1;
         buf[o++] = *p++;
      }
      buf[o++] = '\0';
   }
   return argc;
}

/* ---- options --------------------------------------------------------------- */

enum { VS_T_BUSIEST = 0, VS_T_FIRST = 1, VS_T_TID = 2 };

typedef struct {
   const char *target;           /* the exe name, or the pid's digits */
   uint32_t pid;                 /* the target was a number */
   const char *out;              /* the profile; <out>.stk, <out>.done, <out>.stop beside it */
   uint32_t wait_s, delay_s, secs, hz;
   int stack;
   int thread_mode;              /* VS_T_* */
   uint32_t tid;                 /* VS_T_TID */
   uint32_t pick_ms, bucket_ms, chain, raw, snap;
   int newonly, quiet, help;
   uint32_t nth;                 /* --nth: the Nth instance to start after vcrsamp (1) */
   const char *log, *stopfile;   /* stopfile NULL: <out>.stop */
   uint32_t resume_tid;          /* --resume: recovery, no profile */
} vs_args;

VS_FN void vs_args_defaults(vs_args *a)
{
   a->target = 0;
   a->pid = 0;
   a->out = 0;
   a->wait_s = 0;
   a->delay_s = 0;
   a->secs = 30;
   a->hz = 1000;
   a->stack = 0;
   a->thread_mode = VS_T_BUSIEST;
   a->tid = 0;
   a->pick_ms = 1000;
   a->bucket_ms = 1000;
   a->chain = 8;
   a->raw = 16;
   a->snap = 4096;
   a->newonly = 0;
   a->nth = 1;
   a->quiet = 0;
   a->help = 0;
   a->log = 0;
   a->stopfile = 0;
   a->resume_tid = 0;
}

VS_FN const char *vs_usage(void)
{
   return
   "usage: vcrsamp <exe-name|pid> <out-path> [--wait S] [--delay S] [--secs S]\n"
   "               [--hz N] [--stack] [--thread busiest|first|<tid>] [--new] [--nth N]\n"
   "               [--pick-ms MS] [--bucket-ms MS] [--chain N] [--raw N] [--snap BYTES]\n"
   "               [--log FILE] [--quiet] [--stop-file FILE]\n"
   "       vcrsamp --resume <tid>\n"
   "Samples one thread of another process and writes an fxprof-format profile\n"
   "(and <out-path>.stk with --stack) for scripts/benchmarks/icdprof.py.\n"
   "  --wait S       wait up to S s for the process to appear (default 0: it must exist)\n"
   "  --delay S      then wait S s before choosing the thread (a level load)\n"
   "  --secs S       sample for S s, or until the process exits (default 30, max 3600)\n"
   "  --hz N         samples a second, about (default 1000, max 1000)\n"
   "  --stack        also record the EBP chain and the words at ESP (<out>.stk)\n"
   "  --thread T     busiest (default: most CPU over --pick-ms), first, or a thread id\n"
   "  --new          only a process that started after vcrsamp did\n"
   "  --nth N        the Nth of those (implies --new): --nth 2 skips a warm-up run\n"
   "  --bucket-ms MS one .stk frame per MS of wall time (default 1000)\n"
   "  --chain N --raw N --snap B  EBP-chain depth (8, max 32), words at ESP (16, max 64),\n"
   "                 bytes of stack copied per sample (4096, max 65536)\n"
   "  --stop-file F  stop early when F exists (default <out-path>.stop)\n"
   "  --resume T     resume thread T once: recovery if vcrsamp was killed mid-sample\n"
   "Writes <out-path>.done (rc=N ...) last, on success and on failure.\n";
}

VS_FN void vs_err3(char *err, size_t sz, const char *a, const char *b, const char *c)
{
   const char *parts[3];
   size_t o = 0;
   int i;
   parts[0] = a;
   parts[1] = b;
   parts[2] = c;
   if (!sz)
      return;
   for (i = 0; i < 3; i++) {
      const char *s = parts[i];
      if (!s)
         continue;
      while (*s && o + 1 < sz)
         err[o++] = *s++;
   }
   err[o] = '\0';
}

VS_FN int vs_opt_num(const char *opt, const char *v, uint32_t lo, uint32_t hi,
                     uint32_t *out, char *err, size_t errsz)
{
   uint32_t n;
   if (!vs_parse_u32(v, &n) || n < lo || n > hi) {
      char range[40];
      vs_buf r;
      vs_buf_init(&r, range, sizeof(range));
      vs_fmt(&r, " (%u..%u)", lo, hi);
      vs_err3(err, errsz, opt, ": not a whole number in range", range);
      return 0;
   }
   *out = n;
   return 1;
}

/* -> 0 with *a filled (a->help: print the usage and stop), or 1 with the
 * reason in err */
VS_FN int vs_parse_args(int argc, char **argv, vs_args *a, char *err, size_t errsz)
{
   const char *pos[2];
   int i, npos = 0;
   pos[0] = pos[1] = 0;
   vs_args_defaults(a);
   if (errsz)
      err[0] = '\0';
   for (i = 1; i < argc; i++) {
      const char *s = argv[i], *o, *v;
      if (vs_streq(s, "-h") || vs_streq(s, "/?") || vs_streq(s, "--help")) {
         a->help = 1;
         continue;
      }
      if (!(s[0] == '-' && s[1] == '-')) {
         if (npos >= 2) {
            vs_err3(err, errsz, "unexpected argument '", s, "'");
            return 1;
         }
         pos[npos++] = s;
         continue;
      }
      o = s + 2;
      if (vs_streq(o, "stack"))  { a->stack = 1;   continue; }
      if (vs_streq(o, "new"))    { a->newonly = 1; continue; }
      if (vs_streq(o, "quiet"))  { a->quiet = 1;   continue; }
      if (!(vs_streq(o, "wait") || vs_streq(o, "delay") || vs_streq(o, "secs")
            || vs_streq(o, "hz") || vs_streq(o, "thread") || vs_streq(o, "pick-ms")
            || vs_streq(o, "bucket-ms") || vs_streq(o, "chain") || vs_streq(o, "raw")
            || vs_streq(o, "snap") || vs_streq(o, "log") || vs_streq(o, "stop-file")
            || vs_streq(o, "resume") || vs_streq(o, "nth"))) {
         vs_err3(err, errsz, "unknown option '", s, "'");
         return 1;
      }
      if (i + 1 >= argc || !argv[i + 1][0]) {
         vs_err3(err, errsz, "option ", s, " needs a value");
         return 1;
      }
      v = argv[++i];
      if (vs_streq(o, "wait")) {
         if (!vs_opt_num(s, v, 0, VS_WAIT_MAX, &a->wait_s, err, errsz)) return 1;
      } else if (vs_streq(o, "delay")) {
         if (!vs_opt_num(s, v, 0, VS_WAIT_MAX, &a->delay_s, err, errsz)) return 1;
      } else if (vs_streq(o, "secs")) {
         if (!vs_opt_num(s, v, 1, VS_SECS_MAX, &a->secs, err, errsz)) return 1;
      } else if (vs_streq(o, "hz")) {
         if (!vs_opt_num(s, v, 1, VS_HZ_MAX, &a->hz, err, errsz)) return 1;
      } else if (vs_streq(o, "pick-ms")) {
         if (!vs_opt_num(s, v, VS_PICK_MS_MIN, VS_PICK_MS_MAX, &a->pick_ms, err, errsz)) return 1;
      } else if (vs_streq(o, "bucket-ms")) {
         if (!vs_opt_num(s, v, 1, VS_BUCKET_MS_MAX, &a->bucket_ms, err, errsz)) return 1;
      } else if (vs_streq(o, "chain")) {
         if (!vs_opt_num(s, v, 0, VS_CHAIN_MAX, &a->chain, err, errsz)) return 1;
      } else if (vs_streq(o, "raw")) {
         if (!vs_opt_num(s, v, 0, VS_RAW_MAX, &a->raw, err, errsz)) return 1;
      } else if (vs_streq(o, "snap")) {
         if (!vs_opt_num(s, v, VS_SNAP_MIN, VS_SNAP_MAX, &a->snap, err, errsz)) return 1;
      } else if (vs_streq(o, "nth")) {
         if (!vs_opt_num(s, v, 1, VS_NTH_MAX, &a->nth, err, errsz)) return 1;
      } else if (vs_streq(o, "resume")) {
         if (!vs_opt_num(s, v, 1, 0xFFFFFFFFu, &a->resume_tid, err, errsz)) return 1;
      } else if (vs_streq(o, "thread")) {
         if (vs_streqi(v, "busiest")) {
            a->thread_mode = VS_T_BUSIEST;
         } else if (vs_streqi(v, "first")) {
            a->thread_mode = VS_T_FIRST;
         } else if (vs_parse_u32(v, &a->tid) && a->tid) {
            a->thread_mode = VS_T_TID;
         } else {
            vs_err3(err, errsz, "--thread: '", v, "' is not busiest, first or a thread id");
            return 1;
         }
      } else if (vs_streq(o, "log")) {
         a->log = v;
      } else {                       /* stop-file */
         a->stopfile = v;
      }
   }
   if (a->help)
      return 0;
   if (a->resume_tid) {
      if (npos) {
         vs_err3(err, errsz, "--resume takes a thread id and nothing else", 0, 0);
         return 1;
      }
      return 0;
   }
   if (npos < 2) {
      vs_err3(err, errsz, "need <exe-name|pid> <out-path>", 0, 0);
      return 1;
   }
   a->target = pos[0];
   a->out = pos[1];
   if (vs_all_digits(a->target)) {
      if (!vs_parse_u32(a->target, &a->pid) || !a->pid) {
         vs_err3(err, errsz, "pid '", a->target, "' is not a process id");
         return 1;
      }
      if (a->newonly || a->nth > 1) {
         vs_err3(err, errsz, "--new and --nth count processes by name: a pid names one", 0, 0);
         return 1;
      }
   }
   if (a->nth > 1)
      a->newonly = 1;
   if ((uint64_t) a->secs * 1000u / a->bucket_ms > VS_FRAMES_MAX) {
      vs_err3(err, errsz, "--secs / --bucket-ms makes more than 262144 frames;"
              " raise --bucket-ms", 0, 0);
      return 1;
   }
   a->snap = (a->snap + 3u) & ~3u;
   if (a->snap < a->raw * 4u) {
      vs_err3(err, errsz, "--snap must hold the --raw words (at least 4 x --raw bytes)", 0, 0);
      return 1;
   }
   return 0;
}

/* ---- the Nth new instance (--nth) ------------------------------------------ */

/* The processes of the target's name that started after vcrsamp, numbered in
 * the order they were first seen. One look at the process list must note its
 * new ones oldest first (vs_inst_sort). Identity is (pid, creation time): a
 * pid Windows hands to a later process is a new instance. A process that
 * lives less than one look (250 ms) can go unseen, and then it is not
 * counted: --nth counts the instances vcrsamp saw. */
typedef struct { uint32_t pid; uint64_t created; } vs_inst;
typedef struct { vs_inst *v; uint32_t n, cap, lost; } vs_seen;

VS_FN void vs_seen_init(vs_seen *s, vs_inst *v, uint32_t cap)
{
   s->v = v;
   s->n = 0;
   s->cap = cap;
   s->lost = 0;
}

/* -> the instance's number (1 = the first seen): a new one gets the next, one
 *    seen before keeps its own; 0 when the list is full (counted in lost) */
VS_FN uint32_t vs_seen_note(vs_seen *s, uint32_t pid, uint64_t created)
{
   uint32_t i;
   for (i = 0; i < s->n; i++)
      if (s->v[i].pid == pid && s->v[i].created == created)
         return i + 1;
   if (s->n >= s->cap) {
      s->lost++;
      return 0;
   }
   s->v[s->n].pid = pid;
   s->v[s->n].created = created;
   return ++s->n;
}

/* one look's matches, oldest first (equal times: lower pid first); n is small */
VS_FN void vs_inst_sort(vs_inst *v, uint32_t n)
{
   uint32_t i, j;
   for (i = 1; i < n; i++) {
      vs_inst k = v[i];
      for (j = i; j > 0 && (v[j - 1].created > k.created
                            || (v[j - 1].created == k.created && v[j - 1].pid > k.pid)); j--)
         v[j] = v[j - 1];
      v[j] = k;
   }
}

/* ---- the thread to sample -------------------------------------------------- */

typedef struct {
   uint32_t tid;
   uint64_t created;             /* creation time, FILETIME (100 ns) */
   uint64_t cpu0, cpu1;          /* user + kernel time at the window's start / end */
   uint8_t have0, have1;         /* the snapshot at that end of the window saw it */
} vs_thread;

enum { VS_PICK_OK = 0, VS_PICK_NONE = 1, VS_PICK_IDLE = 2, VS_PICK_NOTID = 3 };

/* CPU time a thread used in the window: one born during it used all it has */
VS_FN uint64_t vs_thread_delta(const vs_thread *t)
{
   if (!t->have1)
      return 0;
   if (!t->have0)
      return t->cpu1;
   return t->cpu1 >= t->cpu0 ? t->cpu1 - t->cpu0 : 0;
}

/* busiest: the most CPU time in the window, ties to the earliest created;
 * first: the earliest created; tid: that thread. Only a thread alive at the
 * window's end can be chosen. VS_PICK_IDLE: no thread used any CPU (*idx is
 * then the first thread, for the message); VS_PICK_NONE: no thread at all;
 * VS_PICK_NOTID: no such thread. */
VS_FN int vs_pick_thread(const vs_thread *t, unsigned n, int mode, uint32_t want, unsigned *idx)
{
   unsigned i, first = n, best = n;
   uint64_t bd = 0;
   if (mode == VS_T_TID) {
      for (i = 0; i < n; i++)
         if (t[i].have1 && t[i].tid == want) {
            *idx = i;
            return VS_PICK_OK;
         }
      return VS_PICK_NOTID;
   }
   for (i = 0; i < n; i++)
      if (t[i].have1 && (first == n || t[i].created < t[first].created))
         first = i;
   if (first == n)
      return VS_PICK_NONE;
   if (mode == VS_T_FIRST) {
      *idx = first;
      return VS_PICK_OK;
   }
   for (i = 0; i < n; i++) {
      uint64_t d = vs_thread_delta(&t[i]);
      if (!d)
         continue;
      if (best == n || d > bd || (d == bd && t[i].created < t[best].created)) {
         best = i;
         bd = d;
      }
   }
   if (best == n) {
      *idx = first;
      return VS_PICK_IDLE;
   }
   *idx = best;
   return VS_PICK_OK;
}

/* The thread to be sampled used under 2 % of one CPU in the window
 * (delta in 100 ns units, the window in ms): the process looks idle - a
 * dialog, a minimised game, a load that has not finished, the wrong process.
 * It is sampled anyway (where an idle thread waits is an answer too), but
 * vcrsamp says so on the console, in the profile and in <out>.done. Measured
 * under Wine 8.0: a thread waking 20 times a second is charged 10 ms of CPU a
 * second, so "nothing at all" (VS_PICK_IDLE) is too strict a test of idle. */
VS_FN int vs_low_cpu(uint64_t delta, uint32_t window_ms)
{
   return delta * 50u < (uint64_t) window_ms * 10000u;
}

/* ---- the stack walk (fxprof.c stk_record, across processes) -------------- */

VS_FN uint32_t vs_le32(const uint8_t *p)
{
   return (uint32_t) p[0] | (uint32_t) p[1] << 8 | (uint32_t) p[2] << 16 | (uint32_t) p[3] << 24;
}

VS_FN void vs_put_le32(uint8_t *p, uint32_t v)
{
   p[0] = (uint8_t) v;
   p[1] = (uint8_t) (v >> 8);
   p[2] = (uint8_t) (v >> 16);
   p[3] = (uint8_t) (v >> 24);
}

/* fxprof.c stk_in: a whole word inside [lo, hi) */
VS_FN int vs_stk_in(uint32_t a, uint32_t lo, uint32_t hi)
{
   return !(a & 3u) && a >= lo && a < hi && hi - a >= 4u;
}

/* fxprof.c's precondition, with StackLimit and StackBase read from the
 * target's TEB AT THIS SAMPLE: a sane stack, and ESP on it. Anything else
 * (a fiber, a thread between stacks) gets its EIP recorded and nothing read.
 * Below StackLimit is the guard page: a read of it from another thread takes
 * the guard away from the target, whose stack could then no longer grow. */
VS_FN int vs_stack_ok(uint32_t esp, uint32_t limit, uint32_t base)
{
   return base > limit && base - limit <= VS_STACK_SPAN_MAX && esp >= limit && esp < base;
}

/* bytes to copy at ESP: up to snap, never past StackBase, whole words */
VS_FN uint32_t vs_snap_len(uint32_t esp, uint32_t base, uint32_t snap)
{
   uint32_t n = base > esp ? base - esp : 0;
   if (n > snap)
      n = snap;
   return n & ~3u;
}

typedef struct {
   uint32_t base;                /* target address of buf[0]: ESP */
   uint32_t len;                 /* bytes in buf */
   const uint8_t *buf;
} vs_snap;

/* read len bytes of the target at addr into dst -> 1, or 0 */
typedef int (*vs_read_fn)(void *ctx, uint32_t addr, void *dst, uint32_t len);

enum { VS_WALK_DEPTH = 0, VS_WALK_OUT, VS_WALK_DOWN, VS_WALK_READ, VS_WALK_NREASONS };

typedef struct {
   unsigned nchain, nraw;
   int stop;                     /* why the chain ended: VS_WALK_* */
   unsigned reads;               /* frames read past the snapshot */
} vs_walk_out;

VS_FN int vs_snap_word(const vs_snap *s, uint32_t addr, uint32_t *v)
{
   uint32_t off = addr - s->base;
   if (addr < s->base || off >= s->len || s->len - off < 4u)
      return 0;
   *v = vs_le32(s->buf + off);
   return 1;
}

/* fxprof.c stk_record over a copy of the target's stack. raw[] gets the
 * first words at ESP; chain[] the return addresses of the EBP chain, which
 * must climb strictly up the stack - a saved EBP at or below its frame (the
 * outermost frame, a cycle, a stale pointer) ends it after that frame's
 * return address, as fxprof does. Both stay inside [ESP, StackBase). A frame
 * past the snapshot is read with rd (8 bytes: saved EBP, return address); a
 * read that fails ends the chain. The caller has checked vs_stack_ok, which
 * puts every address here inside the target's committed stack. Unused slots
 * are zero. */
VS_FN void vs_walk(uint32_t esp, uint32_t ebp, uint32_t stack_base, const vs_snap *s,
                   vs_read_fn rd, void *ctx, uint32_t *chain, unsigned nchain,
                   uint32_t *raw, unsigned nraw, vs_walk_out *w)
{
   uint32_t lo = esp, hi = stack_base, fp = ebp;
   unsigned i;
   for (i = 0; i < nchain; i++)
      chain[i] = 0;
   for (i = 0; i < nraw; i++)
      raw[i] = 0;
   w->nchain = 0;
   w->nraw = 0;
   w->reads = 0;
   w->stop = VS_WALK_DEPTH;
   for (i = 0; i < nraw && vs_stk_in(lo + 4u * i, lo, hi); i++)
      if (!vs_snap_word(s, lo + 4u * i, &raw[i]))
         break;                     /* the copy is shorter than the stack */
   w->nraw = i;
   for (i = 0; i < nchain; i++) {
      uint32_t next, ret;
      if (!vs_stk_in(fp, lo, hi) || !vs_stk_in(fp + 4u, lo, hi)) {
         w->stop = VS_WALK_OUT;
         break;
      }
      if (!vs_snap_word(s, fp, &next) || !vs_snap_word(s, fp + 4u, &ret)) {
         uint8_t b[8];
         if (!rd || !rd(ctx, fp, b, 8u)) {
            w->stop = VS_WALK_READ;
            break;
         }
         w->reads++;
         next = vs_le32(b);
         ret = vs_le32(b + 4);
      }
      chain[i] = ret;
      if (next <= fp) {             /* frames go UP the stack */
         i++;
         w->stop = VS_WALK_DOWN;
         break;
      }
      fp = next;
   }
   w->nchain = i;
}

/* ---- the address histogram (fxprof.c prof_add) ---------------------------- */

typedef struct {
   uint32_t *eip, *cnt;          /* 1 << log2 slots each */
   uint32_t log2;
   uint32_t samples;             /* every EIP sampled, dropped and zero included */
   uint32_t dropped;             /* no slot within VS_HIST_PROBES */
   uint32_t zero;                /* EIP 0, which marks an empty slot: counted apart */
} vs_hist;

VS_FN void vs_hist_init(vs_hist *h, uint32_t *eip, uint32_t *cnt, uint32_t log2)
{
   uint32_t k, n = 1u << log2;
   h->eip = eip;
   h->cnt = cnt;
   h->log2 = log2;
   h->samples = h->dropped = h->zero = 0;
   for (k = 0; k < n; k++)
      eip[k] = cnt[k] = 0;
}

/* fxprof's hash: the top log2 bits of eip * 2654435761 (at 16 bits, its >> 16) */
VS_FN uint32_t vs_hist_slot(const vs_hist *h, uint32_t eip)
{
   return (uint32_t) (eip * 2654435761u) >> (32u - h->log2);
}

VS_FN void vs_hist_add(vs_hist *h, uint32_t eip)
{
   uint32_t mask = (1u << h->log2) - 1u, k0, i;
   h->samples++;
   if (!eip) {
      h->zero++;
      return;
   }
   k0 = vs_hist_slot(h, eip);
   for (i = 0; i < VS_HIST_PROBES; i++) {
      uint32_t k = (k0 + i) & mask;
      if (h->eip[k] == eip) {
         h->cnt[k]++;
         return;
      }
      if (!h->eip[k]) {
         h->eip[k] = eip;
         h->cnt[k] = 1;
         return;
      }
   }
   h->dropped++;
}

typedef struct {
   uint32_t eip, cnt;
} vs_row;

VS_FN int vs_row_before(const vs_row *a, const vs_row *b)
{
   return a->cnt > b->cnt || (a->cnt == b->cnt && a->eip < b->eip);
}

VS_FN void vs_sift(vs_row *r, uint32_t root, uint32_t end)
{
   for (;;) {
      uint32_t child = 2u * root + 1u, sw = root;
      vs_row t;
      if (child >= end)
         return;
      if (vs_row_before(&r[sw], &r[child]))
         sw = child;
      if (child + 1u < end && vs_row_before(&r[sw], &r[child + 1u]))
         sw = child + 1u;
      if (sw == root)
         return;
      t = r[root];
      r[root] = r[sw];
      r[sw] = t;
      root = sw;
   }
}

/* most samples first, ties by address (heapsort: no recursion, no memory) */
VS_FN void vs_sort_rows(vs_row *r, uint32_t n)
{
   uint32_t i;
   if (n < 2)
      return;
   for (i = n / 2; i-- > 0;)
      vs_sift(r, i, n);
   for (i = n - 1; i > 0; i--) {
      vs_row t = r[0];
      r[0] = r[i];
      r[i] = t;
      vs_sift(r, 0, i);
   }
}

/* the histogram's addresses, sorted -> how many (at most cap) */
VS_FN uint32_t vs_hist_rows(const vs_hist *h, vs_row *rows, uint32_t cap)
{
   uint32_t k, n = 0, slots = 1u << h->log2;
   for (k = 0; k < slots && n < cap; k++)
      if (h->eip[k]) {
         rows[n].eip = h->eip[k];
         rows[n].cnt = h->cnt[k];
         n++;
      }
   vs_sort_rows(rows, n);
   return n;
}

/* ---- the target's modules -------------------------------------------------- */

typedef struct {
   uint32_t base, size;
   char path[VS_PATH_MAX];
} vs_mod;

typedef struct {
   vs_mod *m;
   unsigned n, cap;
   unsigned conflicts;           /* a base that changed module between snapshots */
   unsigned full;                /* modules that found no room */
} vs_modlist;

VS_FN void vs_mods_init(vs_modlist *l, vs_mod *mem, unsigned cap)
{
   l->m = mem;
   l->n = 0;
   l->cap = cap;
   l->conflicts = 0;
   l->full = 0;
}

VS_FN void vs_copy_path(char *dst, const char *src)
{
   size_t i = 0;
   if (src)
      for (; src[i] && i + 1 < VS_PATH_MAX; i++)
         dst[i] = (src[i] == '\r' || src[i] == '\n') ? '?' : src[i];
   dst[i] = '\0';
   if (!dst[0]) {
      dst[0] = '?';
      dst[1] = '\0';
   }
}

/* Add a module, or refresh it: the list keeps every module seen while
 * sampling, sorted by base, so a DLL unloaded before the end still names its
 * addresses. The same base with another path (one DLL unloaded, another
 * loaded there) keeps the newer and counts a conflict. -> 1, or 0 (no room) */
VS_FN int vs_mod_add(vs_modlist *l, uint32_t base, uint32_t size, const char *path)
{
   unsigned i, j;
   char p[VS_PATH_MAX];
   vs_copy_path(p, path);
   for (i = 0; i < l->n && l->m[i].base < base; i++)
      ;
   if (i < l->n && l->m[i].base == base) {
      if (!vs_streqi(l->m[i].path, p)) {
         l->conflicts++;
         vs_copy_path(l->m[i].path, p);
      }
      l->m[i].size = size;
      return 1;
   }
   if (l->n >= l->cap) {
      l->full++;
      return 0;
   }
   for (j = l->n; j > i; j--)
      l->m[j] = l->m[j - 1];
   l->m[i].base = base;
   l->m[i].size = size;
   vs_copy_path(l->m[i].path, p);
   l->n++;
   return 1;
}

/* icdprof.py mod_of: the module with the largest base at or below addr, when
 * addr < base + max(size, 1) -> its index, or -1 */
VS_FN int vs_mod_find(const vs_modlist *l, uint32_t addr)
{
   unsigned lo = 0, hi = l->n;
   const vs_mod *m;
   while (lo < hi) {
      unsigned mid = lo + (hi - lo) / 2u;
      if (l->m[mid].base <= addr)
         lo = mid + 1u;
      else
         hi = mid;
   }
   if (!lo)
      return -1;
   m = &l->m[lo - 1u];
   if (addr - m->base < (m->size ? m->size : 1u))
      return (int) (lo - 1u);
   return -1;
}

/* ---- frames: wall-clock buckets ------------------------------------------ */
/* No swap is visible from outside the process, so a .stk frame is a slice of
 * wall time: frame i covers [i, i + 1) x bucket_ms from the start of
 * sampling. Every slice is bucket_ms long except the last, which is what
 * remained when sampling ended - and, unlike fxprof's frame in progress, it
 * IS a frame, so --frames all holds every sample. */

VS_FN uint32_t vs_bucket_of(uint64_t t_us, uint32_t bucket_ms)
{
   uint64_t b = t_us / ((uint64_t) bucket_ms * 1000u);
   return b > 0xFFFFFFFFu ? 0xFFFFFFFFu : (uint32_t) b;
}

/* frames for a run of wall_us: ceil(wall_us / bucket), at most VS_FRAMES_MAX */
VS_FN uint32_t vs_bucket_count(uint64_t wall_us, uint32_t bucket_ms)
{
   uint64_t bu = (uint64_t) bucket_ms * 1000u, n = (wall_us + bu - 1u) / bu;
   return n > VS_FRAMES_MAX ? VS_FRAMES_MAX : (uint32_t) n;
}

/* every frame's length in microseconds */
VS_FN void vs_bucket_durs(uint32_t *d, uint32_t n, uint64_t wall_us, uint32_t bucket_ms)
{
   uint64_t bu = (uint64_t) bucket_ms * 1000u;
   uint32_t i;
   for (i = 0; i < n; i++) {
      uint64_t start = (uint64_t) i * bu, left = wall_us > start ? wall_us - start : 0;
      d[i] = (uint32_t) (left < bu ? left : bu);
   }
   if (n == VS_FRAMES_MAX && wall_us > (uint64_t) n * bu) {
      uint64_t last = wall_us - (uint64_t) (n - 1u) * bu;   /* the clamp folds the rest in */
      d[n - 1u] = last > 0xFFFFFFFFu ? 0xFFFFFFFFu : (uint32_t) last;
   }
}

/* a record's frame is the slice it was taken in; one past the last frame
 * (a run that ended between two clock reads) is folded into the last ->
 * records changed */
VS_FN uint32_t vs_frames_clamp(uint32_t *recs, uint32_t nrec, uint32_t rec_dwords, uint32_t nfr)
{
   uint32_t i, n = 0;
   for (i = 0; i < nrec; i++) {
      uint32_t *f = &recs[(size_t) i * rec_dwords];
      if (nfr && *f >= nfr) {
         *f = nfr - 1u;
         n++;
      }
   }
   return n;
}

/* ---- the profile (fxprof.c fxProfStop's format) --------------------------- */

typedef struct {
   uint32_t idle;                /* ticks that took no sample */
   uint32_t pid, tid;
   const char *exe, *pick, *end; /* the target's image, how the thread was chosen, why sampling ended */
   uint32_t hz, bucket_ms, ticks, wall_ms;
} vs_prof_info;

typedef struct {
   int on;
   const char *path;             /* the .stk file, as the target box names it */
   uint32_t records, frames, dropped, chain, raw;
} vs_stk_info;

/* An info block for the profile: every line a comment, and none of them
 * readable as the header - icdprof.py takes the LAST comment line that
 * holds samples=N idle=N dropped=N. -> 1 when it may be written */
VS_FN int vs_info_ok(const char *s)
{
   const char *line = s;
   while (*line) {
      const char *e = line, *q;
      while (*e && *e != '\n')
         e++;
      if (*line != '#')
         return 0;
      for (q = line; q + 8 <= e; q++)
         if (q[0] == 's' && q[1] == 'a' && q[2] == 'm' && q[3] == 'p' && q[4] == 'l'
             && q[5] == 'e' && q[6] == 's' && q[7] == '=')
            return 0;
      line = *e ? e + 1 : e;
   }
   return 1;
}

/* The profile text:
 *   # retrogl fxprof v1 samples=N idle=I dropped=D src=vcrsamp pid=.. tid=.. ...
 *   <info block: # vcrsamp ... lines>
 *   <eip> <count> <module base> <module path>      most samples first
 *   # mod <base> <size> <path>                     every module seen
 *   # stk <path> records=.. frames=.. dropped=.. chain=.. raw=..   (with --stack)
 * An address in no module is written with base 00000000 and path "?", as
 * fxprof writes one with no module name. -> 0, or 1 when the info block was
 * refused (and left out). b->overflow says the buffer was too small. */
VS_FN int vs_write_profile(vs_buf *b, const vs_prof_info *in, const vs_hist *h,
                           const vs_row *rows, uint32_t nrows, const vs_modlist *mods,
                           const char *info, const vs_stk_info *stk)
{
   uint32_t i;
   int refused = 0;
   vs_fmt(b, "# retrogl fxprof v1 samples=%u idle=%u dropped=%u src=vcrsamp v=" VS_VERSION
             " pid=%u tid=%u exe=", h->samples, in->idle, h->dropped, in->pid, in->tid);
   vs_put_word(b, in->exe);
   vs_puts(b, " pick=");
   vs_put_word(b, in->pick);
   vs_fmt(b, " hz=%u bucket_ms=%u ticks=%u wall_ms=%u end=", in->hz, in->bucket_ms, in->ticks,
          in->wall_ms);
   vs_put_word(b, in->end);
   vs_putc(b, '\n');
   if (info && *info) {
      if (vs_info_ok(info)) {
         vs_puts(b, info);
         if (info[vs_strlen(info) - 1] != '\n')
            vs_putc(b, '\n');
      } else {
         refused = 1;
      }
   }
   if (h->zero)
      vs_fmt(b, "00000000 %u 00000000 ?\n", h->zero);
   for (i = 0; i < nrows; i++) {
      int m = vs_mod_find(mods, rows[i].eip);
      vs_put_hex8(b, rows[i].eip);
      vs_fmt(b, " %u ", rows[i].cnt);
      vs_put_hex8(b, m >= 0 ? mods->m[m].base : 0u);
      vs_putc(b, ' ');
      vs_put_path(b, m >= 0 ? mods->m[m].path : "?");
      vs_putc(b, '\n');
   }
   for (i = 0; i < mods->n; i++) {
      vs_puts(b, "# mod ");
      vs_put_hex8(b, mods->m[i].base);
      vs_putc(b, ' ');
      vs_put_hex8(b, mods->m[i].size);
      vs_putc(b, ' ');
      vs_put_path(b, mods->m[i].path);
      vs_putc(b, '\n');
   }
   if (stk && stk->on) {
      vs_puts(b, "# stk ");
      vs_put_path(b, stk->path);
      vs_fmt(b, " records=%u frames=%u dropped=%u chain=%u raw=%u\n", stk->records,
             stk->frames, stk->dropped, stk->chain, stk->raw);
   }
   return refused;
}

/* ---- <out>.stk (fxprof.c stk_write's RGLSTK1 layout) ---------------------- */
/* "RGLSTK1" + NUL, then little-endian DWORDs: words per record, records,
 * frames, chain depth, raw words, dropped, 0, 0; then one length in
 * microseconds per frame; then the records - frame, EIP, ESP, EBP, chain[],
 * raw[]. The exe and the host reading it are both little-endian x86, so the
 * records are written as the DWORDs they are in memory. */

VS_FN uint32_t vs_rec_dwords(uint32_t chain, uint32_t raw)
{
   return 4u + chain + raw;
}

VS_FN void vs_stk_header(uint8_t h[40], uint32_t nrec, uint32_t nfr, uint32_t chain, uint32_t raw,
                         uint32_t dropped)
{
   static const char magic[8] = { 'R', 'G', 'L', 'S', 'T', 'K', '1', '\0' };
   int i;
   for (i = 0; i < 8; i++)
      h[i] = (uint8_t) magic[i];
   vs_put_le32(h + 8, vs_rec_dwords(chain, raw));
   vs_put_le32(h + 12, nrec);
   vs_put_le32(h + 16, nfr);
   vs_put_le32(h + 20, chain);
   vs_put_le32(h + 24, raw);
   vs_put_le32(h + 28, dropped);
   vs_put_le32(h + 32, 0);
   vs_put_le32(h + 36, 0);
}

VS_FN void vs_stk_pack(uint32_t *d, uint32_t frame, uint32_t eip, uint32_t esp, uint32_t ebp,
                       const uint32_t *chain, uint32_t nchain, const uint32_t *raw, uint32_t nraw)
{
   uint32_t i;
   d[0] = frame;
   d[1] = eip;
   d[2] = esp;
   d[3] = ebp;
   for (i = 0; i < nchain; i++)
      d[4 + i] = chain[i];
   for (i = 0; i < nraw; i++)
      d[4 + nchain + i] = raw[i];
}

#endif /* VCRSAMP_H */
