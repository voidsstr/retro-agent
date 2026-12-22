/* test_vcrsamp.c - the pure logic of vcrsamp.exe, the cross-process sampling
 * profiler (voodoo-cleanroom/tools/vcrsamp/vcrsamp.h, clean-room lane,
 * 2026-12-21).
 *
 * vcrsamp samples another process's busiest thread from outside - for the
 * titles fxprof.c (the ICD's in-process sampler) cannot see: UT99, Unreal
 * Gold and Deus Ex on Glide, System Shock 2 through ddglide, the D3D titles
 * on the vcr-kmd HAL - and writes fxprof's profile and RGLSTK1 .stk files so
 * scripts/benchmarks/icdprof.py reads them unchanged. Every decision that is
 * not a Win32 call lives in vcrsamp.h, which this test includes:
 *
 * - the command line (Microsoft C runtime splitting rules) and the options,
 *   with every refusal (a tool that "succeeds" on a typo profiles nothing);
 * - the busiest-thread choice from CPU-time deltas;
 * - the EBP-chain walk over a copy of the target's stack: fxprof.c
 *   stk_record's rules (a whole word inside [ESP, StackBase), frames climb
 *   strictly up, the frame whose saved EBP goes down still gives its return
 *   address), plus reads past the copy, cycles, a chain running off the
 *   stack, a misaligned ESP;
 * - the histogram (fxprof.c prof_add's hash and probe limit), the module
 *   list (icdprof.py mod_of's lookup, gaps, a base reused by another DLL),
 *   frame bucketing, and the profile / .stk writers, zero samples included.
 */
#include <string.h>
#include <stdlib.h>
#include "munit.h"
#include "../../voodoo-cleanroom/tools/vcrsamp/vcrsamp.h"

/* ---- command line ------------------------------------------------------- */

static int split(const char *cmd, char **argv, char *buf, size_t bufsz)
{
   return vs_split_cmdline(cmd, buf, bufsz, argv, 32);
}

TEST(t_split_plain)
{
   char buf[512], *av[32];
   int n = split("C:\\vcr\\vcrsamp.exe UnrealTournament.exe  C:\\vcr\\p.txt\t--wait 300", av, buf,
                 sizeof(buf));
   CHECK_EQ_I(n, 5);
   CHECK(!strcmp(av[0], "C:\\vcr\\vcrsamp.exe"), "argv[0]");
   CHECK(!strcmp(av[1], "UnrealTournament.exe"), "argv[1]");
   CHECK(!strcmp(av[2], "C:\\vcr\\p.txt"), "a backslash not before a quote is literal");
   CHECK(!strcmp(av[3], "--wait"), "tab separates");
   CHECK(!strcmp(av[4], "300"), "argv[4]");
}

TEST(t_split_quotes_and_backslashes)
{
   char buf[512], *av[32];
   /* quoted program name keeps its spaces and its backslashes */
   int n = split("\"C:\\Program Files\\v\\vcrsamp.exe\" \"Unreal Tournament.exe\" a\"b c\"d", av,
                 buf, sizeof(buf));
   CHECK_EQ_I(n, 3);
   CHECK(!strcmp(av[0], "C:\\Program Files\\v\\vcrsamp.exe"), "quoted program name");
   CHECK(!strcmp(av[1], "Unreal Tournament.exe"), "a quoted argument");
   CHECK(!strcmp(av[2], "ab cd"), "a quoted part inside an argument");
   /* 2n backslashes + quote: n backslashes, the quote groups; 2n+1: a literal quote */
   n = split("x a\\\\\"b c\" d\\\"e f\\\\\\\"g", av, buf, sizeof(buf));
   CHECK_EQ_I(n, 4);
   CHECK(!strcmp(av[1], "a\\b c"), "2 backslashes + quote -> 1 backslash, grouping");
   CHECK(!strcmp(av[2], "d\"e"), "1 backslash + quote -> a literal quote");
   CHECK(!strcmp(av[3], "f\\\"g"), "3 backslashes + quote -> backslash and a literal quote");
   /* "" inside a group is a literal quote; an empty quoted argument is an argument */
   n = split("x \"a\"\"b\" \"\" end  ", av, buf, sizeof(buf));
   CHECK_EQ_I(n, 4);
   CHECK(!strcmp(av[1], "a\"b"), "\"\" in a group");
   CHECK(!strcmp(av[2], ""), "an empty quoted argument");
   CHECK(!strcmp(av[3], "end"), "trailing spaces add nothing");
}

TEST(t_split_too_small)
{
   char buf[16], *av[32];
   CHECK_EQ_I(split("prog aaaaaaaaaaaaaaaaaaaaaaaaaaaa", av, buf, sizeof(buf)), -1);
   CHECK_EQ_I(vs_split_cmdline("p a b c", buf, sizeof(buf), av, 2), -1);
   CHECK_EQ_I(vs_split_cmdline("p a", buf, sizeof(buf), av, 2), 2);
}

/* ---- options ------------------------------------------------------------- */

static int parse(const char *cmd, vs_args *a, char *err)
{
   static char buf[1024];
   static char *av[32];
   int n = vs_split_cmdline(cmd, buf, sizeof(buf), av, 32);
   return vs_parse_args(n, av, a, err, 200);
}

