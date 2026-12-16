/*
 * retro_chat.c - Claude Code-style chat client for Win98/XP
 *
 * 0.18.2: /remember, /recall and /forget go to the brain, which keeps ONE
 * shared memory for every chat - every retro PC and the LAN party site's
 * admin chats - plus the fleet records, the host and the code
 * (scripts/knowledge, scripts/README-knowledge.md).
 *
 * 0.18.1: :model / /model <id> takes the id in any case and sends it
 * lower-cased, so a model's name typed as the server lists it
 * (rtx5090:qwen3:4b-instruct-2507-q4_K_M) works - every backend id is lower
 * case and the daemon's tag takes nothing else. 0.18.0 refused it.
 *
 * 0.18.0: Claude Code-style slash commands (/help /model /clear /new /btw
 * /stop /status /quit - the old :names still work), Esc interrupts the
 * running request, Tab completes a command, and the text is the fleet
 * theme's phosphor green (0,255,0 - the theme's TitleText/HilightText).
 *
 * 0.17.0: at start-up (and with :model) the user picks who answers - SPARK,
 * the RTX 5090 or Claude - the same choice the LAN party site's Chat tab gives.
 *
 * Connects to the local retro_agent (127.0.0.1:9898), authenticates,
 * and presents a Claude Code-like console UI:
 *
 *   ┌──────────────────────────────────────────┐
 *   │ assistant streamed text...               │
 *   │ (scrollback history)                     │
 *   ├──────────────────────────────────────────┤
 *   │ > user input prompt                      │
 *   └──────────────────────────────────────────┘
 *
 * The bottom line is the input box. Everything above scrolls as the log
 * grows. A background polling thread fetches new log content from the
 * agent and prints it above the input area without disturbing typing.
 *
 * Build (mingw cross-compile):
 *   i686-w64-mingw32-gcc -o retro_chat.exe retro_chat.c \
 *     -lws2_32 -lkernel32 -luser32 -static -Os -s \
 *     -DWINVER=0x0410 -D_WIN32_WINNT=0x0410 \
 *     -march=i586 -mtune=pentium3
 */

#include <winsock2.h>
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#ifndef RETRO_CHAT_VERSION
#define RETRO_CHAT_VERSION "0.0.0"
#endif

#define AGENT_HOST   "127.0.0.1"
#define AGENT_PORT   9898
#define AGENT_SECRET "retro-agent-secret"
#define WAIT_TIMEOUT_MS 30000   /* server-side LOG_WAIT timeout */
#define SPINNER_TICK_MS  500    /* local animation tick (no network) —
                                 * kept slow: fleet boxes go down to
                                 * Pentium-1 class and every console
                                 * repaint costs real CPU there */
#define RECONNECT_SLEEP_MS 1000 /* pause between reconnect attempts */
#define CONNECT_RETRY_MS  2000  /* startup wait-for-agent retry pace */
#define INPUT_MAX 1024

/* How long a reply may take before the connection is written off.
 *
 * frame_recv() had no bound at all, and PROMPT_PUSH runs on the INPUT thread:
 * an agent that accepted the connection but never answered (a wedged 9x
 * agent, one mid-way through an auto-update restart) froze typing - even
 * :quit - for good. Now every reply is waited for at most this long, after
 * which the socket is closed and re-opened. */
#define POLL_SLACK_MS     10000   /* a long-poll: its own timeout + this */
#define AUTH_TIMEOUT_MS   10000
#define CMD_TIMEOUT_MS    15000   /* PROMPT_PUSH, LOG_CLEAR */
#define PUSH_RETRY_MS     30000   /* keep re-trying an undelivered prompt */

static HANDLE g_hOut;
static HANDLE g_hIn;
static CRITICAL_SECTION g_console_cs;
static char g_input_buf[INPUT_MAX];
static int  g_input_len = 0;
static int  g_input_cursor = 0;   /* caret position within g_input_buf [0..len] */
static volatile int g_running = 1;
static DWORD g_log_offset = 0;

/* ---- command history (Up/Down recall) ----
 * Ring of recently committed prompts. g_hist_nav walks [0..count]; count means
 * "the live line being typed", which we stash in g_hist_live while browsing. */
#define HIST_MAX 64
static char g_hist[HIST_MAX][INPUT_MAX];
static int  g_hist_count = 0;            /* number of stored entries */
static int  g_hist_nav = 0;             /* current browse index (== count = live) */
static char g_hist_live[INPUT_MAX];     /* the in-progress line saved while browsing */

/* Subagent status — short string describing what the dev-box subagent
 * is currently doing (e.g. "EXEC dir C:\WINDOWS"). The status thread
 * polls STATUS_WAIT and updates these. The input area redraw renders
 * g_status above the spinner/prompt line when non-empty. */
#define STATUS_MAX 256
static char g_status_text[STATUS_MAX] = {0};
static volatile DWORD g_status_seq = 0;
static CRITICAL_SECTION g_status_cs;

/* ---- who answers (0.17.0+) ----
 * Picked at start-up (and again with :model): SPARK, the RTX 5090 or Claude -
 * the same three groups the LAN party site's Chat tab offers. Every prompt
 * goes out as "[[backend:<choice>]] <prompt>"; the host's chat daemon cuts the
 * tag off into the inbox file's "backend" field (exactly what the site's web
 * bridge writes) and the brain routes by it. "@<group>" names a group of the
 * brain's backends.json, anything else one backend id ("rtx5090:qwen3:14b").
 * An older daemon would pass the tag through as text, so the client and the
 * daemon ship together. */
#define BACKEND_MAX 80
typedef struct { const char *key; const char *tag; const char *name; const char *what; } BackendChoice;
static const BackendChoice BACKENDS[] = {
    { "1", "@spark",   "SPARK",    "DeepSeek on the SPARK laptop (the default)" },
    { "2", "@rtx5090", "RTX 5090", "a local model on the host's GPU" },
    { "3", "@claude",  "Claude",   "Claude (full coding/ops agent)" },
};
#define N_BACKENDS ((int)(sizeof(BACKENDS) / sizeof(BACKENDS[0])))
static char g_backend[BACKEND_MAX + 1] = "@spark";
static char g_backend_name[BACKEND_MAX + 1] = "SPARK";

/* ---- frame I/O ---- */

/* One buffer, ONE send. Two sends of a tiny frame are two segments, and with
 * Nagle on (this client never used to turn it off) the second one waited for
 * the agent's delayed ACK - up to ~200 ms on every single poll. */
static int frame_send(SOCKET s, const char *data, DWORD len)
{
    char stackbuf[512];
    char *buf = stackbuf;
    DWORD total = len + 4, sent = 0;

    if (total > sizeof(stackbuf)) {
        buf = (char *)malloc(total);
        if (!buf) return -1;
    }
    buf[0] = (char)(len & 0xFF);
    buf[1] = (char)((len >> 8) & 0xFF);
    buf[2] = (char)((len >> 16) & 0xFF);
    buf[3] = (char)((len >> 24) & 0xFF);
    if (len) memcpy(buf + 4, data, len);
    while (sent < total) {
        int n = send(s, buf + sent, (int)(total - sent), 0);
        if (n <= 0) break;
        sent += (DWORD)n;
    }
    if (buf != stackbuf) free(buf);
    return sent == total ? 0 : -1;
}

/* recv() at most len bytes, but give up (-1) once `deadline` (a GetTickCount
 * value) has passed with nothing to read. select() is safe on Win9x. */
static int recv_by(SOCKET s, char *buf, int len, DWORD deadline)
{
    fd_set r;
    struct timeval tv;
    DWORD now = GetTickCount();
    DWORD left = ((LONG)(deadline - now) > 0) ? deadline - now : 0;

    FD_ZERO(&r);
    FD_SET(s, &r);
    tv.tv_sec = (long)(left / 1000);
    tv.tv_usec = (long)((left % 1000) * 1000);
    if (select(0, &r, NULL, NULL, &tv) <= 0)
        return -1;                      /* timed out (or error) */
    return recv(s, buf, len, 0);
}

