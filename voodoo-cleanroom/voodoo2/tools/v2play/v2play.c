/*
** v2play.c - replay a recorded Glide 2 call stream through any glide2x.dll on a Voodoo 2 and read
** the frame back where the script says. MIT licence (ours, like ../v2iter and ../v2dither).
**
**   V2PLAY <tag> <script>
**
** The script (PLAY.BIN) is made on the host from a g2rec log (../g2rec) by g2rec2play.py: the
** state, texture and setup calls of a whole session, the draw calls of the frames it was told to
** keep, the x87 control word the game had at each point, and READ points. This program only
** carries the calls out, in order:
**
**   CALL  fn nargs ptrmask args...   call export fn with nargs dwords, stdcall; an argument whose
**                                    bit is set in ptrmask is an offset into the script's data
**                                    area (a vertex, a texture, a palette, an out buffer)
**   CW    word                       fldcw (the control word the game had from that point on)
**   READ  buffer x y w h - id        grSstIdle, then grLfbReadRegion into memory, appended to
**                                    <tag>.RD after a 32-byte header: 'RD01', id, buffer, x, y,
**                                    w, h and what grLfbReadRegion returned
**
** File: 'V2P1', nfn, ncmd (words), ndata (bytes), nreloc, 0; nfn names of 40 bytes; the command
** words; nreloc offsets into the data area of dwords that hold a data offset to be made a pointer
** (a GrTexInfo's data); the data area.
**   MARK  id                         a log line (frame boundaries)
**   END
**
** It names every entry point by its stdcall-decorated export (_grFoo@N), found with
** GetProcAddress; it uses no 3dfx code or header. No C runtime: kernel32 + user32 only, built for a
** P54C (build.sh). Output beside the exe: <tag>.LOG and <tag>.RD.
*/
#include <windows.h>
#include <stdarg.h>

#define OP_CALL 1
#define OP_CW   2
#define OP_READ 3
#define OP_END  4
#define OP_MARK 5
#define MAXFN   192
#define NAMELEN 40

static HANDLE logf = INVALID_HANDLE_VALUE, rdf = INVALID_HANDLE_VALUE;
static HMODULE glide;
static char dir[MAX_PATH], tag[16];

static void lg(const char *fmt, ...)
{
    char line[600];
    DWORD n;
    int k;
    va_list ap;
    va_start(ap, fmt);
    k = wvsprintfA(line, fmt, ap);
    va_end(ap);
    if (k < 0) k = 0;
    if (k > (int)sizeof line - 3) k = sizeof line - 3;
    line[k++] = '\r';
    line[k++] = '\n';
    WriteFile(logf, line, (DWORD)k, &n, NULL);
    FlushFileBuffers(logf);
}

static unsigned short fpu_cw(void)
{
    unsigned short w;
    __asm__ __volatile__("fnstcw %0" : "=m"(w));
    return w;
}

static void fpu_set(unsigned short w)
{
    __asm__ __volatile__("fnclex\n\tfldcw %0" : : "m"(w));
}

/* call fn(args[0], ..., args[n-1]) as __stdcall; esp is kept in edi across the call, so a callee
** that pops a different number of bytes than the script says cannot unbalance the stack */
static unsigned long call_std(void *fn, const unsigned long *args, unsigned long n)
{
    unsigned long r;
    __asm__ __volatile__(
        "movl %%esp, %%edi\n\t"
        "1:\n\t"
        "testl %%ecx, %%ecx\n\t"
        "jz 2f\n\t"
        "decl %%ecx\n\t"
        "pushl (%%esi,%%ecx,4)\n\t"
        "jmp 1b\n\t"
        "2:\n\t"
        "call *%%eax\n\t"
        "movl %%edi, %%esp\n\t"
        : "=a"(r), "+c"(n)
        : "0"(fn), "S"(args)
        : "edi", "edx", "memory", "cc");
    return r;
}

static void cat(char *d, const char *s)
{
    while (*d) d++;
    while ((*d++ = *s++)) {}
}

static void path(char *out, const char *name)
{
    out[0] = 0;
    cat(out, dir);
    cat(out, "\\");
    cat(out, name);
}