TEST(t_args_defaults)
{
   vs_args a;
   char err[200];
   CHECK_EQ_I(parse("vcrsamp UnrealTournament.exe C:\\vcr\\p.txt", &a, err), 0);
   CHECK(!strcmp(a.target, "UnrealTournament.exe"), "target");
   CHECK(!strcmp(a.out, "C:\\vcr\\p.txt"), "out");
   CHECK_EQ_U(a.pid, 0);
   CHECK_EQ_U(a.wait_s, 0);
   CHECK_EQ_U(a.delay_s, 0);
   CHECK_EQ_U(a.secs, 30);
   CHECK_EQ_U(a.hz, 1000);
   CHECK_EQ_I(a.stack, 0);
   CHECK_EQ_I(a.thread_mode, VS_T_BUSIEST);
   CHECK_EQ_U(a.pick_ms, 1000);
   CHECK_EQ_U(a.bucket_ms, 1000);
   CHECK_EQ_U(a.chain, 8);
   CHECK_EQ_U(a.raw, 16);
   CHECK_EQ_U(a.snap, 4096);
   CHECK(a.log == NULL && a.stopfile == NULL, "no log, default stop file");
   CHECK_EQ_U(a.resume_tid, 0);
}

TEST(t_args_all)
{
   vs_args a;
   char err[200];
   CHECK_EQ_I(parse("v x.exe out.txt --wait 300 --delay 45 --secs 90 --hz 500 --stack "
                    "--thread first --new --pick-ms 2000 --bucket-ms 250 --chain 12 --raw 20 "
                    "--snap 8190 --log l.txt --quiet --stop-file s.flag", &a, err), 0);
   CHECK_EQ_U(a.pid, 0);
   CHECK_EQ_U(a.nth, 1);
   CHECK_EQ_U(a.wait_s, 300);
   CHECK_EQ_U(a.delay_s, 45);
   CHECK_EQ_U(a.secs, 90);
   CHECK_EQ_U(a.hz, 500);
   CHECK_EQ_I(a.stack, 1);
   CHECK_EQ_I(a.thread_mode, VS_T_FIRST);
   CHECK_EQ_I(a.newonly, 1);
   CHECK_EQ_U(a.pick_ms, 2000);
   CHECK_EQ_U(a.bucket_ms, 250);
   CHECK_EQ_U(a.chain, 12);
   CHECK_EQ_U(a.raw, 20);
   CHECK_EQ_U(a.snap, 8192);            /* rounded up to whole words */
   CHECK(!strcmp(a.log, "l.txt") && !strcmp(a.stopfile, "s.flag"), "log, stop file");
   CHECK_EQ_I(a.quiet, 1);
   CHECK_EQ_I(parse("v 1234 out.txt --secs 5", &a, err), 0);
   CHECK_EQ_U(a.pid, 1234);
   CHECK_EQ_I(a.newonly, 0);
   CHECK_EQ_I(parse("v x.exe o --nth 3", &a, err), 0);   /* --nth implies --new */
   CHECK_EQ_U(a.nth, 3);
   CHECK_EQ_I(a.newonly, 1);
   CHECK_EQ_I(parse("v x.exe o --nth 1", &a, err), 0);   /* the first: no --new implied */
   CHECK_EQ_I(a.newonly, 0);
   CHECK_EQ_I(parse("v x.exe o --thread 0x1a4", &a, err), 0);
   CHECK_EQ_I(a.thread_mode, VS_T_TID);
   CHECK_EQ_U(a.tid, 0x1a4);
   CHECK_EQ_I(parse("v x.exe o --thread BUSIEST", &a, err), 0);
   CHECK_EQ_I(a.thread_mode, VS_T_BUSIEST);
   CHECK_EQ_I(parse("v --resume 2044", &a, err), 0);
   CHECK_EQ_U(a.resume_tid, 2044);
   CHECK_EQ_I(parse("v --help", &a, err), 0);
   CHECK_EQ_I(a.help, 1);
}

TEST(t_args_refusals)
{
   vs_args a;
   char err[200];
   static const char *bad[] = {
      "v",                                       /* nothing */
      "v x.exe",                                 /* no out path */
      "v x.exe o extra",                         /* three positionals */
      "v x.exe o --bogus",                       /* unknown option */
      "v x.exe o --secs",                        /* no value */
      "v x.exe o --secs 0",                      /* below range */
      "v x.exe o --secs 3601",                   /* above range */
      "v x.exe o --secs -5",                     /* a sign */
      "v x.exe o --secs 10s",                    /* trailing junk */
      "v x.exe o --hz 1001",
      "v x.exe o --hz 99999999999",              /* overflow */
      "v x.exe o --thread 0",                    /* tid 0 is no thread */
      "v x.exe o --thread busy",
      "v x.exe o --pick-ms 10",
      "v x.exe o --chain 33",
      "v x.exe o --raw 65",
      "v x.exe o --snap 32",
      "v x.exe o --snap 64 --raw 17",            /* the copy cannot hold the raw words */
      "v x.exe o --secs 3600 --bucket-ms 1",     /* 3.6 M frames */
      "v 0 o",                                   /* pid 0 */
      "v --resume 12 x.exe",                     /* resume takes nothing else */
      "v --resume 0",
      "v x.exe o --log \"\"",                    /* an empty value */
      "v x.exe o --nth 0",                       /* there is no 0th instance */
      "v x.exe o --nth 1001",
      "v 1234 o --nth 2",                        /* a pid names one process */
      "v 1234 o --new",
   };
   unsigned i;
   for (i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
      err[0] = '\0';
      if (parse(bad[i], &a, err) != 1 || !err[0])
         fprintf(stderr, "    (accepted: %s)\n", bad[i]);
      CHECK(parse(bad[i], &a, err) == 1 && err[0], "a bad command line is refused with a reason");
   }
   parse("v x.exe o --secs 0", &a, err);
   CHECK(strstr(err, "--secs") && strstr(err, "1..3600"), "the reason names the option and range");
   /* the frame bound is exactly 262144 frames */
   CHECK_EQ_I(parse("v x.exe o --secs 262 --bucket-ms 1", &a, err), 0);
   CHECK_EQ_I(parse("v x.exe o --secs 263 --bucket-ms 1", &a, err), 1);
}