/* Receive one frame; the WHOLE frame must arrive within timeout_ms. */
static int frame_recv(SOCKET s, char **out_buf, DWORD *out_len, DWORD timeout_ms)
{
    BYTE hdr[4];
    int got = 0;
    DWORD len;
    char *buf;
    DWORD deadline = GetTickCount() + timeout_ms;

    while (got < 4) {
        int r = recv_by(s, (char *)hdr + got, 4 - got, deadline);
        if (r <= 0) return -1;
        got += r;
    }
    len = hdr[0] | (hdr[1] << 8) | (hdr[2] << 16) | ((DWORD)hdr[3] << 24);
    if (len > 4 * 1024 * 1024) return -1;

    buf = (char *)malloc(len + 1);
    if (!buf) return -1;
    got = 0;
    while ((DWORD)got < len) {
        int r = recv_by(s, buf + got, (int)(len - got), deadline);
        if (r <= 0) { free(buf); return -1; }
        got += r;
    }
    buf[len] = '\0';
    *out_buf = buf;
    *out_len = len;
    return 0;
}

/* ---- agent connection ---- */

static SOCKET agent_connect(void)
{
    SOCKET s;
    struct sockaddr_in addr;
    char auth[128];
    char *resp = NULL;
    DWORD resp_len = 0;

    s = socket(AF_INET, SOCK_STREAM, 0);
    if (s == INVALID_SOCKET) return INVALID_SOCKET;

    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons(AGENT_PORT);
    addr.sin_addr.s_addr = inet_addr(AGENT_HOST);

    if (connect(s, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        closesocket(s);
        return INVALID_SOCKET;
    }

    /* Nagle off: every exchange here is a small request and a reply */
    {
        BOOL nodelay = TRUE;
        setsockopt(s, IPPROTO_TCP, TCP_NODELAY,
                   (const char *)&nodelay, sizeof(nodelay));
    }

    /* Send AUTH */
    _snprintf(auth, sizeof(auth), "AUTH %s", AGENT_SECRET);
    if (frame_send(s, auth, (DWORD)strlen(auth)) != 0) {
        closesocket(s);
        return INVALID_SOCKET;
    }

    /* Receive auth response - bounded: an agent that accepts and never
     * answers must not hang whoever is connecting */
    if (frame_recv(s, &resp, &resp_len, AUTH_TIMEOUT_MS) != 0) {
        closesocket(s);
        return INVALID_SOCKET;
    }
    /* First byte is status */
    if (resp_len < 1 || (BYTE)resp[0] == 0xFF) {
        free(resp);
        closesocket(s);
        return INVALID_SOCKET;
    }
    free(resp);
    return s;
}

/* Send one command and wait at most timeout_ms for its reply.
 * Returns  0  success: *out_text (if asked for) holds the reply text
 *         -1  the CONNECTION failed (send/recv error, or no reply in time):
 *             close it and reconnect
 *         -2  the agent answered with an ERROR: *out_text holds its message */
static int agent_command(SOCKET s, const char *cmd, char **out_text, DWORD *out_len,
                         DWORD timeout_ms)
{
    char *resp = NULL;
    DWORD resp_len = 0;
    int rc = 0;

    if (out_text) *out_text = NULL;
    if (s == INVALID_SOCKET) return -1;
    if (frame_send(s, cmd, (DWORD)strlen(cmd)) != 0) return -1;
    if (frame_recv(s, &resp, &resp_len, timeout_ms) != 0) return -1;

    if (resp_len < 1) { free(resp); return -1; }
    if ((BYTE)resp[0] == 0xFF)
        rc = -2;                        /* the agent refused the command */
    /* Skip status byte */
    if (out_text) {
        DWORD textlen = resp_len - 1;
        char *text = (char *)malloc(textlen + 1);
        if (text) {
            memcpy(text, resp + 1, textlen);
            text[textlen] = '\0';
            *out_text = text;
            if (out_len) *out_len = textlen;
        }
    }
    free(resp);
    return rc;
}

/* ---- console UI (Claude Code-style) ----
 *
 * UX model (matches Claude Code):
 *
 *   ... (scrollback) ...
 *   > hello world          <-- committed user prompt (magenta '>' + default text)
 *   Hello! Here's the...   <-- assistant response in default color
 *   > _                    <-- new input line (magenta '>' + cursor)
 *
 * While waiting for the first response chunk after Enter, the input area
 * grows by one line to show a spinner status:
 *
 *   > what's the time?
 *   * Working... |         <-- spinner line in yellow, animates ~5x/sec
 *   > _                    <-- input line stays at the bottom
 *
 * As soon as response content arrives, the spinner is removed and the
 * content takes its place. Subsequent chunks append below.
 *
 * Color scheme (chosen to mirror Claude Code's accent palette):
 *   DEFAULT  - bright white  - typed input text and assistant responses
 *   PROMPT   - bright magenta - the '>' prompt prefix
 *   SPINNER  - bright yellow - the "* Working... X" status line
 *   BANNER   - gray          - startup banner
 *
 * On Enter, the chat client displays the prompt LOCALLY (instant feedback)
 * and sends only PROMPT_PUSH to the proxy. The proxy never echoes the
 * prompt back — it only streams the response. This avoids the round-trip
 * delay between hitting Enter and seeing your text in the scrollback.
 */

/* The fleet's retro theme: phosphor green on black (retro_theme.reg's
 * TitleText/HilightText are 0 255 0; its dim text is ~0 110-128 0). Bright
 * green = attribute 10, dim green = attribute 2 - on XP/9x those ARE
 * (0,255,0) and (0,128,0); pin_retro_palette() re-pins them on Vista+, whose
 * consoles can carry another palette (Windows 10's "Campbell" bright green is
 * a yellowish 22,198,12). */
#define GREEN_BRIGHT    (FOREGROUND_GREEN | FOREGROUND_INTENSITY)
#define GREEN_DIM       (FOREGROUND_GREEN)
#define COLOR_DEFAULT   GREEN_BRIGHT    /* user input */
#define COLOR_RESPONSE  GREEN_BRIGHT    /* assistant response */
#define COLOR_PROMPT    GREEN_BRIGHT    /* '>' prefix */
#define COLOR_SPINNER   GREEN_DIM       /* spinner, notices */
#define COLOR_STATUS    GREEN_DIM       /* subagent status */
#define COLOR_BANNER    GREEN_DIM       /* banner, help */

static int g_screen_w = 80;
static int g_screen_h = 25;
static volatile int g_waiting = 0;     /* 1 = prompt sent, awaiting first chunk (spinner shows) */
static int g_spinner_idx = 0;
static const char SPINNER_CHARS[] = "|/-\\";

/* Wakes the spinner thread, which otherwise sleeps until there is something
 * to animate (auto-reset; set whenever g_waiting goes to 1, and at exit). */
static HANDLE g_spin_event = NULL;

static void start_waiting(void)
{
    g_waiting = 1;
    if (g_spin_event) SetEvent(g_spin_event);
}

/* Console attribute changes are not free on Win9x (every console call goes
 * through the 16-bit console), so skip the ones that change nothing. Only
 * set_color() ever sets the attribute, so the cache cannot go stale. */
static WORD g_cur_color = 0xFFFF;

static void set_color(WORD attrs)
{
    if (attrs == g_cur_color) return;
    SetConsoleTextAttribute(g_hOut, attrs);
    g_cur_color = attrs;
}

/* Vista+ only, resolved at run time: a static import of
 * SetConsoleScreenBufferInfoEx would stop the exe loading on 9x/XP. */
typedef struct {
    ULONG cbSize; COORD dwSize; COORD dwCursorPosition; WORD wAttributes;
    SMALL_RECT srWindow; COORD dwMaximumWindowSize; WORD wPopupAttributes;
    BOOL bFullscreenSupported; COLORREF ColorTable[16];
} RC_CSBIEX;
typedef BOOL (WINAPI *RC_CSBIEX_FN)(HANDLE, RC_CSBIEX *);

static void pin_retro_palette(void)
{
    HMODULE k = GetModuleHandleA("kernel32.dll");
    RC_CSBIEX_FN get, put;
    RC_CSBIEX x;
    if (!k) return;
    get = (RC_CSBIEX_FN)GetProcAddress(k, "GetConsoleScreenBufferInfoEx");
    put = (RC_CSBIEX_FN)GetProcAddress(k, "SetConsoleScreenBufferInfoEx");
    if (!get || !put) return;                 /* 9x / XP: already these colours */
    memset(&x, 0, sizeof(x));
    x.cbSize = sizeof(x);
    if (!get(g_hOut, &x)) return;
    x.ColorTable[0]  = RGB(0, 0, 0);
    x.ColorTable[2]  = RGB(0, 128, 0);
    x.ColorTable[10] = RGB(0, 255, 0);
    x.srWindow.Right++;                       /* the Set call shrinks it by one */
    x.srWindow.Bottom++;
    put(g_hOut, &x);
}

/* Connect to the local agent, waiting for it to come up if it isn't
 * running yet. On boot the chat shortcut can launch before the agent's
 * Run-key process has opened its listen socket; the old behavior was to
 * print an error and exit (the console window just vanished — looked
 * like a crash). Instead: announce that we're waiting, retry every
 * CONNECT_RETRY_MS, and append a dot per attempt so the user can see
 * we're alive. Returns a connected socket, or INVALID_SOCKET only if
 * g_running is cleared while waiting.
 */
static SOCKET agent_connect_wait(void)
{
    SOCKET s;
    int announced = 0;
    DWORD written;

    for (;;) {
        s = agent_connect();
        if (s != INVALID_SOCKET) {
            if (announced) {
                set_color(COLOR_SPINNER);
                WriteConsoleA(g_hOut, " up!\n", 5, &written, NULL);
                set_color(COLOR_DEFAULT);
            }
            return s;
        }
        if (!g_running) return INVALID_SOCKET;
        if (!announced) {
            set_color(COLOR_SPINNER);
            WriteConsoleA(g_hOut,
                "Waiting for the retro agent to start...",
                39, &written, NULL);
            announced = 1;
        } else {
            WriteConsoleA(g_hOut, ".", 1, &written, NULL);
        }
        Sleep(CONNECT_RETRY_MS);
    }
}

/* Like agent_connect_wait(), but gives up after max_ms and prints nothing -
 * it runs while the input area is on screen, where the spinner already says
 * that something is happening. */
static SOCKET agent_connect_within(DWORD max_ms)
{
    DWORD give_up = GetTickCount() + max_ms;
    for (;;) {
        SOCKET s = agent_connect();
        if (s != INVALID_SOCKET) return s;
        if (!g_running || (LONG)(GetTickCount() - give_up) >= 0)
            return INVALID_SOCKET;
        Sleep(CONNECT_RETRY_MS);
    }
}

static void get_console_size(void)
{
    CONSOLE_SCREEN_BUFFER_INFO csbi;
    if (GetConsoleScreenBufferInfo(g_hOut, &csbi)) {
        g_screen_w = csbi.srWindow.Right - csbi.srWindow.Left + 1;
        g_screen_h = csbi.srWindow.Bottom - csbi.srWindow.Top + 1;
    }
}

/* The "input area" at the bottom of the buffer is either 1 line (just the
 * input prompt) or 2 lines (spinner status + input prompt) when waiting
 * for the first response chunk. We track its current height so we know
 * how many rows to erase when redrawing or when scrolling new content. */
static int g_input_area_height = 1;

/* Erase N lines starting at the current cursor row going upward. Cursor
 * ends up at column 0 of the topmost erased row. */
static void erase_input_area(void)
{
    CONSOLE_SCREEN_BUFFER_INFO csbi;
    DWORD written;
    COORD pos;
    int row;
    int top;

    if (!GetConsoleScreenBufferInfo(g_hOut, &csbi)) return;

    top = csbi.dwCursorPosition.Y - (g_input_area_height - 1);
    if (top < 0) top = 0;

    for (row = top; row <= csbi.dwCursorPosition.Y; row++) {
        pos.X = 0;
        pos.Y = (SHORT)row;
        FillConsoleOutputCharacterA(g_hOut, ' ', g_screen_w, pos, &written);
    }
    pos.X = 0;
    pos.Y = (SHORT)top;
    SetConsoleCursorPosition(g_hOut, pos);
}

/* Draw the input area at the current cursor position.
 *
 * Layout (top to bottom):
 *   - Optional status line:  "[subagent: doing X]"  (only if g_status_text non-empty)
 *   - Optional spinner line: "* Working... X"        (only if g_waiting set)
 *   - Input prompt line:     "> <text>"
 *
 * g_input_area_height is set to the number of lines drawn so future
 * erase_input_area() calls know how much to wipe.
 *
 * Cursor is left at the end of the input text (the typing position).
 */
static void draw_input_area(void)
{
    DWORD written;
    char buf[STATUS_MAX + 64];
    int max_show;
    int start = 0;
    int height = 1;
    int has_status = 0;
    char status_local[STATUS_MAX];

    /* Snapshot status under its own lock — avoid holding console_cs
     * while touching status_cs. */
    EnterCriticalSection(&g_status_cs);
    if (g_status_text[0]) {
        strncpy(status_local, g_status_text, sizeof(status_local) - 1);
        status_local[sizeof(status_local) - 1] = '\0';
        has_status = 1;
    } else {
        status_local[0] = '\0';
    }
    LeaveCriticalSection(&g_status_cs);

    if (has_status) {
        int max_status_show = g_screen_w - 12;
        if (max_status_show < 10) max_status_show = 10;
        if ((int)strlen(status_local) > max_status_show) {
            status_local[max_status_show - 3] = '.';
            status_local[max_status_show - 2] = '.';
            status_local[max_status_show - 1] = '.';
            status_local[max_status_show] = '\0';
        }
        set_color(COLOR_STATUS);
        _snprintf(buf, sizeof(buf), "[subagent: %s]\n", status_local);
        WriteConsoleA(g_hOut, buf, (DWORD)strlen(buf), &written, NULL);
        height++;
    }

    if (g_waiting) {
        set_color(COLOR_SPINNER);
        _snprintf(buf, sizeof(buf),
                  "* Working... %c\n",
                  SPINNER_CHARS[g_spinner_idx & 3]);
        WriteConsoleA(g_hOut, buf, (DWORD)strlen(buf), &written, NULL);
        height++;
    }

    g_input_area_height = height;

    set_color(COLOR_PROMPT);
    WriteConsoleA(g_hOut, "> ", 2, &written, NULL);

    set_color(COLOR_DEFAULT);
    /* Horizontal scroll so the caret stays visible within the window. */
    max_show = g_screen_w - 3;
    if (max_show < 1) max_show = 1;
    if (g_input_cursor < start) start = g_input_cursor;
    if (g_input_cursor > start + max_show) start = g_input_cursor - max_show;
    if (start < 0) start = 0;
    if (g_input_len - start > 0) {
        WriteConsoleA(g_hOut, g_input_buf + start,
                      g_input_len - start, &written, NULL);
    }

    /* Place the console caret at the edit position (column = "> " + offset). */
    {
        CONSOLE_SCREEN_BUFFER_INFO ci;
        if (GetConsoleScreenBufferInfo(g_hOut, &ci)) {
            COORD c;
            c.X = (SHORT)(2 + (g_input_cursor - start));
            c.Y = ci.dwCursorPosition.Y;  /* the input line we just wrote */
            SetConsoleCursorPosition(g_hOut, c);
        }
    }
}

/* Erase + redraw the input area (called on input change or spinner tick) */
static void refresh_input(void)
{
    EnterCriticalSection(&g_console_cs);
    erase_input_area();
    draw_input_area();
    LeaveCriticalSection(&g_console_cs);
}

/* Sanitize + word-wrap are shared with the DOS combined agent+chat —
 * see agent/shared/chattext.h (extracted verbatim from this file). */
#include "../shared/chattext.h"
#define sanitize_chunk(in, len, out)      chat_sanitize_chunk(in, len, out)
#define wrap_text(in, len, out, max_col)  chat_wrap_text(in, len, out, max_col)

/* Print log content (a chunk of assistant response) above the input area.
 *
 * Pattern:
 *   1. Erase the current input area (1 or 2 lines)
 *   2. Sanitize the chunk (strip control bytes / high bytes)
 *   3. Write the response text in COLOR_RESPONSE (bright cyan)
 *   4. End on a newline so the input line starts fresh
 *   5. Clear g_waiting (response is now flowing — spinner gone)
 *   6. Redraw input area below (1 line, no spinner)
 */
static void print_log_chunk(const char *text, DWORD len)
{
    DWORD written;
    CONSOLE_SCREEN_BUFFER_INFO csbi;
    char *clean;
    char *wrapped;
    DWORD clean_len;
    DWORD wrapped_len;
    int max_col;

    if (len == 0) return;

    /* Refresh screen width for wrapping (in case the user resized) */
    if (GetConsoleScreenBufferInfo(g_hOut, &csbi)) {
        g_screen_w = csbi.srWindow.Right - csbi.srWindow.Left + 1;
        g_screen_h = csbi.srWindow.Bottom - csbi.srWindow.Top + 1;
    }
    /* Wrap one column shy of the right edge to avoid auto-wrap glitches */
    max_col = g_screen_w - 1;
    if (max_col < 20) max_col = 20;

    /* Sanitize into a temp buffer */
    clean = (char *)malloc(len + 2);
    if (!clean) return;
    clean_len = sanitize_chunk(text, len, clean);
    if (clean_len == 0) { free(clean); return; }

    /* Word-wrap into another buffer (worst case ~2x size for inserted \n) */
    wrapped = (char *)malloc(clean_len * 2 + 16);
    if (!wrapped) { free(clean); return; }
    wrapped_len = wrap_text(clean, clean_len, wrapped, max_col);

    EnterCriticalSection(&g_console_cs);

    erase_input_area();

    /* Write the response chunk in cyan (distinct from input white) */
    set_color(COLOR_RESPONSE);
    WriteConsoleA(g_hOut, wrapped, wrapped_len, &written, NULL);

    /* Ensure we end on a newline */
    if (wrapped_len == 0 || wrapped[wrapped_len - 1] != '\n') {
        WriteConsoleA(g_hOut, "\n", 1, &written, NULL);
    }

    /* Stop waiting — content is flowing */
    g_waiting = 0;

    /* Redraw input area (now 1 line, no spinner) */
    draw_input_area();

    LeaveCriticalSection(&g_console_cs);
    free(clean);
    free(wrapped);
}

/* A one-line notice from the client itself (not the assistant), printed
 * above the input area. stop_waiting clears the spinner too. */
static void print_notice(const char *text, int stop_waiting)
{
    DWORD written;
    EnterCriticalSection(&g_console_cs);
    erase_input_area();
    set_color(COLOR_SPINNER);
    WriteConsoleA(g_hOut, text, (DWORD)strlen(text), &written, NULL);
    WriteConsoleA(g_hOut, "\n", 1, &written, NULL);
    if (stop_waiting) g_waiting = 0;
    draw_input_area();
    LeaveCriticalSection(&g_console_cs);
}

/* ---- polling thread ---- */

/* Close a dead socket and reopen a fresh authenticated connection in its
 * place. Returns 0 on success (*ps updated to the new socket), -1 on failure
 * (*ps left as INVALID_SOCKET so the caller's next attempt retries).
 *
 * This is what makes the chat resilient: a socket that dies during a long
 * idle period, an agent restart, or a network blip is transparently
 * re-established instead of silently dropping prompts/responses forever.
 */
static int agent_reconnect(SOCKET *ps)
{
    if (*ps != INVALID_SOCKET) closesocket(*ps);
    *ps = agent_connect();
    return (*ps == INVALID_SOCKET) ? -1 : 0;
}

/* Long-polling thread: blocks on LOG_WAIT until new content arrives or
 * the server-side timeout expires (30s). Re-issues immediately. Zero
 * polling traffic — only sends a request when the previous one returns.
 *
 * Sub-100ms latency for new content; idle CPU/network is essentially
 * zero (the socket is parked in recv() kernel-side). On any failure the
 * socket is reconnected so a dropped connection self-heals.
 */
static DWORD WINAPI wait_thread(LPVOID param)
{
    SOCKET s = (SOCKET)param;
    char cmd[64];

    while (g_running) {
        char *resp = NULL;
        DWORD resp_len = 0;

        _snprintf(cmd, sizeof(cmd), "LOG_WAIT %lu %d",
                  (unsigned long)g_log_offset, WAIT_TIMEOUT_MS);
        if (agent_command(s, cmd, &resp, &resp_len,
                          WAIT_TIMEOUT_MS + POLL_SLACK_MS) == 0 && resp) {
            /* Format: "<total_size>\n<bytes>".
             *
             * Offsets are ABSOLUTE on an agent >= 1.85.0 (agent/shared/
             * chatcore.h): the body always runs up to total_size, even when
             * the agent had to skip bytes its ring already dropped, so the
             * new offset is total_size itself - not offset + bytes received,
             * which would land short of the end after a skip and print the
             * same text again next time. On an older agent the body also
             * ends at total_size, so this is the same arithmetic there.
             *
             * total_size BELOW our offset means the log was cleared or the
             * agent restarted: start again from 0. (An older agent also
             * shrank the total when its ring dropped its oldest half, and
             * this reprinted up to 128 KB; a current one never does.) */
            char *nl = strchr(resp, '\n');
            if (nl) {
                DWORD total_size = (DWORD)strtoul(resp, NULL, 10);
                const char *body = nl + 1;
                DWORD body_len = resp_len - (DWORD)(body - resp);
                if (total_size < g_log_offset) {
                    g_log_offset = 0;
                } else {
                    if (body_len > 0)
                        print_log_chunk(body, body_len);
                    g_log_offset = total_size;
                }
            }
            free(resp);
        } else {
            free(resp);         /* an error reply carries text too */
            /* Connection lost — reconnect the wait socket so responses
             * keep flowing after an agent restart or network blip. The
             * LOG_WAIT total_size check resyncs g_log_offset if the log
             * was reset on the agent. Retry pace is a balance: quick
             * enough to feel live across brief idle-TCP drops, slow
             * enough not to churn a Pentium-1 box while the agent is
             * down. */
            Sleep(RECONNECT_SLEEP_MS);
            agent_reconnect(&s);
        }
    }
    return 0;
}

/* Status thread: long-polls STATUS_WAIT on a dedicated connection. The
 * subagent calls STATUS_SET on the agent before each tool use to report
 * what it's about to do. We display this above the spinner so the user
 * knows what's happening even when no log content has streamed yet.
 *
 * Format from STATUS_WAIT: "<seq>\n<status_text>". On change, copy
 * status_text into g_status_text and refresh the input area.
 */
static DWORD WINAPI status_thread(LPVOID param)
{
    SOCKET s = (SOCKET)param;
    char cmd[64];

    while (g_running) {
        char *resp = NULL;
        DWORD resp_len = 0;
        DWORD known = g_status_seq;

        _snprintf(cmd, sizeof(cmd), "STATUS_WAIT %lu %d",
                  (unsigned long)known, WAIT_TIMEOUT_MS);
        if (agent_command(s, cmd, &resp, &resp_len,
                          WAIT_TIMEOUT_MS + POLL_SLACK_MS) == 0 && resp) {
            char *nl = strchr(resp, '\n');
            if (nl) {
                DWORD new_seq = (DWORD)strtoul(resp, NULL, 10);
                const char *body = nl + 1;
                if (new_seq != known) {
                    EnterCriticalSection(&g_status_cs);
                    strncpy(g_status_text, body,
                            sizeof(g_status_text) - 1);
                    g_status_text[sizeof(g_status_text) - 1] = '\0';
                    g_status_seq = new_seq;
                    LeaveCriticalSection(&g_status_cs);
                    refresh_input();
                }
            }
            free(resp);
        } else {
            free(resp);
            /* Reconnect the status socket on failure (self-heal). */
            Sleep(RECONNECT_SLEEP_MS);
            agent_reconnect(&s);
        }
    }
    return 0;
}

/* Spinner thread: animates the "* Working... X" status line every
 * SPINNER_TICK_MS while g_waiting is set. No network traffic — purely
 * local console updates. Sleeps when not waiting.
 *
 * CPU note (Pentium-1 fleet boxes): the old implementation called
 * refresh_input() per tick — a full erase (FillConsoleOutputCharacter
 * per row) + redraw of the whole input area, ~7x/sec, which visibly
 * dragged the box while the chat said "Working". Now each tick rewrites
 * ONLY the single spinner character cell in place. The spinner line is
 * always directly above the input line (status, if any, sits above it),
 * and the console caret rests on the input line between keystrokes, so
 * the cell is (col 13, caret row - 1). One WriteConsoleOutputCharacter
 * per tick, no erase, no scroll.
 */
static DWORD WINAPI spinner_thread(LPVOID param)
{
    (void)param;
    while (g_running) {
        if (!g_waiting) {
            /* Nothing to animate: sleep until start_waiting() (or exit)
             * signals, instead of waking 4x a second for as long as the
             * chat is open. */
            if (g_spin_event)
                WaitForSingleObject(g_spin_event, INFINITE);
            else
                Sleep(250);
            continue;
        }
        {
            g_spinner_idx = (g_spinner_idx + 1) & 3;
            EnterCriticalSection(&g_console_cs);
            /* Only touch the cell if the spinner line is actually drawn
             * (input area height includes it) and we're still waiting —
             * print_log_chunk may have cleared g_waiting meanwhile. */
            if (g_waiting && g_input_area_height >= 2) {
                CONSOLE_SCREEN_BUFFER_INFO ci;
                if (GetConsoleScreenBufferInfo(g_hOut, &ci)
                    && ci.dwCursorPosition.Y >= 1) {
                    COORD cell;
                    DWORD written;
                    char c = SPINNER_CHARS[g_spinner_idx & 3];
                    cell.X = 13;  /* "* Working... " is 13 cols */
                    cell.Y = (SHORT)(ci.dwCursorPosition.Y - 1);
                    WriteConsoleOutputCharacterA(g_hOut, &c, 1,
                                                 cell, &written);
                }
            }
            LeaveCriticalSection(&g_console_cs);
            Sleep(SPINNER_TICK_MS);
        }
    }
    return 0;
}

/* ---- input helpers (line editing + history) ---- */

static void safe_history_copy(char *dst, const char *src)
{
    strncpy(dst, src, INPUT_MAX - 1);
    dst[INPUT_MAX - 1] = '\0';
}

/* Replace the current input line with `s` and put the caret at its end. */
static void load_input(const char *s)
{
    int n = (int)strlen(s);
    if (n > INPUT_MAX - 1) n = INPUT_MAX - 1;
    memcpy(g_input_buf, s, n);
    g_input_buf[n] = '\0';
    g_input_len = n;
    g_input_cursor = n;
}

/* Push a committed prompt onto the history ring (dedup vs the most recent). */
static void history_push(const char *s)
{
    if (!s[0]) return;
    if (g_hist_count > 0 && strcmp(g_hist[g_hist_count - 1], s) == 0) {
        g_hist_nav = g_hist_count;
        return;
    }
    if (g_hist_count == HIST_MAX) {
        /* drop the oldest */
        int i;
        for (i = 1; i < HIST_MAX; i++)
            memcpy(g_hist[i - 1], g_hist[i], INPUT_MAX);
        g_hist_count--;
    }
    safe_history_copy(g_hist[g_hist_count], s);
    g_hist_count++;
    g_hist_nav = g_hist_count;  /* reset browse cursor to the live line */
}

/* Browse history: dir -1 = older (Up), +1 = newer (Down). */
static void history_browse(int dir)
{
    if (dir < 0) {
        if (g_hist_nav <= 0) return;
        if (g_hist_nav == g_hist_count) {
            /* leaving the live line — stash it so Down can restore it */
            safe_history_copy(g_hist_live, g_input_buf);
        }
        g_hist_nav--;
        load_input(g_hist[g_hist_nav]);
    } else {
        if (g_hist_nav >= g_hist_count) return;
        g_hist_nav++;
        if (g_hist_nav == g_hist_count)
            load_input(g_hist_live);
        else
            load_input(g_hist[g_hist_nav]);
    }
}

/* ---- prompt delivery ---- */

/* The PROMPT_PUSH reply is "OK" plus optional flags (agent >= 1.85.0; an
 * older agent just says "OK"): "replaced" = an earlier prompt had not been
 * picked up and is gone; "no-listener <n>s" = nothing has polled this box
 * for prompts in n seconds, so this one may sit unanswered. */
static void show_push_reply(const char *reply)
{
    const char *nl;
    char note[160];

    if (!reply) return;
    if (strstr(reply, "replaced"))
        print_notice("[your previous prompt had not been picked up yet - "
                     "this one replaced it]", 0);
    nl = strstr(reply, "no-listener ");
    if (nl) {
        unsigned long secs = strtoul(nl + 12, NULL, 10);
        _snprintf(note, sizeof(note),
                  "[no chat service has polled this machine for %lus - "
                  "the prompt is queued, but may not be answered]", secs);
        note[sizeof(note) - 1] = '\0';
        print_notice(note, 0);
    }
}

/* Deliver a prompt, on the input thread. Every wait in here is bounded, so a
 * wedged or restarting agent costs the user seconds, not the whole client:
 * the old code blocked in an unbounded recv (typing, even :quit, froze), and
 * when its one reconnect failed - the agent restarting for an auto-update -
 * the prompt was silently dropped with the spinner turning forever. */
static void push_prompt(SOCKET *ps, const char *prompt)
{
    char cmd[INPUT_MAX + BACKEND_MAX + 64];
    char *reply = NULL;
    int rc;

    _snprintf(cmd, sizeof(cmd), "PROMPT_PUSH [[backend:%s]] %s", g_backend, prompt);
    cmd[sizeof(cmd) - 1] = '\0';
    rc = agent_command(*ps, cmd, &reply, NULL, CMD_TIMEOUT_MS);
    if (rc == -1) {
        /* The connection failed - the main socket sits idle between
         * prompts and can be dropped (idle timeout, agent restart). Keep
         * re-connecting and re-sending for PUSH_RETRY_MS. */
        DWORD give_up = GetTickCount() + PUSH_RETRY_MS;
        do {
            DWORD left = give_up - GetTickCount();
            if ((LONG)left <= 0) break;
            if (*ps != INVALID_SOCKET) closesocket(*ps);
            *ps = agent_connect_within(left);
            if (*ps == INVALID_SOCKET) break;
            free(reply);
            reply = NULL;
            rc = agent_command(*ps, cmd, &reply, NULL, CMD_TIMEOUT_MS);
        } while (rc == -1 && g_running);
    }

    if (rc == 0) {
        show_push_reply(reply);
    } else if (rc == -2) {
        char note[200];
        _snprintf(note, sizeof(note), "[the agent refused the prompt: %s]",
                  reply ? reply : "error");
        note[sizeof(note) - 1] = '\0';
        print_notice(note, 1);
    } else {
        print_notice("[prompt NOT delivered - agent unreachable]", 1);
    }
    free(reply);
}

/* ---- backend choice ---- */

static void console_write(const char *text, WORD color)
{
    DWORD w;
    set_color(color);
    WriteConsoleA(g_hOut, text, (DWORD)strlen(text), &w, NULL);
    set_color(COLOR_DEFAULT);
}

/* `src` as a backend id is compared: ASCII A-Z lower-cased, nothing else
 * touched (0.18.1). Every backend id is lower case - an auto-listed model's id
 * lower-cases its name (scripts/retro_brain_backends.py row_id) - and the
 * daemon's [[backend:...]] tag takes nothing else, so the name typed as the
 * server lists it names the same model. Into dst[cap]; a string that does not
 * fit comes out empty, which backend_id_ok refuses. */
static void backend_id_fold(char *dst, size_t cap, const char *src)
{
    size_t i, n = strlen(src);
    if (n >= cap) {
        dst[0] = '\0';
        return;
    }
    for (i = 0; i <= n; i++) {
        char c = src[i];
        dst[i] = (c >= 'A' && c <= 'Z') ? (char)(c - 'A' + 'a') : c;
    }
}

/* A backend id the brain could accept: [a-z0-9:._/-]{1,80}. */
static int backend_id_ok(const char *id)
{
    size_t i, n = strlen(id);
    if (n == 0 || n > BACKEND_MAX) return 0;
    for (i = 0; i < n; i++) {
        char c = id[i];
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == ':' || c == '.' || c == '_' || c == '/' || c == '-'))
            return 0;
    }
    return 1;
}

