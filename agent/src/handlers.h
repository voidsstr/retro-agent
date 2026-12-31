#ifndef HANDLERS_H
#define HANDLERS_H

#include <winsock2.h>
#include <windows.h>

/* Command dispatch - routes command string to appropriate handler */
void handle_command(SOCKET sock, const char *cmd, DWORD cmd_len);

/* Individual command handlers */
void handle_ping(SOCKET sock);
void handle_sysinfo(SOCKET sock);
void handle_videodiag(SOCKET sock);
void handle_drivers(SOCKET sock, const char *args);
void handle_screenshot(SOCKET sock, const char *args);
void handle_screendiff(SOCKET sock, const char *args);
void handle_clickshot(SOCKET sock, const char *args);
void handle_exec(SOCKET sock, const char *args);
void handle_execw(SOCKET sock, const char *args);
void handle_upload(SOCKET sock, const char *args);
void handle_download(SOCKET sock, const char *args);
void handle_dirlist(SOCKET sock, const char *args);
void handle_mkdir(SOCKET sock, const char *args);
void handle_delete(SOCKET sock, const char *args);
void handle_regread(SOCKET sock, const char *args);
void handle_regwrite(SOCKET sock, const char *args);
void handle_regdelete(SOCKET sock, const char *args);
void handle_pciscan(SOCKET sock);
void handle_proclist(SOCKET sock);
void handle_prockill(SOCKET sock, const char *args);
void handle_quit(SOCKET sock);
void handle_shutdown(SOCKET sock);
void handle_reboot(SOCKET sock);
void agent_self_reboot_9x(const char *label);
/* 1.93.0: the folder GAMESYNC installs titles in (GamesDir, else C:\Games);
 * 0 when a configured GamesDir is unusable. */
int gs_games_dir(char *out, size_t cch);
/* The same; on 0, `why` says what is wrong with GamesDir (1.97.0, QBINDS). */
int gs_games_dir_why(char *out, size_t cch, char *why, size_t why_cch);
/* gamesync.c's driver-install lock, shared with IPXSETUP (1.97.0): one install
 * at a time across DRIVERS UPDATE, DRVUPDATE, the startup driver passes and
 * the NWLink / Win98 IPX installs. enter = 1 if taken; wait = up to 15 min. */
int  agent_install_lock_enter(void);
void agent_install_lock_leave(void);
int  agent_install_lock_wait(void);
/* 1 while a library sync is copying (IPXSETUP never reboots mid-copy). */
int  gamesync_busy(void);

/* qbinds.c (1.97.0) - the fleet's WASD layout for Quake 1 / Quake II: the agent
 * keeps <gamedir>\FLEETKEY.CFG byte-identical to a compiled-in body
 * (agent/shared/qbinds.h). QBINDS [title] reports; QBINDS apply [title] enforces. */
void qbinds_init(void);
int  qbinds_startup(void);
int  qbinds_apply_title(const char *dst_dir, const char *title, int *not_executed);
void handle_qbinds(SOCKET sock, const char *args);

/* favapply.c (1.104.0) - FAVAPPLY [dir]: put the box's STAGED game-server
 * favourites back into the game's own config, at game launch. The host stages
 * them (scripts/gameindex/sync.py); the agent only ever replaces a file whose
 * fingerprint the host recorded, and leaves anything else alone
 * (agent/shared/favapply.h). favapply_cli() is the `-fav [dir]` mode a staged
 * launcher's FLEETRES.BAT calls - it must run BEFORE main()'s single-instance
 * mutex. */
void handle_favapply(SOCKET sock, const char *args);
int  favapply_cli(const char *dir);

/* ipxsetup.c (1.97.0) - install the IPX/SPX protocol: NWLink through INetCfg
 * on Windows 2000/XP, the Win98 SE registry template + VxD payload on 9x
 * (gated by IpxSetup9xTemplateOk=1). IPXSETUP [status] reports; IPXSETUP apply
 * [force] [retry] installs. The startup thread does the same unattended. */