TEST(t_name_matches)
{
   CHECK(vs_name_matches("UnrealTournament.exe", "unrealtournament.EXE"), "case-insensitive");
   CHECK(vs_name_matches("C:\\Games\\UT\\System\\UnrealTournament.exe", "UnrealTournament.exe"),
         "an image path");
   CHECK(vs_name_matches("DeusEx.exe", "C:\\Games\\DeusEx\\System\\deusex.exe"), "a wanted path");
   CHECK(vs_name_matches("Unreal.exe", "unreal"), "no extension: .exe implied");
   CHECK(!vs_name_matches("Unreal.exe", "unreal.dll"), "another extension");
   CHECK(!vs_name_matches("UnrealEd.exe", "unreal"), "a prefix is not a match");
   CHECK(!vs_name_matches("Unreal.exe", "UnrealTournament"), "a longer name");
   CHECK(!vs_name_matches("Unreal.exe", ""), "empty");
   CHECK(!vs_name_matches("Unreal.exe", "C:\\"), "a directory");
   CHECK(vs_all_digits("1234") && !vs_all_digits("12a") && !vs_all_digits(""), "pid detection");
}

/* ---- the thread choice --------------------------------------------------- */

static vs_thread th(uint32_t tid, uint64_t created, uint64_t c0, uint64_t c1, int h0, int h1)
{
   vs_thread t;
   t.tid = tid;
   t.created = created;
   t.cpu0 = c0;
   t.cpu1 = c1;
   t.have0 = (uint8_t) h0;
   t.have1 = (uint8_t) h1;
   return t;
}

TEST(t_pick_busiest)
{
   vs_thread t[5];
   unsigned idx = 99;
   t[0] = th(100, 10, 5000000, 5100000, 1, 1);   /* main: 10 ms */
   t[1] = th(104, 20, 1000, 9001000, 1, 1);       /* render: 900 ms - busiest */
   t[2] = th(108, 30, 0, 0, 1, 1);                /* idle */
   t[3] = th(112, 40, 0, 99999999, 1, 0);         /* exited in the window: never */
   t[4] = th(116, 50, 0, 300000, 0, 1);           /* born in the window: 30 ms */
   CHECK_EQ_I(vs_pick_thread(t, 5, VS_T_BUSIEST, 0, &idx), VS_PICK_OK);
   CHECK_EQ_U(t[idx].tid, 104);
   CHECK_EQ_U(vs_thread_delta(&t[3]), 0);
   CHECK_EQ_U(vs_thread_delta(&t[4]), 300000);
   CHECK_EQ_I(vs_pick_thread(t, 5, VS_T_FIRST, 0, &idx), VS_PICK_OK);
   CHECK_EQ_U(t[idx].tid, 100);
   CHECK_EQ_I(vs_pick_thread(t, 5, VS_T_TID, 108, &idx), VS_PICK_OK);
   CHECK_EQ_U(idx, 2);
   CHECK_EQ_I(vs_pick_thread(t, 5, VS_T_TID, 112, &idx), VS_PICK_NOTID);   /* gone */
   CHECK_EQ_I(vs_pick_thread(t, 5, VS_T_TID, 999, &idx), VS_PICK_NOTID);
}

/* --nth: instances are numbered in the order first seen; a pid Windows reused
 * later is a new instance; a full list counts what it lost and numbers nothing */
TEST(t_seen_nth)
{
   vs_inst v[3], look[4];
   vs_seen sn;
   vs_seen_init(&sn, v, 3);
   CHECK_EQ_U(vs_seen_note(&sn, 100, 5000), 1);
   CHECK_EQ_U(vs_seen_note(&sn, 100, 5000), 1);        /* the same one, seen again */
   CHECK_EQ_U(vs_seen_note(&sn, 200, 6000), 2);
   CHECK_EQ_U(vs_seen_note(&sn, 100, 9000), 3);        /* pid 100 reused: a new instance */
   CHECK_EQ_U(sn.n, 3);
   CHECK_EQ_U(vs_seen_note(&sn, 300, 9500), 0);        /* full */
   CHECK_EQ_U(sn.lost, 1);
   CHECK_EQ_U(vs_seen_note(&sn, 200, 6000), 2);        /* a known one still answers when full */
   /* one look's new ones, oldest first, equal times by pid */
   look[0].pid = 9; look[0].created = 30;
   look[1].pid = 7; look[1].created = 10;
   look[2].pid = 8; look[2].created = 30;
   look[3].pid = 5; look[3].created = 20;
   vs_inst_sort(look, 4);
   CHECK(look[0].pid == 7 && look[1].pid == 5 && look[2].pid == 8 && look[3].pid == 9,
         "sorted by creation time, then pid");
   vs_inst_sort(look, 0);                               /* nothing to sort is no fault */
}

TEST(t_pick_ties_idle_none)
{
   vs_thread t[3];
   unsigned idx = 99;
   /* equal deltas: the earliest created wins, whatever the order */
   t[0] = th(300, 70, 0, 500, 1, 1);
   t[1] = th(200, 60, 100, 600, 1, 1);
   t[2] = th(400, 80, 0, 400, 1, 1);
   CHECK_EQ_I(vs_pick_thread(t, 3, VS_T_BUSIEST, 0, &idx), VS_PICK_OK);
   CHECK_EQ_U(t[idx].tid, 200);
   /* nobody used CPU: IDLE, pointing at the first thread for the message */
   t[0] = th(300, 70, 50, 50, 1, 1);
   t[1] = th(200, 60, 60, 60, 1, 1);
   t[2] = th(400, 80, 90, 80, 1, 1);           /* a clock that went backwards: 0 */
   CHECK_EQ_I(vs_pick_thread(t, 3, VS_T_BUSIEST, 0, &idx), VS_PICK_IDLE);
   CHECK_EQ_U(t[idx].tid, 200);
   CHECK_EQ_I(vs_pick_thread(t, 0, VS_T_BUSIEST, 0, &idx), VS_PICK_NONE);
   t[0] = th(300, 70, 0, 9, 1, 0);
   CHECK_EQ_I(vs_pick_thread(t, 1, VS_T_FIRST, 0, &idx), VS_PICK_NONE);
}