static void set_backend(const char *tag, const char *name)
{
    strncpy(g_backend, tag, BACKEND_MAX);
    g_backend[BACKEND_MAX] = '\0';
    strncpy(g_backend_name, name, BACKEND_MAX);
    g_backend_name[BACKEND_MAX] = '\0';
}

/* Show the menu and wait for 1/2/3. Enter keeps the current choice (SPARK at
 * start-up); Esc too. The caller owns the console (start-up: no thread yet;
 * :model: under g_console_cs, so a reply chunk cannot land mid-menu). */
static void choose_backend(void)
{
    INPUT_RECORD ir;
    DWORD nread;
    char line[160];
    int i, picked = -1;

    console_write("Who should answer?\n", COLOR_BANNER);
    for (i = 0; i < N_BACKENDS; i++) {
        _snprintf(line, sizeof(line), "  %s) %-9s %s\n",
                  BACKENDS[i].key, BACKENDS[i].name, BACKENDS[i].what);
        line[sizeof(line) - 1] = '\0';
        console_write(line, COLOR_BANNER);
    }
    _snprintf(line, sizeof(line), "Press 1, 2 or 3 (Enter = %s): ", g_backend_name);
    line[sizeof(line) - 1] = '\0';
    console_write(line, COLOR_SPINNER);

    while (g_running) {
        if (!ReadConsoleInputA(g_hIn, &ir, 1, &nread)) break;
        if (ir.EventType != KEY_EVENT || !ir.Event.KeyEvent.bKeyDown) continue;
        if (ir.Event.KeyEvent.wVirtualKeyCode == VK_RETURN ||
            ir.Event.KeyEvent.wVirtualKeyCode == VK_ESCAPE)
            break;
        for (i = 0; i < N_BACKENDS; i++)
            if (ir.Event.KeyEvent.uChar.AsciiChar == BACKENDS[i].key[0]) picked = i;
        if (picked >= 0) break;
    }
    if (picked >= 0) set_backend(BACKENDS[picked].tag, BACKENDS[picked].name);
    _snprintf(line, sizeof(line), "%s\nAnswers from: %s\n",
              picked >= 0 ? BACKENDS[picked].key : "", g_backend_name);
    line[sizeof(line) - 1] = '\0';
    console_write(line, COLOR_BANNER);
}