typedef void (__stdcall *fv0)(void);
typedef int (__stdcall *fread7)(int, unsigned long, unsigned long, unsigned long, unsigned long,
                                unsigned long, void *);

static int parse_args(char *cmd, char **argv, int max)
{
    int n = 0;
    while (*cmd && n < max) {
        while (*cmd == ' ' || *cmd == '\t') cmd++;
        if (!*cmd) break;
        if (*cmd == '"') {
            cmd++;
            argv[n++] = cmd;
            while (*cmd && *cmd != '"') cmd++;
        } else {
            argv[n++] = cmd;
            while (*cmd && *cmd != ' ' && *cmd != '\t') cmd++;
        }
        if (*cmd) *cmd++ = 0;
    }
    return n;
}

void __stdcall start(void)
{
    char *argv[8], *cmd, p[MAX_PATH], *slash;
    int argc, i;
    HANDLE f;
    DWORD sz, got, wr;
    unsigned char *script;
    unsigned long *hdr, *cmds, *c, *end;
    unsigned char *data;
    void *fns[MAXFN];
    unsigned long nfn, ncmd, ndata, nreloc, *reloc, args[32], ncalls = 0, nreads = 0, bad = 0;
    fv0 idle;
    fread7 rd;
    unsigned short *px;

    GetModuleFileNameA(NULL, dir, sizeof dir);
    slash = dir;
    for (cmd = dir; *cmd; cmd++) if (*cmd == '\\') slash = cmd;
    *slash = 0;
    cmd = GetCommandLineA();
    argc = parse_args(cmd, argv, 8);
    if (argc < 3) ExitProcess(9);
    for (i = 0; i < 12 && argv[1][i]; i++) tag[i] = argv[1][i];
    tag[i] = 0;
    path(p, tag);
    cat(p, ".LOG");
    logf = CreateFileA(p, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (logf == INVALID_HANDLE_VALUE) ExitProcess(10);
    lg("v2play 1 tag=%s script=%s", tag, argv[2]);
    lg("fpu entry cw=%04x", (unsigned)fpu_cw());

    f = CreateFileA(argv[2], GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) { lg("FAIL: cannot open the script (error %lu)", GetLastError()); ExitProcess(2); }
    sz = GetFileSize(f, NULL);
    script = (unsigned char *)VirtualAlloc(NULL, sz + 16, MEM_COMMIT, PAGE_READWRITE);
    if (!script) { lg("FAIL: no memory for %lu bytes", (unsigned long)sz); ExitProcess(6); }
    if (!ReadFile(f, script, sz, &got, NULL) || got != sz) { lg("FAIL: short read of the script"); ExitProcess(2); }
    CloseHandle(f);
    hdr = (unsigned long *)script;
    if (sz < 24 || hdr[0] != 0x31503256UL) { lg("FAIL: not a V2P1 script"); ExitProcess(2); }
    nfn = hdr[1];
    ncmd = hdr[2];
    ndata = hdr[3];
    nreloc = hdr[4];
    if (nfn > MAXFN || 24 + nfn * NAMELEN + ncmd * 4 + nreloc * 4 + ndata != sz) {
        lg("FAIL: the script's sizes do not add up");
        ExitProcess(2);
    }
    lg("script bytes=%lu fns=%lu cmd_words=%lu relocs=%lu data=%lu", (unsigned long)sz, nfn, ncmd, nreloc, ndata);
    cmds = (unsigned long *)(script + 24 + nfn * NAMELEN);
    reloc = cmds + ncmd;
    data = (unsigned char *)(reloc + nreloc);
    end = cmds + ncmd;
    for (i = 0; i < (int)nreloc; i++) {
        unsigned long *at = (unsigned long *)(data + reloc[i]);
        if (reloc[i] + 4 > ndata || *at >= ndata) { lg("FAIL: relocation %d out of range", i); ExitProcess(2); }
        *at = (unsigned long)(ULONG_PTR)(data + *at);
    }

    glide = LoadLibraryA("glide2x.dll");
    if (!glide) { lg("FAIL: LoadLibrary glide2x.dll error %lu", GetLastError()); ExitProcess(3); }
    GetModuleFileNameA(glide, p, sizeof p);
    {
        HANDLE h = CreateFileA(p, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING,
                               FILE_ATTRIBUTE_NORMAL, NULL);
        DWORD s2 = h != INVALID_HANDLE_VALUE ? GetFileSize(h, NULL) : 0xffffffffUL;
        if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
        lg("module %s size=%lu", p, (unsigned long)s2);
    }
    for (i = 0; i < (int)nfn; i++) {
        const char *name = (const char *)(script + 24 + i * NAMELEN);
        fns[i] = (void *)GetProcAddress(glide, name);
        if (!fns[i]) { lg("MISSING %s", name); bad++; }
    }
    idle = (fv0)GetProcAddress(glide, "_grSstIdle@0");
    rd = (fread7)GetProcAddress(glide, "_grLfbReadRegion@28");
    if (bad || !idle || !rd) { lg("FAIL: an entry point is missing"); ExitProcess(3); }
    px = (unsigned short *)VirtualAlloc(NULL, 640 * 480 * 2, MEM_COMMIT, PAGE_READWRITE);
    path(p, tag);
    cat(p, ".RD");
    rdf = CreateFileA(p, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (!px || rdf == INVALID_HANDLE_VALUE) { lg("FAIL: no read buffer"); ExitProcess(6); }

    for (c = cmds; c < end;) {
        unsigned long op = *c++;
        if (op == OP_CALL) {
            unsigned long fn = c[0], n = c[1], mask = c[2], k;
            c += 3;
            if (fn >= nfn || n > 32 || c + n > end) { lg("FAIL: bad CALL record at word %lu", (unsigned long)(c - cmds)); break; }
            for (k = 0; k < n; k++) {
                if (((mask >> k) & 1) && c[k] >= ndata) { lg("FAIL: pointer argument out of range"); ExitProcess(2); }
                args[k] = (mask >> k) & 1 ? (unsigned long)(ULONG_PTR)(data + c[k]) : c[k];
            }
            c += n;
            call_std(fns[fn], args, n);
            ncalls++;
        } else if (op == OP_CW) {
            fpu_set((unsigned short)*c++);
        } else if (op == OP_READ) {
            unsigned long hd[8];
            unsigned short cw = fpu_cw();
            int ok;
            hd[0] = 0x31304452UL;              /* 'RD01' */
            hd[6] = c[6];                      /* id */
            hd[1] = c[0]; hd[2] = c[1]; hd[3] = c[2]; hd[4] = c[3]; hd[5] = c[4];
            if (hd[4] * hd[5] > 640 * 480) { lg("FAIL: READ too large"); break; }
            idle();
            ok = rd((int)hd[1], hd[2], hd[3], hd[4], hd[5], hd[4] * 2, px);
            fpu_set(cw);
            hd[7] = (unsigned long)ok;
            {
                unsigned long t = hd[6];       /* header: magic, id, buffer, x, y, w, h, ok */
                hd[6] = hd[5]; hd[5] = hd[4]; hd[4] = hd[3]; hd[3] = hd[2]; hd[2] = hd[1]; hd[1] = t;
            }
            WriteFile(rdf, hd, sizeof hd, &wr, NULL);
            WriteFile(rdf, px, hd[5] * hd[6] * 2, &wr, NULL);
            nreads++;
            c += 7;
        } else if (op == OP_MARK) {
            lg("mark %lu calls=%lu reads=%lu cw=%04x", c[0], ncalls, nreads, (unsigned)fpu_cw());
            c++;
        } else if (op == OP_END) {
            break;
        } else {
            lg("FAIL: unknown op %lu at word %lu", op, (unsigned long)(c - 1 - cmds));
            break;
        }
    }
    CloseHandle(rdf);
    lg("calls=%lu reads=%lu", ncalls, nreads);
    {
        fv0 close = (fv0)GetProcAddress(glide, "_grSstWinClose@0");
        fv0 shut = (fv0)GetProcAddress(glide, "_grGlideShutdown@0");
        fpu_set(0x027F);
        if (close) close();
        if (shut) shut();
    }
    lg("closed");
    lg("done");
    CloseHandle(logf);
    ExitProcess(0);
}
