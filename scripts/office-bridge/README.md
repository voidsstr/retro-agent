# Office bridge — an off-site XP box on the retro tailnet, through this Mac

The HP ProLiant ML350 G5 at the office runs Windows XP on a wifi extender's LAN
(`192.168.4.0/22`). XP cannot run Tailscale, and the box only needs to be on
the fleet while someone is in the office with the Mac. So **the Mac is the
subnet router**: `office-bridge.sh` advertises that one box to the retro tailnet,
and the dev host / whitebeast reach its agent on `:9898` as if it were local.

```
dev host / whitebeast ──tailnet──▶ Mac (office-bridge) ──office LAN──▶ XP box :9898
```

## Why it is built this way

- **A second `tailscaled`, separate from the Tailscale app.** The app on this Mac
  is logged into a *different* (work) tailnet and can be on only one at a time.
  The bridge has its own state dir (`~/.retro-fleet/office-bridge`), socket and
  UDP port (41642), so starting or stopping it never touches the app. Every CLI
  call goes through one wrapper that pins the socket (a bare `tailscale` would
  talk to the work tailnet). `tests/python/test_office_bridge.py` guards this.
- **Userspace networking.** No utun, no kernel routes, no root, no IP
  forwarding. Tailnet connections end on the Mac and reopen to the box, so the
  box sees the Mac as its peer and the office router needs no route back.
- **Only `/32`s are advertised**, never the office subnet: the retro tailnet
  sees just the retro boxes named on the command line.
- **The Mac is kept awake** (`caffeinate -i -w <tailscaled pid>`) while the
  bridge runs.
- **Built from source with Go from go.dev**, not Homebrew. Brew here runs under
  Rosetta with Command Line Tools too old for macOS 15 and refuses every build.
  `install` checksum-verifies the Go tarball against go.dev's release index. The
  ~1 GB of module and build caches is deleted afterwards, because the disk runs
  nearly full.

## One-time setup

```bash
scripts/office-bridge/office-bridge.sh install   # ~2 min; ~60 MB left in ~/.retro-fleet/office-bridge
scripts/office-bridge/office-bridge.sh login     # opens a URL: log in with the RETRO tailnet account
```

In the **retro** tailnet:
- The first `start` advertises a route, which must be **approved** in the
  admin console (Machines → `office-bridge` → Edit route settings). `status`
  says `NOT APPROVED` until it is.
- Every machine that must reach the box needs to accept routes. Windows
  (whitebeast) does by default. On Linux (the dev host), run
  `sudo tailscale set --accept-routes`.
- If the tailnet has ACLs, they must allow those machines to reach
  `<box-ip>:9898`.

On the **XP box** (once):
1. The NIC driver. The ML350 G5's NC373i is a Broadcom BCM5708C NetXtreme II
   (`PCI\VEN_14E4&DEV_164C&SUBSYS_7038103C`, read from the box's own PXE/BINL
   request). Retail XP has no driver for it. The PXE image's `I386` carries
   `b06nd.inf` + `b06nd51x.sys` (the same driver text-mode setup ran), but
   **XP refuses that INF as shipped**: it is Broadcom's RIS INF, with
   `[controlflags] excludefromselect = *`, which hides every model from Have
   Disk / Add Hardware. Delete that section (and the `catalogfile` line, since no
   `.cat` ships) and install through Update Driver → "Search for the best driver
   in these locations" → that folder → Continue Anyway.
2. `xp-setup.bat`, with `retro_agent.exe` beside it. It turns the firewall off
   (retail XP ships it on), applies fleet auto-login, installs the agent plus
   its Run key, and prints the box's IP.

## Every office visit

```bash
scripts/office-bridge/office-bridge.sh start 192.168.4.NN   # the XP box's IP
scripts/office-bridge/office-bridge.sh status               # route approved? agent answering?
# ... use the box from the fleet ...
scripts/office-bridge/office-bridge.sh stop
```

`status` exits non-zero unless every advertised route is approved **and** the
agent answers on `:9898` from the Mac, so a "running" bridge that cannot
actually reach the box does not read as healthy. Give the box a DHCP
reservation on the office router, or re-run `start` with the new IP.

**Broadcast discovery (UDP 9899) does not cross a subnet route.** The fleet tools
must address the box by IP: `RetroConnection('192.168.4.NN', 9898)`.

**Inbound only.** The bridge carries tailnet traffic TO the box. The box cannot
reach home addresses (the NAS share, game servers) through it, so agent
auto-update and `GAMESYNC` from `\\192.168.1.122` do not work there.