/* :model [id] from the input loop. The id goes out lower-cased (0.18.1:
 * backend_id_fold), and that is also what "Answers from:" shows. */
static void model_command(const char *arg)
{
    char note[200];
    char id[BACKEND_MAX + 1];
    EnterCriticalSection(&g_console_cs);
    erase_input_area();
    backend_id_fold(id, sizeof(id), arg);
    if (*arg == '\0') {
        choose_backend();
    } else if (backend_id_ok(id)) {
        set_backend(id, id);
        _snprintf(note, sizeof(note), "Answers from: %s\n", g_backend_name);
        note[sizeof(note) - 1] = '\0';
        console_write(note, COLOR_BANNER);
    } else {
        console_write("[:model takes no argument (pick from the menu) or a backend id: "
                      "a-z (any case) 0-9 : . _ / - only, at most 80 characters]\n",
                      COLOR_SPINNER);
    }
    draw_input_area();
    LeaveCriticalSection(&g_console_cs);
}

/* ---- main ---- */

static void print_banner(void)
{
    DWORD written;
    char banner[760];
    set_color(COLOR_BANNER);
    _snprintf(banner, sizeof(banner),
        "Retro Chat v%s - talk to a full Claude coding/ops agent\n"
        "Connected to the local retro agent. Type a prompt and press Enter.\n"
        "Replies stream live; the status line shows what the agent is doing.\n"
        "Esc stops a running request; /btw asks a side question meanwhile.\n"
        "Commands: /help /btw /stop /new /clear /model /status /quit (Tab completes)\n"
        "Shared memory: /remember <note>  /recall <words>  - every chat can search it\n"
        "Answers from: %s  (/model to change)\n"
        "----------------------------------------\n",
        RETRO_CHAT_VERSION, g_backend_name);
    WriteConsoleA(g_hOut, banner, (DWORD)strlen(banner), &written, NULL);
    set_color(COLOR_DEFAULT);
}