/* ---- the stack walk ------------------------------------------------------ */

/* a fake target stack: words at [STK_LO, STK_HI) */
#define STK_LO 0x0012e000u
#define STK_HI 0x00130000u
static uint8_t g_mem[STK_HI - STK_LO];
static unsigned g_reads, g_fail_at;

static void poke(uint32_t addr, uint32_t v)
{
   vs_put_le32(&g_mem[addr - STK_LO], v);
}

static int fake_read(void *ctx, uint32_t addr, void *dst, uint32_t len)
{
   (void) ctx;
   g_reads++;
   if (g_fail_at && addr == g_fail_at)
      return 0;
   if (addr < STK_LO || addr + len > STK_HI || addr + len < addr)
      return 0;
   memcpy(dst, &g_mem[addr - STK_LO], len);
   return 1;
}

static vs_snap snap_at(uint32_t esp, uint32_t len)
{
   vs_snap s;
   s.base = esp;
   s.len = len;
   s.buf = &g_mem[esp - STK_LO];
   return s;
}

/* main -> level1 -> level2 -> spin, frames 0x40 apart above ESP */
static void build_chain(uint32_t esp)
{
   uint32_t i;
   memset(g_mem, 0, sizeof(g_mem));
   for (i = 0; i < 16; i++)
      poke(esp + 4 * i, 0xA0000000u + i);         /* the words at ESP */
   poke(esp + 0x40, esp + 0x80);  poke(esp + 0x44, 0x00401111u);   /* spin's frame -> level2 */
   poke(esp + 0x80, esp + 0xc0);  poke(esp + 0x84, 0x00402222u);   /* level2 -> level1 */
   poke(esp + 0xc0, esp + 0x100); poke(esp + 0xc4, 0x00403333u);   /* level1 -> main */
   poke(esp + 0x100, 0);          poke(esp + 0x104, 0x7c816fd7u);  /* main -> kernel32, outermost */
}

TEST(t_low_cpu)
{
   /* 2 % of a 1000 ms window is 20 ms = 200000 x 100 ns */
   CHECK(vs_low_cpu(0, 1000), "no CPU at all is low");
   CHECK(vs_low_cpu(199999, 1000), "just under 20 ms of 1000 is low");
   CHECK(!vs_low_cpu(200000, 1000), "exactly 2 % is not low");
   CHECK(!vs_low_cpu(10000000, 1000), "a whole CPU is not low");
   CHECK(vs_low_cpu(100000, 1000), "Wine's 10 ms tick in 1 s (1 %) is low");
   CHECK(!vs_low_cpu(100000, 50), "10 ms in a 50 ms window (20 %) is not low");
   CHECK(!vs_low_cpu(0xFFFFFFFFull, 60000), "429 s of CPU in 60 s: no overflow, not low");
}

TEST(t_walk_whole_chain)
{
   uint32_t esp = 0x0012f000u, chain[8], raw[16];
   vs_snap s;
   vs_walk_out w;
   build_chain(esp);
   s = snap_at(esp, 4096);
   CHECK(vs_stack_ok(esp, STK_LO, STK_HI), "ESP on the stack");
   g_reads = 0;
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK_EQ_U(w.nchain, 4);
   CHECK_EQ_I(w.stop, VS_WALK_DOWN);             /* saved EBP 0: the outermost frame */
   CHECK_EQ_U(chain[0], 0x00401111u);
   CHECK_EQ_U(chain[1], 0x00402222u);
   CHECK_EQ_U(chain[2], 0x00403333u);
   CHECK_EQ_U(chain[3], 0x7c816fd7u);           /* its return address is still kept */
   CHECK_EQ_U(chain[4], 0);
   CHECK_EQ_U(w.nraw, 16);
   CHECK_EQ_U(raw[0], 0xA0000000u);
   CHECK_EQ_U(raw[15], 0xA000000Fu);
   CHECK_EQ_U(w.reads, 0);
   CHECK_EQ_U(g_reads, 0);
   /* depth: the chain stops at the slots there are */
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 2, raw, 4, &w);
   CHECK_EQ_U(w.nchain, 2);
   CHECK_EQ_I(w.stop, VS_WALK_DEPTH);
   CHECK_EQ_U(w.nraw, 4);
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 0, raw, 0, &w);
   CHECK(w.nchain == 0 && w.nraw == 0 && w.stop == VS_WALK_DEPTH, "nothing asked, nothing read");
}

TEST(t_walk_cycles_and_downward)
{
   uint32_t esp = 0x0012f000u, chain[8], raw[4];
   vs_snap s;
   vs_walk_out w;
   build_chain(esp);
   poke(esp + 0x80, esp + 0x40);                 /* level2's saved EBP points back down */
   s = snap_at(esp, 4096);
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 8, raw, 4, &w);
   CHECK_EQ_U(w.nchain, 2);
   CHECK_EQ_I(w.stop, VS_WALK_DOWN);
   CHECK_EQ_U(chain[1], 0x00402222u);
   poke(esp + 0x80, esp + 0x80);                 /* a frame pointing at itself */
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 8, raw, 4, &w);
   CHECK_EQ_U(w.nchain, 2);
   CHECK_EQ_I(w.stop, VS_WALK_DOWN);
}