DWORD WINAPI ipxsetup_thread(LPVOID param);
/* 1.106.0: identify disc titles, install a mounter, mount images (discprep.c) */
DWORD WINAPI discprep_thread(LPVOID param);
void handle_ipxsetup(SOCKET sock, const char *args);
void ipxsetup_init(void);
/* main.c: 1 when one thread serves every client (Win9x multiplex mode). */
int  agent_multiplex_mode(void);
void handle_netmap(SOCKET sock, const char *args);
void handle_netunmap(SOCKET sock, const char *args);
void handle_filecopy(SOCKET sock, const char *args);
void handle_launch(SOCKET sock, const char *args);
void handle_winlist(SOCKET sock);
void handle_uiclick(SOCKET sock, const char *args);
void ui_click_at(int x, int y, int right, int dbl);
void handle_uidrag(SOCKET sock, const char *args);
void handle_uikey(SOCKET sock, const char *args);
void handle_monitor(SOCKET sock, const char *args);
void handle_drvsnapshot(SOCKET sock, const char *args);
void handle_autologin(SOCKET sock, const char *args);
void handle_service(SOCKET sock, const char *args);
void handle_smartinfo(SOCKET sock);
void handle_gameindex(SOCKET sock, const char *args);
void handle_gamesync(SOCKET sock, const char *args);
void handle_drvupdate(SOCKET sock, const char *args);
/* HWPROFILE (hwprofile.c): the machine's stable hardware fingerprint - CPUID
 * vendor/family/features, real clock, real RAM, the ACTIVE display adapter's
 * PCI ids and video RAM, OS level, DirectX. gamesync's capability gate runs on
 * the same struct, so what the gate decides on is what HWPROFILE reports. */
void handle_hwprofile(SOCKET sock, const char *args);
struct gg_profile_s;
void hwprofile_build(struct gg_profile_s *p);
/* The same document HWPROFILE returns, as a heap buffer the caller HeapFree()s.
 * hwpublish.c writes THIS onto the share, so the record the documentation is
 * rendered from is the same probe the command reports. */
char *hwprofile_json(void);

/* hwextra.c's emitters take util.h's json_t, which is an anonymous-struct
 * typedef and therefore cannot be forward-declared. They live in
 * agent/src/hwextra.h instead, so handlers.h stays free of that include. */

/* HWPUBLISH (hwpublish.c): put this box's hardware record on the share, so the
 * fleet documentation is measured rather than remembered. The thread does it on
 * every startup (retrowall's pattern - once-at-onboarding is how documentation
 * goes stale); the command does it now and says exactly what happened, so a
 * publish can be VERIFIED rather than inferred from a log line. */
DWORD WINAPI hwpublish_thread(LPVOID param);
void handle_hwpublish(SOCKET sock, const char *args);
void gamesync_init(void);
DWORD WINAPI gamesync_thread(LPVOID param);
void handle_iconarrange(SOCKET sock, const char *args);

/* ------------------------------------------------------------------------
 * GAMERES - the monitor, and the per-box resolution GAMESYNC writes into each
 * staged title's own configuration.
 *
 *   GAMERES              report the panel, every mode the driver offers, and
 *                        the target derived from them, as JSON. It reports the
 *                        POST-CONDITION rather than "OK", for the same reason
 *                        ICONARRANGE does: a log line saying we set a mode is
 *                        not evidence that the mode is set.
 *   GAMERES APPLY [t]    run the pass now over every installed title, or one;
 *                        the reply carries the post-apply VERIFY counts.
 *   GAMERES VERIFY [t]   READ-ONLY: every installed title (every directory in
 *                        the games folder), per config target expected vs
 *                        found and ok/wrong/absent, whether each launcher
 *                        calls FLEETRES.BAT, and the resolution the title is
 *                        meant to get here (engine_cap where the engine, not
 *                        the pass, is the limit).
 *
 * gamesync.c calls gameres_apply_title() at the end of each title's sync -
 * after gs_merge_reg(), because a staged install.reg is a constant shipped to
 * eight different monitors and Half-Life's re-pins the shared GoldSrc mode key
 * to 1024x768 on every box on every sync.
 * ---------------------------------------------------------------------- */
void handle_gameres(SOCKET sock, const char *args);
void gameres_probe(void);
/* Is the display this agent sees the box's monitor? (1.104.2,
 * agent/shared/dispblind.h) DB_SEEING (0) when it is; otherwise the DB_*
 * reason, written to `why`: Safe Mode, base video, session 0, or - once
 * gameres_probe() has run - no EDID on Windows' VGA fallback. Nothing
 * derived from the display may be WRITTEN unless this says DB_SEEING. */
int  gameres_display_verdict(char *why, int cch);
/* 0 = Safe Mode or base video: the hardware profile reads gpu 0000:0000, so
 * GAMESYNC's gate and the published inventory must wait for a normal boot. */
int  gameres_profile_trustworthy(char *why, int cch);
/* 1 = this process runs in Vista+ session 0 (no monitor). */
int  gameres_in_session0(void);
int  gameres_apply_title(const char *dst_dir, const char *title,
                         int *absent_out);
int  gameres_has_rules(const char *title);
/* The VERIFY pass at the end of a GAMESYNC run: logs a summary and one line
 * per wrong/absent target, returns the title count (-1: games folder
 * unusable) and the wrong/absent target counts for GAMESYNC STATUS. */