/* ---- slash commands (0.18.0; /remember /recall /forget 0.18.2) ----
 * LOCAL ones run here; REMOTE ones (/btw /stop /new /remember /recall
 * /forget) go to the brain as an ordinary prompt and it acts on them
 * (scripts/retro_chat_brain.py). */
static const char *const SLASH_CMDS[] = {
    "btw", "clear", "exit", "forget", "help", "model", "new", "quit", "recall",
    "remember", "status", "stop", NULL
};

/* -> 1 if `buf` names a known command (the word after '/', up to a space) */
static int slash_known(const char *buf, const char **word_end)
{
    const char *w = buf + 1, *e = w;
    int i;
    while (*e && *e != ' ') e++;
    if (word_end) *word_end = e;
    for (i = 0; SLASH_CMDS[i]; i++)
        if ((size_t)(e - w) == strlen(SLASH_CMDS[i]) && _strnicmp(w, SLASH_CMDS[i], e - w) == 0)
            return 1;
    return 0;
}

/* "/word" where word is letters only and ends the line or meets a space:
 * that is meant as a command, not a path such as /etc/hosts */
static int slash_like(const char *buf)
{
    const char *w = buf + 1;
    if (buf[0] != '/' || !*w) return 0;
    while (*w && *w != ' ') {
        if (!((*w >= 'a' && *w <= 'z') || (*w >= 'A' && *w <= 'Z'))) return 0;
        w++;
    }
    return 1;
}