TEST(t_walk_off_the_stack)
{
   uint32_t esp = 0x0012f000u, chain[8], raw[16];
   vs_snap s;
   vs_walk_out w;
   build_chain(esp);
   s = snap_at(esp, 4096);
   /* EBP below ESP: no live frame there */
   vs_walk(esp, esp - 0x10, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK(w.nchain == 0 && w.stop == VS_WALK_OUT, "EBP below ESP");
   /* a misaligned EBP */
   vs_walk(esp, esp + 0x42, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK(w.nchain == 0 && w.stop == VS_WALK_OUT, "misaligned EBP");
   /* a chain that runs past StackBase: the frame whose return address would
      be the last word is still inside, the one after is not */
   poke(esp + 0xc0, STK_HI - 8);
   poke(STK_HI - 8, STK_HI - 4);                  /* saved EBP -> one word below the base */
   poke(STK_HI - 4, 0x00405555u);
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK_EQ_U(w.nchain, 4);                       /* 3 + the frame at STK_HI - 8 */
   CHECK_EQ_I(w.stop, VS_WALK_OUT);               /* STK_HI - 4 + 4 is the base: out */
   CHECK_EQ_U(chain[3], 0x00405555u);
   /* EBP past StackBase */
   vs_walk(esp, STK_HI + 0x100, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK(w.nchain == 0 && w.stop == VS_WALK_OUT, "EBP above StackBase");
   /* a wrap-around EBP */
   vs_walk(esp, 0xFFFFFFFCu, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK(w.nchain == 0 && w.stop == VS_WALK_OUT, "EBP at the top of the address space");
}

TEST(t_walk_raw_bounds_and_misaligned_esp)
{
   uint32_t chain[8], raw[16];
   vs_snap s;
   vs_walk_out w;
   uint32_t esp = STK_HI - 12;                   /* three words left on the stack */
   build_chain(0x0012f000u);
   poke(STK_HI - 12, 0x11u);
   poke(STK_HI - 8, 0x22u);
   poke(STK_HI - 4, 0x33u);
   s = snap_at(esp, vs_snap_len(esp, STK_HI, 4096));
   CHECK_EQ_U(s.len, 12);
   vs_walk(esp, 0, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK_EQ_U(w.nraw, 3);                        /* never past StackBase */
   CHECK(raw[2] == 0x33u && raw[3] == 0, "the rest stays zero");
   /* a copy shorter than the words asked for */
   esp = 0x0012f000u;
   build_chain(esp);
   s = snap_at(esp, 8);
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK_EQ_U(w.nraw, 2);
   CHECK_EQ_U(w.nchain, 4);                      /* the chain was read past the copy */
   CHECK_EQ_U(w.reads, 4);
   /* a misaligned ESP: fxprof reads no words at it; the chain still walks */
   s = snap_at(esp + 2, 4094);
   vs_walk(esp + 2, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK_EQ_U(w.nraw, 0);
   CHECK_EQ_U(w.nchain, 4);
}

TEST(t_walk_reads_past_the_copy)
{
   uint32_t esp = 0x0012f000u, chain[8], raw[16];
   vs_snap s;
   vs_walk_out w;
   build_chain(esp);
   /* the copy ends inside level2's frame: its saved EBP is in, its return address is not */
   s = snap_at(esp, 0x84);
   g_reads = 0;
   g_fail_at = 0;
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK_EQ_U(w.nchain, 4);
   CHECK_EQ_U(w.reads, 3);                       /* level2, level1, main */
   CHECK_EQ_U(chain[3], 0x7c816fd7u);
   /* a read that fails ends the chain there */
   g_fail_at = esp + 0xc0;
   vs_walk(esp, esp + 0x40, STK_HI, &s, fake_read, NULL, chain, 8, raw, 16, &w);
   CHECK_EQ_U(w.nchain, 2);
   CHECK_EQ_I(w.stop, VS_WALK_READ);
   CHECK_EQ_U(chain[2], 0);
   g_fail_at = 0;
   /* no reader at all: the same */
   vs_walk(esp, esp + 0x40, STK_HI, &s, NULL, NULL, chain, 8, raw, 16, &w);
   CHECK_EQ_U(w.nchain, 1);
   CHECK_EQ_I(w.stop, VS_WALK_READ);
}

TEST(t_stack_ok_and_snap_len)
{
   CHECK(vs_stack_ok(0x12f000u, 0x12e000u, 0x130000u), "inside");
   CHECK(vs_stack_ok(0x12e000u, 0x12e000u, 0x130000u), "ESP at StackLimit");
   CHECK(!vs_stack_ok(0x12dffcu, 0x12e000u, 0x130000u), "ESP below StackLimit: the guard page");
   CHECK(!vs_stack_ok(0x130000u, 0x12e000u, 0x130000u), "ESP at StackBase");
   CHECK(!vs_stack_ok(0x12f000u, 0x130000u, 0x12e000u), "base below limit");
   CHECK(!vs_stack_ok(0x12f000u, 0x130000u, 0x130000u), "an empty stack");
   CHECK(!vs_stack_ok(0x0100000u, 0x0010000u, 0x4100000u), "over 64 MB is not a stack");
   CHECK(vs_stack_ok(0x0100000u, 0x0010000u, 0x4010000u), "64 MB is");
   CHECK_EQ_U(vs_snap_len(0x12f000u, 0x130000u, 4096), 4096);
   CHECK_EQ_U(vs_snap_len(0x12f800u, 0x130000u, 4096), 2048);
   CHECK_EQ_U(vs_snap_len(0x12fff2u, 0x130000u, 4096), 12);   /* whole words */
   CHECK_EQ_U(vs_snap_len(0x130004u, 0x130000u, 4096), 0);
   /* A stack deeper than the copy: the clamp is all that keeps ReadProcessMemory inside the
    * static 64 KB g_snapbuf (vcrsamp.c stack_copy). Without it n = StackBase - ESP, up to 64 MB,
    * written over vcrsamp's .bss while the game's thread is suspended. */
   CHECK_EQ_U(vs_snap_len(0x120000u, 0x130000u, 4096), 4096);
   CHECK_EQ_U(vs_snap_len(0x100000u, 0x130000u, 65536), 65536);
   CHECK_EQ_U(vs_snap_len(0x0010000u, 0x4010000u, 65536), 65536);   /* a 64 MB stack */
}

/* ---- histogram ------------------------------------------------------------ */

TEST(t_hist_counts_and_hash)
{
   static uint32_t e[1u << 16], c[1u << 16];
   vs_hist h;
   vs_row rows[8];
   uint32_t n;
   vs_hist_init(&h, e, c, 16);
   /* fxprof.c: h = (eip * 2654435761u) >> 16 */
   CHECK_EQ_U(vs_hist_slot(&h, 0x00401234u), (uint32_t) (0x00401234u * 2654435761u) >> 16);
   vs_hist_add(&h, 0x00401234u);
   vs_hist_add(&h, 0x00401234u);
   vs_hist_add(&h, 0x10002000u);
   vs_hist_add(&h, 0);
   vs_hist_add(&h, 0x00401234u);
   CHECK_EQ_U(h.samples, 5);
   CHECK_EQ_U(h.zero, 1);
   CHECK_EQ_U(h.dropped, 0);
   CHECK_EQ_U(c[vs_hist_slot(&h, 0x00401234u)], 3);
   n = vs_hist_rows(&h, rows, 8);
   CHECK_EQ_U(n, 2);
   CHECK(rows[0].eip == 0x00401234u && rows[0].cnt == 3, "most samples first");
   CHECK(rows[1].eip == 0x10002000u && rows[1].cnt == 1, "then the rest");
}

TEST(t_hist_full_drops)
{
   uint32_t e[16], c[16], i;
   vs_hist h;
   vs_hist_init(&h, e, c, 4);
   for (i = 1; i <= 16; i++)
      vs_hist_add(&h, i * 0x1000u);
   CHECK_EQ_U(h.dropped, 0);
   vs_hist_add(&h, 0x99000u);                    /* no slot left anywhere */
   vs_hist_add(&h, 0x1000u);                     /* a known address still counts */
   CHECK_EQ_U(h.dropped, 1);
   CHECK_EQ_U(h.samples, 18);
}

TEST(t_rows_sorted)
{
   vs_row r[7] = { { 5, 1 }, { 3, 9 }, { 9, 9 }, { 1, 1 }, { 7, 4 }, { 2, 9 }, { 8, 0 } };
   unsigned i;
   vs_sort_rows(r, 7);
   for (i = 0; i + 1 < 7; i++)
      CHECK(vs_row_before(&r[i], &r[i + 1]), "ordered: count down, then address up");
   CHECK(r[0].eip == 2 && r[1].eip == 3 && r[2].eip == 9 && r[3].eip == 7, "the top four");
   vs_sort_rows(r, 0);
   vs_sort_rows(r, 1);
}

/* ---- modules -------------------------------------------------------------- */

TEST(t_modules)
{
   static vs_mod mem[4];
   vs_modlist l;
   vs_mods_init(&l, mem, 4);
   CHECK(vs_mod_add(&l, 0x10000000u, 0x20000u, "C:\\Games\\UT\\System\\Engine.dll"), "add");
   CHECK(vs_mod_add(&l, 0x00400000u, 0x10000u, "C:\\Games\\UT\\System\\UnrealTournament.exe"), "add");
   CHECK(vs_mod_add(&l, 0x7c900000u, 0xb2000u, "C:\\WINDOWS\\system32\\ntdll.dll"), "add");
   CHECK_EQ_U(l.n, 3);
   CHECK(l.m[0].base < l.m[1].base && l.m[1].base < l.m[2].base, "sorted by base");
   CHECK_EQ_I(vs_mod_find(&l, 0x00400000u), 0);
   CHECK_EQ_I(vs_mod_find(&l, 0x0040ffffu), 0);
   CHECK_EQ_I(vs_mod_find(&l, 0x00410000u), -1);  /* the gap after the exe */
   CHECK_EQ_I(vs_mod_find(&l, 0x003fffffu), -1);  /* below every module */
   CHECK_EQ_I(vs_mod_find(&l, 0x10010000u), 1);
   CHECK_EQ_I(vs_mod_find(&l, 0x7c9b1fffu), 2);
   CHECK_EQ_I(vs_mod_find(&l, 0x7c9b2000u), -1);
   CHECK_EQ_I(vs_mod_find(&l, 0xffffffffu), -1);
   /* a refresh of the same module changes nothing but its size */
   CHECK(vs_mod_add(&l, 0x10000000u, 0x30000u, "c:\\games\\ut\\system\\ENGINE.DLL"), "refresh");
   CHECK_EQ_U(l.n, 3);
   CHECK_EQ_U(l.conflicts, 0);
   CHECK_EQ_I(vs_mod_find(&l, 0x1002ffffu), 1);
   /* another DLL at a reused base: the newer wins, and it is counted */
   CHECK(vs_mod_add(&l, 0x10000000u, 0x8000u, "C:\\x\\Other.dll"), "replace");
   CHECK_EQ_U(l.conflicts, 1);
   CHECK(!strcmp(l.m[1].path, "C:\\x\\Other.dll"), "the newer path");
   /* size 0 still holds its base address */
   CHECK(vs_mod_add(&l, 0x20000000u, 0, "odd\r\nname.dll"), "add size 0");
   CHECK_EQ_I(vs_mod_find(&l, 0x20000000u), 2);
   CHECK_EQ_I(vs_mod_find(&l, 0x20000001u), -1);
   CHECK(!strcmp(l.m[2].path, "odd??name.dll"), "no line break survives in a path");
   /* full */
   CHECK(!vs_mod_add(&l, 0x30000000u, 0x1000u, "late.dll"), "no room");
   CHECK_EQ_U(l.full, 1);
   CHECK(vs_mod_add(&l, 0x7c900000u, 0xb2000u, "C:\\WINDOWS\\system32\\ntdll.dll"),
         "a known module still refreshes when the list is full");
   /* a missing path is "?" */
   vs_mods_init(&l, mem, 4);
   vs_mod_add(&l, 0x1000u, 0x1000u, "");
   vs_mod_add(&l, 0x3000u, 0x1000u, NULL);
   CHECK(!strcmp(l.m[0].path, "?") && !strcmp(l.m[1].path, "?"), "no path -> ?");
}

/* ---- frames ----------------------------------------------------------------- */

TEST(t_buckets)
{
   uint32_t d[8], recs[3 * 4];
   CHECK_EQ_U(vs_bucket_of(0, 1000), 0);
   CHECK_EQ_U(vs_bucket_of(999999, 1000), 0);
   CHECK_EQ_U(vs_bucket_of(1000000, 1000), 1);
   CHECK_EQ_U(vs_bucket_of(2500000, 250), 10);
   CHECK_EQ_U(vs_bucket_count(0, 1000), 0);
   CHECK_EQ_U(vs_bucket_count(1, 1000), 1);
   CHECK_EQ_U(vs_bucket_count(3000000, 1000), 3);
   CHECK_EQ_U(vs_bucket_count(3000001, 1000), 4);
   CHECK_EQ_U(vs_bucket_count((uint64_t) 3600 * 1000000u, 1), VS_FRAMES_MAX);
   vs_bucket_durs(d, 4, 3250000, 1000);
   CHECK(d[0] == 1000000 && d[1] == 1000000 && d[2] == 1000000, "whole slices");
   CHECK_EQ_U(d[3], 250000);                     /* the last: what remained */
   CHECK_EQ_U((uint64_t) d[0] + d[1] + d[2] + d[3], 3250000);
   vs_bucket_durs(d, 3, 3000000, 1000);
   CHECK_EQ_U(d[2], 1000000);
   /* frames one past the end fold into the last */
   recs[0] = 0; recs[4] = 2; recs[8] = 3;
   CHECK_EQ_U(vs_frames_clamp(recs, 3, 4, 3), 1);
   CHECK(recs[0] == 0 && recs[4] == 2 && recs[8] == 2, "folded");
   CHECK_EQ_U(vs_frames_clamp(recs, 3, 4, 0), 0);
}

/* ---- writers ---------------------------------------------------------------- */

static void prof_info(vs_prof_info *in)
{
   in->idle = 2;
   in->pid = 1868;
   in->tid = 1872;
   in->exe = "Unreal Tournament.exe";
   in->pick = "busiest";
   in->end = "secs";
   in->hz = 1000;
   in->bucket_ms = 1000;
   in->ticks = 9000;
   in->wall_ms = 9012;
}

TEST(t_profile_zero_samples)
{
   static char mem[4096];
   static uint32_t e[16], c[16];
   static vs_mod mm[4];
   vs_buf b;
   vs_hist h;
   vs_modlist l;
   vs_prof_info in;
   vs_stk_info st;
   prof_info(&in);
   vs_hist_init(&h, e, c, 4);
   vs_mods_init(&l, mm, 4);
   vs_mod_add(&l, 0x00400000u, 0x10000u, "C:\\Games\\UT\\System\\UnrealTournament.exe");
   st.on = 1;
   st.path = "C:\\vcr\\p.txt.stk";
   st.records = 0;
   st.frames = 0;
   st.dropped = 0;
   st.chain = 8;
   st.raw = 16;
   vs_buf_init(&b, mem, sizeof(mem));
   CHECK_EQ_I(vs_write_profile(&b, &in, &h, NULL, 0, &l, NULL, &st), 0);
   CHECK(!b.overflow, "fits");
   CHECK(!strcmp(mem,
         "# retrogl fxprof v1 samples=0 idle=2 dropped=0 src=vcrsamp v=1 pid=1868 tid=1872 "
         "exe=Unreal_Tournament.exe pick=busiest hz=1000 bucket_ms=1000 ticks=9000 wall_ms=9012 "
         "end=secs\n"
         "# mod 00400000 00010000 C:\\Games\\UT\\System\\UnrealTournament.exe\n"
         "# stk C:\\vcr\\p.txt.stk records=0 frames=0 dropped=0 chain=8 raw=16\n"),
         "a profile with no samples is still a whole profile");
}

TEST(t_profile_rows_info_overflow)
{
   static char mem[4096];
   static uint32_t e[16], c[16];
   static vs_mod mm[4];
   vs_buf b;
   vs_hist h;
   vs_modlist l;
   vs_prof_info in;
   vs_row rows[16];
   uint32_t n;
   prof_info(&in);
   vs_hist_init(&h, e, c, 4);
   vs_mods_init(&l, mm, 4);
   vs_mod_add(&l, 0x10000000u, 0x20000u, "C:\\G\\System\\Engine.dll");
   vs_hist_add(&h, 0x10001000u);
   vs_hist_add(&h, 0x10001000u);
   vs_hist_add(&h, 0x00ab0010u);                 /* in no module */
   vs_hist_add(&h, 0);
   n = vs_hist_rows(&h, rows, 16);
   vs_buf_init(&b, mem, sizeof(mem));
   CHECK_EQ_I(vs_write_profile(&b, &in, &h, rows, n, &l,
                               "# vcrsamp thread 1872 cpu_ms=990 picked\n# vcrsamp end=secs", NULL), 0);
   CHECK(strstr(mem, "samples=4 idle=2 dropped=0") != NULL, "header counts");
   CHECK(strstr(mem, "\n# vcrsamp thread 1872 cpu_ms=990 picked\n# vcrsamp end=secs\n"
                     "00000000 1 00000000 ?\n10001000 2 10000000 C:\\G\\System\\Engine.dll\n"
                     "00ab0010 1 00000000 ?\n# mod 10000000 00020000 C:\\G\\System\\Engine.dll\n")
         != NULL, "info, the zero row, rows by count, no-module rows, mods");
   CHECK(strstr(mem, "# stk") == NULL, "no stk line without --stack");
   /* an info line that icdprof would take for the header is refused */
   vs_buf_init(&b, mem, sizeof(mem));
   CHECK_EQ_I(vs_write_profile(&b, &in, &h, rows, n, &l, "# vcrsamp samples=3 idle=0 dropped=0", NULL), 1);
   CHECK(strstr(mem, "# vcrsamp") == NULL, "left out");
   CHECK(!vs_info_ok("vcrsamp not a comment"), "a line that is not a comment");
   CHECK(!vs_info_ok("# fine\nnot fine"), "the second line is not a comment");
   CHECK(vs_info_ok("# fine\n# also fine\n"), "comments");
   /* a buffer too small says so */
   {
      char tiny[40];
      vs_buf_init(&b, tiny, sizeof(tiny));
      vs_write_profile(&b, &in, &h, rows, n, &l, NULL, NULL);
      CHECK(b.overflow && b.len == sizeof(tiny) - 1 && tiny[b.len] == '\0', "overflow is flagged");
   }
}

TEST(t_stk_header_and_record)
{
   uint8_t h[40];
   uint32_t rec[4 + 3 + 2], chain[3] = { 0x401111u, 0x402222u, 0 }, raw[2] = { 7, 8 };
   vs_stk_header(h, 5, 9, 3, 2, 11);
   CHECK(!memcmp(h, "RGLSTK1\0", 8), "magic");
   CHECK_EQ_U(vs_le32(h + 8), 9);               /* 4 + chain + raw words */
   CHECK_EQ_U(vs_le32(h + 12), 5);
   CHECK_EQ_U(vs_le32(h + 16), 9);
   CHECK_EQ_U(vs_le32(h + 20), 3);
   CHECK_EQ_U(vs_le32(h + 24), 2);
   CHECK_EQ_U(vs_le32(h + 28), 11);
   CHECK(vs_le32(h + 32) == 0 && vs_le32(h + 36) == 0, "reserved");
   CHECK(h[8] == 9 && h[9] == 0, "little-endian");
   vs_stk_pack(rec, 4, 0x401000u, 0x12f000u, 0x12f040u, chain, 3, raw, 2);
   CHECK(rec[0] == 4 && rec[1] == 0x401000u && rec[2] == 0x12f000u && rec[3] == 0x12f040u, "head");
   CHECK(rec[4] == 0x401111u && rec[5] == 0x402222u && rec[6] == 0, "chain");
   CHECK(rec[7] == 7 && rec[8] == 8, "raw");
}

TEST(t_fmt)
{
   char m[128];
   vs_buf b;
   vs_buf_init(&b, m, sizeof(m));
   vs_fmt(&b, "%s|%u|%d|%d|%U|%x|%08x|%%|%q", "ab", 4294967295u, -17, 0,
          (uint64_t) 18446744073709551615ull, 0x1a4u, 0xbeefu);
   CHECK(!strcmp(m, "ab|4294967295|-17|0|18446744073709551615|1a4|0000beef|%|%q"), m);
   vs_buf_init(&b, m, sizeof(m));
   vs_fmt(&b, "%x %U trailing %", 0u, (uint64_t) 12);
   CHECK(!strcmp(m, "0 12 trailing %"), m);
   vs_buf_init(&b, m, sizeof(m));
   vs_put_word(&b, "a b=c\td");
   vs_putc(&b, '|');
   vs_put_word(&b, "");
   CHECK(!strcmp(m, "a_b_c_d|-"), m);
}

MUNIT_MAIN("vcrsamp pure logic", {
   RUN(t_split_plain);
   RUN(t_split_quotes_and_backslashes);
   RUN(t_split_too_small);
   RUN(t_args_defaults);
   RUN(t_args_all);
   RUN(t_args_refusals);
   RUN(t_name_matches);
   RUN(t_pick_busiest);
   RUN(t_seen_nth);
   RUN(t_pick_ties_idle_none);
   RUN(t_low_cpu);
   RUN(t_walk_whole_chain);
   RUN(t_walk_cycles_and_downward);
   RUN(t_walk_off_the_stack);
   RUN(t_walk_raw_bounds_and_misaligned_esp);
   RUN(t_walk_reads_past_the_copy);
   RUN(t_stack_ok_and_snap_len);
   RUN(t_hist_counts_and_hash);
   RUN(t_hist_full_drops);
   RUN(t_rows_sorted);
   RUN(t_modules);
   RUN(t_buckets);
   RUN(t_profile_zero_samples);
   RUN(t_profile_rows_info_overflow);
   RUN(t_stk_header_and_record);
   RUN(t_fmt);
})