int  gameres_verify_sync(int *wrong, int *absent);
/* The ledger of files the pass rewrote (agent/shared/grledger.h): GAMESYNC
 * keeps such a file instead of copying the library's back over it while
 * neither the library's copy nor the box's has changed since. gameres_init()
 * runs once at startup (gamesync_init) before any thread can use it. */
void gameres_init(void);
int  gameres_ledger_lookup(const char *dst, long long *base_size,
                           long long *base_time, long long *out_size,
                           long long *out_time);
void gameres_ledger_forget(const char *dst);
void gameres_ledger_save(void);
/* The title whose rule owns this registry value (root "HKLM"/"HKCU"), or
 * NULL. gs_merge_reg() leaves such a value as the pass last set it. */
const char *gameres_reg_owner(const char *root, const char *subkey,
                              const char *name);
/* Raise the PERSISTED desktop refresh to the highest rate the monitor supports
 * at the mode it is already in - upward only, resolution untouched, and only
 * with an EDID to bound it. It is how the engines with no refresh setting of
 * their own (Quake II and GoldSrc carry no refresh cvar at all) get the
 * monitor's best rate. Must run BEFORE gameres_apply_title(). */
int  gameres_apply_display(void);

/* Detect the monitor and set every installed game to a mode it supports, on
 * EVERY agent start. Called from the gamesync startup thread ABOVE the
 * gamesync.done marker return - that return is the normal path on a
 * provisioned box, and until 1.98.0 it meant a box whose monitor changed kept
 * the old panel's resolutions forever. Returns values changed, -1 if refused
 * (modern host, or the games folder is unusable). HKLM\Software\RetroAgent\
 * GameRes=0 switches it off; GameResBoot records each run. */
int  gameres_startup(void);
/* Apply the fleet's desktop icon layout. Auto Arrange by default; the legacy
 * icon bay when HKLM\Software\RetroAgent\IconAutoArrange is 0. Called on
 * every agent startup, after a GAMESYNC, and by the ICONARRANGE command.
 * See the block comment in gamesync.c - the two layouts are exclusive. */
void gs_desktop_icons_apply(void);
/* force=1 always does a full pass (the ICONARRANGE command); force=0 is the
 * routine startup pass and does nothing when the setting is already right. */
void gs_desktop_icons_apply_ex(int force);
void gameindex_init(void);
DWORD WINAPI gameindex_thread(LPVOID param);
void handle_displaycfg(SOCKET sock, const char *args);
void handle_audioinfo(SOCKET sock);
void handle_sysfix(SOCKET sock, const char *args);
void handle_licstatus(SOCKET sock, const char *args);
void handle_wpasave(SOCKET sock, const char *args);
void handle_wpaload(SOCKET sock, const char *args);
/* Shared with the provisioning path so the command and the automatic restore
 * cannot drift apart. Returns 1 if a file was restored. */
int  wpa_restore_from(const char *dir, char *msg, DWORD msg_cch);
void handle_automap(SOCKET sock, const char *args);
void handle_prompt_push(SOCKET sock, const char *args);
void handle_prompt_pop(SOCKET sock);
void handle_prompt_wait(SOCKET sock, const char *args);
void handle_log_append(SOCKET sock, const char *args);
void handle_log_append2(SOCKET sock, const char *args);
void handle_log_read(SOCKET sock, const char *args);
void handle_log_wait(SOCKET sock, const char *args);
void handle_log_clear(SOCKET sock);
void handle_proxy_get(SOCKET sock);
void handle_proxy_set(SOCKET sock, const char *args);
void handle_status_set(SOCKET sock, const char *args);
void handle_status_get(SOCKET sock);
void handle_status_wait(SOCKET sock, const char *args);

/* Fleet AI transport (ai.c) - proxies to retro-infer --serve on :9896 */
void handle_ai_hello(SOCKET sock);
void handle_ai_restart(SOCKET sock);
void handle_ai_enable(SOCKET sock);
void handle_ai_disable(SOCKET sock);
int  ai_engine_enabled(void);
void handle_model_load(SOCKET sock, const char *args);
void handle_model_unload(SOCKET sock, const char *args);
void handle_model_list(SOCKET sock);
void handle_infer_run(SOCKET sock, const char *args);
void handle_tensor(SOCKET sock, const char *args);
void handle_ai_raw(SOCKET sock, const char *args);
void handle_ai_rawp(SOCKET sock, const char *args);
/* Startup AI readiness status (console + log) */
DWORD WINAPI ai_status_thread(LPVOID param);

/* Auto-map network drives at startup (no socket needed) */
void automap_run_all(void);

/* Silently apply all system fixes at startup */
void sysfix_apply_startup(void);

/* Self-update from network share (runs as background thread) */
DWORD WINAPI autoupdate_thread(LPVOID param);
void sharepath_migrate(void);