/* Tab: complete "/pre" to the one command it names, or list the candidates */
static void slash_complete(void)
{
    char list[160];
    const char *match = NULL;
    size_t pre;
    int i, n = 0;
    if (g_input_len < 1 || g_input_buf[0] != '/') return;
    g_input_buf[g_input_len] = '\0';
    if (strchr(g_input_buf, ' ')) return;
    pre = (size_t)g_input_len - 1;
    list[0] = '\0';
    for (i = 0; SLASH_CMDS[i]; i++) {
        if (_strnicmp(g_input_buf + 1, SLASH_CMDS[i], pre) == 0) {
            match = SLASH_CMDS[i];
            n++;
            strncat(list, " /", sizeof(list) - strlen(list) - 1);
            strncat(list, SLASH_CMDS[i], sizeof(list) - strlen(list) - 1);
        }
    }
    if (n == 1) {
        _snprintf(g_input_buf, INPUT_MAX, "/%s ", match);
        g_input_buf[INPUT_MAX - 1] = '\0';
        g_input_len = (int)strlen(g_input_buf);
        g_input_cursor = g_input_len;
        refresh_input();
    } else if (n > 1) {
        EnterCriticalSection(&g_console_cs);
        erase_input_area();
        strncat(list, "\n", sizeof(list) - strlen(list) - 1);
        console_write(list + 1, COLOR_BANNER);
        draw_input_area();
        LeaveCriticalSection(&g_console_cs);
    }
}

static void print_status(void)
{
    char t[300];
    _snprintf(t, sizeof(t),
              "Retro Chat v%s | answers from: %s | agent %s:%d | %s\n",
              RETRO_CHAT_VERSION, g_backend_name, AGENT_HOST, AGENT_PORT,
              g_waiting ? "waiting for the first reply" : "ready");
    t[sizeof(t) - 1] = '\0';
    EnterCriticalSection(&g_console_cs);
    erase_input_area();
    console_write(t, COLOR_BANNER);
    draw_input_area();
    LeaveCriticalSection(&g_console_cs);
}