/* Apply staged retro wallpaper rotation + park desktop icons at startup.
 * retrowall_thread waits briefly for the shell then calls retrowall_apply_startup. */
void retrowall_apply_startup(void);
DWORD WINAPI retrowall_thread(LPVOID param);

/* ONBOARD was REMOVED in v1.71.0. It mapped the share, ran a generated batch
 * that unzipped a hand-maintained game list, and gated each game on four
 * coarse ONB_* capability flags the agent exported as environment variables.
 * GAMESYNC does all of it better and unconditionally: it copies the staged
 * library (which is the source of truth for what a game IS), merges
 * install.reg, builds the desktop shortcuts, stages the wallpapers and parks
 * the icons - and, as of this version, decides per title whether the machine
 * can actually run it. The capability detection that made onboarding worth
 * having did not go away; it moved into hwprofile.c, where it reports a real
 * clock, real RAM, CPUID feature bits and the active adapter's PCI ids
 * instead of four booleans.
 *
 */

/* RESTART: relaunch via a detached batch, then stop. Use this instead of
 * QUIT for remote restarts — nothing supervises the agent on Win9x. */
void handle_restart(SOCKET sock);

/* DOS program staging: on a DOS-capable OS (Windows 9x/ME, which boot DOS
 * 7.x), pull DOSCHAT.EXE + DOSGAME.EXE and their payloads from the share
 * into C:\DOSCHAT and C:\DOSGAME. No-op on the NT family. */
int  dosstage_os_is_dos_capable(void);
void dosstage_run(int force);
DWORD WINAPI dosstage_thread(LPVOID param);
void handle_dosstage(SOCKET sock, const char *args);

/* DRIVERS STATUS / PLAN (1.88.0): gamesync.c on NT, drv9x.c on Win9x */
void gs_drivers_status(SOCKET sock, int plan);
void gs_drivers_update(SOCKET sock, const char *args);
void drv9x_status(SOCKET sock, int plan);

/* monpower.c - the monitor never powers off; the screensaver runs (1.96.0) */
void monpower_apply_startup(void);
void handle_monpower(SOCKET sock, const char *args);
void handle_discprep(SOCKET sock, const char *args);

/* postskip.c - Compaq Deskpro 2000: keep CMOS 2Dh bit 3 (POST skips the F1 wait) set */
DWORD WINAPI postskip_thread(LPVOID param);
void handle_postskip(SOCKET sock, const char *args);

/* pcirescue.c - Win9x: re-enumerate PCI when an installed device has no devnode */
DWORD WINAPI pcirescue_thread(LPVOID param);

/* clockfix.c - a clock that is YEARS wrong (dead CMOS battery) is set from the NAS */
DWORD WINAPI clockfix_thread(LPVOID param);
int clockfix_finished(void);   /* 1 once the startup clock pass has returned */
void clockfix_mark_finished(void);  /* the clockfix thread never started */
void handle_pcirescan(SOCKET sock, const char *args);

/* Ceiling, in ms, on a long-poll that BLOCKS. 0 = no extra cap.
 *
 * On Win9x the agent is forced into MULTIPLEX mode — ONE thread serves every
 * client, because threaded TLS is unsafe there. A blocking 30s LOG_WAIT then
 * stalls EVERY other client: the local chat client's long-polls made the
 * Deskpro unreachable to the whole network while it happily served localhost
 * (hardware-diagnosed 2026-07-29: a remote AUTH sat unprocessed for 90s).
 * The 1 s clamp that fixed that still serialised the pollers into one-second
 * stalls, so multiplex long-polls are now PARKED instead (chatproxy.h) and
 * run their full requested length without blocking anyone. This clamp only
 * still guards a blocking wait in multiplex mode, which parking never takes. */
extern int g_longpoll_max_ms;

/* Shared flag for graceful shutdown */
extern volatile int g_running;

/* Set while a REBOOT/SHUTDOWN is being negotiated. On Win9x the agent must
 * NOT exit during that window - the process that asked for the shutdown
 * dying mid-negotiation cancels it - so the console control handler checks
 * this before honouring a LOGOFF/SHUTDOWN event by stopping the agent. */
extern volatile int g_power_pending;

/* Service mode support (service.c) */
extern int g_service_mode;
int  try_service_start(void);
void service_report_running(void);

/* Core agent loop (main.c) - called from main() or ServiceMain */
void agent_run(void);

/* Watchdog (watchdog.c): recovers the agent when a command wedges behind a
 * hung fullscreen game (Glide lock). main.c sets g_cmd_inflight/g_cmd_start
 * around each handle_command call. */
DWORD WINAPI watchdog_thread(LPVOID param);
extern volatile LONG  g_cmd_inflight;
extern volatile DWORD g_cmd_start;

#endif /* HANDLERS_H */