static void print_help(void)
{
    DWORD written;
    static const char *help =
        "Retro Chat help:\n"
        "  Enter        send your prompt to the agent\n"
        "  Esc          stop the running request (with text typed: clear the line)\n"
        "  Tab          complete a /command\n"
        "  Up / Down    recall previous / next prompt\n"
        "  Left / Right move the caret; Home / End jump; Backspace / Delete\n"
        "  /btw <q>     quick side question, answered at once while a request\n"
        "               runs; no tools, and it stays out of the conversation\n"
        "  /stop        stop the running request (same as Esc)\n"
        "  /new         start a fresh conversation (the agent forgets this one)\n"
        "  /remember <t> save a note to the shared memory every chat searches\n"
        "  /recall <q>  search the shared memory: other chats, the fleet, the code\n"
        "  /forget <ref> remove a note this PC saved (/recall shows its ref)\n"
        "  /clear       clear the screen and the log\n"
        "  /model       choose who answers: SPARK, RTX 5090 or Claude\n"
        "  /model <id>  one model by id, e.g. /model rtx5090:qwen3:14b\n"
        "  /status      version, who answers, connection\n"
        "  /help        this help          /quit  exit (also /exit)\n"
        "  (:help, :model, :clear, :quit still work)\n"
        "The agent can read/edit files, run commands, search the web, and\n"
        "operate the retro fleet (screenshots, diagnostics, fixes).\n";
    EnterCriticalSection(&g_console_cs);
    erase_input_area();
    set_color(COLOR_BANNER);
    WriteConsoleA(g_hOut, help, (DWORD)strlen(help), &written, NULL);
    set_color(COLOR_DEFAULT);
    draw_input_area();
    LeaveCriticalSection(&g_console_cs);
}

int main(void)
{
    WSADATA wsa;
    SOCKET s;
    HANDLE wait_h, spin_h;
    DWORD tid;
    INPUT_RECORD ir;
    DWORD nread;

    if (WSAStartup(MAKEWORD(2, 0), &wsa) != 0) {
        fprintf(stderr, "WSAStartup failed\n");
        return 1;
    }

    g_hOut = GetStdHandle(STD_OUTPUT_HANDLE);
    g_hIn = GetStdHandle(STD_INPUT_HANDLE);
    g_spin_event = CreateEvent(NULL, FALSE, FALSE, NULL);   /* auto-reset */
    InitializeCriticalSection(&g_console_cs);
    InitializeCriticalSection(&g_status_cs);
    get_console_size();
    pin_retro_palette();
    SetConsoleTitleA("Retro Chat");

    /* Set raw input mode */
    SetConsoleMode(g_hIn, ENABLE_WINDOW_INPUT);

    /* Say what is happening BEFORE the first thing that can block.
     *
     * The two connect_wait() calls further down are normally instant; the
     * calls that actually stall are the AUTH frame_recv inside
     * agent_connect() and the LOG_CLEAR round-trip, both of which are
     * unbounded reads. Putting the notice after them would leave exactly the
     * silence it exists to fill. Console is unshared here - no thread has
     * been created yet - so no lock is needed.
     */
    {
        DWORD nw;
        static const char connecting[] = "Connecting to the agent...\n";
        set_color(COLOR_SPINNER);
        WriteConsoleA(g_hOut, connecting, (DWORD)(sizeof(connecting) - 1), &nw, NULL);
        set_color(COLOR_DEFAULT);
    }

    /* Wait for the agent instead of exiting — at boot the chat can come
     * up before the agent's listen socket is open. */
    s = agent_connect_wait();
    if (s == INVALID_SOCKET) {
        WSACleanup();
        return 1;
    }

    /* Fresh session: clear any previous chat history from the agent's
     * log buffer. Resume functionality can be added later. */
    agent_command(s, "LOG_CLEAR", NULL, NULL, CMD_TIMEOUT_MS);
    g_log_offset = 0;

    /* Who answers. No thread exists yet, so the console is ours. */
    choose_backend();

    /* DO NOT DRAW THE PROMPT YET.
     *
     * The prompt is a promise that typing will do something, and until the
     * input loop at the bottom of main() is running that promise is false.
     * Two more agent_connect_wait() calls sit between here and there, and
     * nothing echoes a keystroke except draw_input_area() - the console is in
     * ENABLE_WINDOW_INPUT with no ENABLE_ECHO_INPUT, so Windows itself prints
     * nothing. On a fast box that gap is milliseconds and invisible. On the
     * Pentium-class boxes it is seconds: the user sees a ready prompt, types,
     * and NOTHING APPEARS - which reads as "the machine is hung", not as "it
     * is still connecting".
     *
     * The keystrokes are not lost - the console input buffer queues them and
     * ReadConsoleInputA drains it once the loop starts - so this is purely a
     * feedback bug, and the fix is to not claim readiness early. The banner
     * and the prompt now go up AFTER the worker threads exist, and a plain
     * one-line notice covers the gap so the screen is never blank either.
     */

    /* Start three background threads, each on its own dedicated socket
     * (or none for the spinner):
     *   - wait_thread:    long-polls LOG_WAIT for response chunks
     *   - status_thread:  long-polls STATUS_WAIT for subagent status
     *   - spinner_thread: animates the spinner locally (no socket)
     */
    {
        /* The agent just accepted the main connection, so these normally
         * succeed instantly; if it restarted in between, wait for it
         * rather than dying. */
        SOCKET wait_sock = agent_connect_wait();
        SOCKET status_sock;
        HANDLE status_h;
        if (wait_sock == INVALID_SOCKET) {
            closesocket(s);
            WSACleanup();
            return 1;
        }
        status_sock = agent_connect_wait();
        if (status_sock == INVALID_SOCKET) {
            closesocket(wait_sock);
            closesocket(s);
            WSACleanup();
            return 1;
        }
        wait_h = CreateThread(NULL, 0, wait_thread, (LPVOID)wait_sock, 0, &tid);
        status_h = CreateThread(NULL, 0, status_thread, (LPVOID)status_sock, 0, &tid);
        spin_h = CreateThread(NULL, 0, spinner_thread, NULL, 0, &tid);
        /* The spinner only paints; keep it out of the way of games and
         * the agent itself on single-core boxes. */
        SetThreadPriority(spin_h, THREAD_PRIORITY_BELOW_NORMAL);
        /* status_h handle is leaked deliberately — it's a daemon thread.
         * On exit we just close the underlying socket via WSACleanup. */
        (void)status_h;
    }

    /* NOW the client can service input: the threads that stream replies and
     * status exist, and the loop below is the next statement. Only now is a
     * prompt honest.
     *
     * ALL THREE CALLS GO UNDER THE CONSOLE LOCK, AND THE ERASE IS NOT
     * OPTIONAL. status_thread is already running by this point and it paints:
     * LOG_CLEAR above sets the status string empty and bumps status_seq, so
     * the agent's STATUS_WAIT fast path fires immediately and status_thread
     * calls refresh_input() -> draw_input_area(). That paint can land before
     * or during the banner. Unlocked, the two interleave and you get a stray
     * "> " absorbed into the banner's first line, or a banner row blanked with
     * the prompt stranded above the rest of it - permanent for the session,
     * because nothing redraws the banner again.
     *
     * erase_input_area() reclaims whatever status_thread drew before the
     * banner goes down; taking the lock around all three stops a new paint
     * arriving mid-banner. This mirrors the `:clear` handler below, which
     * already calls print_banner() inside the lock for the same reason.
     */
    EnterCriticalSection(&g_console_cs);
    erase_input_area();     /* reclaim any input area status_thread drew */
    print_banner();
    /* Banner ends with newline; just draw the input area below it */
    draw_input_area();
    LeaveCriticalSection(&g_console_cs);

    /* Input loop */
    while (g_running) {
        if (!ReadConsoleInputA(g_hIn, &ir, 1, &nread)) break;
        if (ir.EventType != KEY_EVENT) continue;
        if (!ir.Event.KeyEvent.bKeyDown) continue;

        {
            WORD vk = ir.Event.KeyEvent.wVirtualKeyCode;
            CHAR ch = ir.Event.KeyEvent.uChar.AsciiChar;

            if (vk == VK_RETURN) {
                if (g_input_len > 0) {
                    char saved_prompt[INPUT_MAX];
                    g_input_buf[g_input_len] = '\0';

                    /* A line of blanks is not a prompt (the agent refuses
                     * one, and the daemon would read it as "no prompt") */
                    if (strspn(g_input_buf, " ") == (size_t)g_input_len) {
                        g_input_len = 0;
                        g_input_cursor = 0;
                        refresh_input();
                        continue;
                    }

                    /* Slash commands: the local ones become their :name,
                     * /btw /stop /new /remember /recall /forget go to the
                     * brain as typed, and an unknown /word is refused here,
                     * not sent as a prompt. */
                    if (slash_like(g_input_buf)) {
                        const char *e;
                        if (!slash_known(g_input_buf, &e)) {
                            g_input_len = 0;
                            g_input_cursor = 0;
                            EnterCriticalSection(&g_console_cs);
                            erase_input_area();
                            console_write("[unknown command - /help lists them]\n", COLOR_SPINNER);
                            draw_input_area();
                            LeaveCriticalSection(&g_console_cs);
                            continue;
                        }
                        if (_strnicmp(g_input_buf, "/exit", 5) == 0)
                            memcpy(g_input_buf, ":quit", 6);
                        else if (_strnicmp(g_input_buf, "/btw", 4) != 0 &&
                                 _strnicmp(g_input_buf, "/stop", 5) != 0 &&
                                 _strnicmp(g_input_buf, "/new", 4) != 0 &&
                                 _strnicmp(g_input_buf, "/remember", 9) != 0 &&
                                 _strnicmp(g_input_buf, "/recall", 7) != 0 &&
                                 _strnicmp(g_input_buf, "/forget", 7) != 0) {
                            char *c;
                            g_input_buf[0] = ':';
                            for (c = g_input_buf + 1; c < e; c++)
                                if (*c >= 'A' && *c <= 'Z') *c += 'a' - 'A';
                        }
                        g_input_len = (int)strlen(g_input_buf);
                        while (g_input_len > 0 && g_input_buf[g_input_len - 1] == ' ')
                            g_input_buf[--g_input_len] = '\0';
                    }

                    if (strcmp(g_input_buf, ":status") == 0) {
                        g_input_len = 0;
                        g_input_cursor = 0;
                        print_status();
                        continue;
                    }

                    /* Local commands */
                    if (strcmp(g_input_buf, ":quit") == 0) {
                        g_running = 0;
                        break;
                    }
                    if (strcmp(g_input_buf, ":help") == 0) {
                        g_input_len = 0;
                        g_input_cursor = 0;
                        print_help();
                        g_hist_nav = g_hist_count;
                        continue;
                    }
                    if (strcmp(g_input_buf, ":model") == 0 ||
                        strncmp(g_input_buf, ":model ", 7) == 0) {
                        const char *arg = g_input_buf + 6;
                        while (*arg == ' ') arg++;
                        g_input_len = 0;
                        g_input_cursor = 0;
                        model_command(arg);
                        g_hist_nav = g_hist_count;
                        continue;
                    }
                    if (strcmp(g_input_buf, ":clear") == 0) {
                        if (agent_command(s, "LOG_CLEAR", NULL, NULL,
                                          CMD_TIMEOUT_MS) == -1 &&
                            agent_reconnect(&s) == 0)
                            agent_command(s, "LOG_CLEAR", NULL, NULL,
                                          CMD_TIMEOUT_MS);
                        g_log_offset = 0;
                        EnterCriticalSection(&g_console_cs);
                        {
                            DWORD w;
                            COORD home;
                            home.X = 0; home.Y = 0;
                            FillConsoleOutputCharacterA(g_hOut, ' ',
                                g_screen_w * g_screen_h, home, &w);
                            SetConsoleCursorPosition(g_hOut, home);
                        }
                        g_input_len = 0;
                        g_input_cursor = 0;
                        print_banner();
                        draw_input_area();
                        LeaveCriticalSection(&g_console_cs);
                        g_hist_nav = g_hist_count;
                        continue;
                    }

                    /* Send the prompt to the proxy. The proxy is the
                     * single source of truth for displaying the prompt.
                     * The proxy does NOT echo it back. We "commit" the
                     * current input line to scrollback by writing a
                     * newline (the typed text stays on-screen), then
                     * transition to the waiting state which redraws the
                     * input area with the spinner above a new empty
                     * input line. */
                    memcpy(saved_prompt, g_input_buf, g_input_len + 1);
                    history_push(saved_prompt);

                    EnterCriticalSection(&g_console_cs);
                    {
                        DWORD w;
                        g_input_area_height = 1;
                        WriteConsoleA(g_hOut, "\n", 1, &w, NULL);
                        g_input_len = 0;
                        g_input_cursor = 0;
                        g_spinner_idx = 0;
                        start_waiting();
                        draw_input_area();
                    }
                    LeaveCriticalSection(&g_console_cs);

                    /* Send the prompt to the proxy via the local agent -
                     * bounded, retried, and never silently lost. */
                    push_prompt(&s, saved_prompt);
                }
            } else if (vk == VK_ESCAPE) {
                if (g_input_len > 0) {               /* clear the line */
                    g_input_len = 0;
                    g_input_cursor = 0;
                    g_hist_nav = g_hist_count;
                    refresh_input();
                } else {                             /* interrupt, as in Claude Code */
                    EnterCriticalSection(&g_console_cs);
                    erase_input_area();
                    console_write("[stopping the running request...]\n", COLOR_SPINNER);
                    draw_input_area();
                    LeaveCriticalSection(&g_console_cs);
                    push_prompt(&s, "/stop");
                }
            } else if (vk == VK_TAB) {
                slash_complete();
            } else if (vk == VK_UP) {
                history_browse(-1);
                refresh_input();
            } else if (vk == VK_DOWN) {
                history_browse(1);
                refresh_input();
            } else if (vk == VK_LEFT) {
                if (g_input_cursor > 0) { g_input_cursor--; refresh_input(); }
            } else if (vk == VK_RIGHT) {
                if (g_input_cursor < g_input_len) { g_input_cursor++; refresh_input(); }
            } else if (vk == VK_HOME) {
                if (g_input_cursor != 0) { g_input_cursor = 0; refresh_input(); }
            } else if (vk == VK_END) {
                if (g_input_cursor != g_input_len) { g_input_cursor = g_input_len; refresh_input(); }
            } else if (vk == VK_DELETE) {
                if (g_input_cursor < g_input_len) {
                    memmove(g_input_buf + g_input_cursor,
                            g_input_buf + g_input_cursor + 1,
                            g_input_len - g_input_cursor - 1);
                    g_input_len--;
                    refresh_input();
                }
            } else if (vk == VK_BACK) {
                if (g_input_cursor > 0) {
                    memmove(g_input_buf + g_input_cursor - 1,
                            g_input_buf + g_input_cursor,
                            g_input_len - g_input_cursor);
                    g_input_cursor--;
                    g_input_len--;
                    refresh_input();
                }
            } else if (ch >= 32 && ch < 127) {
                if (g_input_len < INPUT_MAX - 1) {
                    int echoed = 0;
                    EnterCriticalSection(&g_console_cs);
                    /* Typing at the END of the line, with no horizontal
                     * scroll needed: write the ONE character where the caret
                     * already is. The full erase + redraw below is ~12
                     * console calls per key, and on Win9x every console call
                     * goes through the slow 16-bit console - typing visibly
                     * lagged. (Same bound as draw_input_area's scroll.) */
                    if (g_input_cursor == g_input_len &&
                        g_input_len + 1 <= g_screen_w - 3) {
                        DWORD w;
                        g_input_buf[g_input_len++] = ch;
                        g_input_cursor = g_input_len;
                        set_color(COLOR_DEFAULT);
                        WriteConsoleA(g_hOut, &ch, 1, &w, NULL);
                        echoed = 1;
                    } else {
                        memmove(g_input_buf + g_input_cursor + 1,
                                g_input_buf + g_input_cursor,
                                g_input_len - g_input_cursor);
                        g_input_buf[g_input_cursor] = ch;
                        g_input_cursor++;
                        g_input_len++;
                    }
                    LeaveCriticalSection(&g_console_cs);
                    if (!echoed) refresh_input();
                }
            }
        }
    }

    g_running = 0;
    if (g_spin_event) SetEvent(g_spin_event);   /* let the spinner exit */
    WaitForSingleObject(wait_h, 2000);
    WaitForSingleObject(spin_h, 500);
    CloseHandle(wait_h);
    CloseHandle(spin_h);
    closesocket(s);
    WSACleanup();
    return 0;
}
