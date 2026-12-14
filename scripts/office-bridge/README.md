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
   request). Retail XP has no driver for it, and **the `b06nd` "Monolithic
   Driver" the PXE image carries is NOT the answer**: it is Broadcom's RIS
   driver. It works in text-mode setup, but XP refuses its INF
   (`excludefromselect`), and once forced on it fails with **Code 10**. Use
   Broadcom's two-part driver from IBM's package
   `brcm_dd_nic_5.2.17.0c_windows_32-64.exe`
   (https://download4.boulder.ibm.com/sar/CMA/XSA/, SHA-256 `4191153b...`,
   unzips on macOS), taking the **`W2K3_W2K8`** folders, which carry the XP
   sections:
   - `b06bdrv\` (bus driver `bxvbdx.sys` 5.2.22, `ntx86.5.1` → `bcm5708c_x86wxp`):
     Update Driver → Have Disk on the PCI device.
   - `l4nd_w2k3\` (`bxnd52x.sys` 5.2.17; its `ntx86.5.1.1` section disables
     TOE for XP): installed on the `B06BDRV\L2ND&PCI_164C14E4` child the bus
     driver creates, through "Search ... include this location". Its INF has
     `excludefromselect`, so Have Disk will not offer it.
   The `W2K` folder's `bxnd.inf` is the same INF but lacks `bxnd52x.sys`.
2. `xp-setup.bat`, with `retro_agent.exe` beside it. It turns the firewall off
   (retail XP ships it on), applies fleet auto-login, installs the agent plus
   its Run key, and prints the box's IP.

**If the Mac's Tailscale APP is on the retro tailnet too** (fine, it is a
separate node), it must NOT accept routes: `tailscale set --accept-routes=false`.
The app accepts them by default. It then routes the box's IP into its utun, and
the bridge's own connection to the box loops back into the tailnet, so the box
becomes unreachable from home and from the Mac (measured 2026-12-01). `status`
reports this as `LOOP`.

## Every office visit — nothing to do (login item)

```bash
scripts/office-bridge/office-bridge.sh start 192.168.4.138   # once: saves the box list
scripts/office-bridge/office-bridge.sh enable                # once: login item
```

`enable` installs `~/Library/LaunchAgents/com.retrofleet.office-bridge.plist`.
launchd starts the bridge at every login and restarts it within ~30 s if it
dies (both verified 2026-12-02). It runs a copy of this script kept in the
state dir, so removing or switching a git worktree cannot break it. At login it
re-advertises whatever `start` last saved (`~/.retro-fleet/office-bridge/boxes`).
It holds the Mac awake **only on AC power** (`caffeinate -s`); on battery the
Mac sleeps normally and the box drops off until it wakes.

```bash
scripts/office-bridge/office-bridge.sh status    # route approved? agent answering? LOOP?
scripts/office-bridge/office-bridge.sh stop      # off until the next login (launchd bootout)
scripts/office-bridge/office-bridge.sh disable   # remove the login item entirely
```

Right after a restart `status` can show `NOT APPROVED` for a few seconds, until
the control server sends the approved routes. Re-run it before acting.

`status` exits non-zero unless every advertised route is approved **and** the
agent answers on `:9898` from the Mac, so a "running" bridge that cannot
actually reach the box does not read as healthy. Give the box a DHCP
reservation on the office router, or re-run `start` with the new IP.

**Broadcast discovery (UDP 9899) does not cross a subnet route.** The fleet tools
must address the box by IP: `RetroConnection('192.168.4.NN', 9898)`. The chat
daemon claims the box once its IP is a line in `~/.retro-fleet/extra-hosts.txt`
on the daemon's host. It re-reads that file when it changes, and between
visits the box is simply unclaimed (see "Hosts outside 192.168.1.0/24" in
[`../README-chat-brain.md`](../README-chat-brain.md)).

## The home share for the office box (GAMESYNC, auto-update)

The agent has `\\192.168.1.122\files` compiled in, and the office box sends
`192.168.1.x` to the office router. Three pieces make that address work from the
office, without changing anything on the box but one route:

```
XP box --(route 192.168.1.122 -> Mac)--> Mac (192.168.1.122 held on lo0) :445/:139
       share-relay.py --SOCKS5 localhost:1055--> office-bridge (userspace)
       --tailnet--> home node advertising 192.168.1.122/32 --> NAS
```

1. **Home, once (sudo on the dev host):**
   `echo 'net.ipv4.ip_forward = 1' | sudo tee /etc/sysctl.d/99-tailscale.conf && sudo sysctl -p /etc/sysctl.d/99-tailscale.conf`
   then `sudo tailscale set --advertise-routes=192.168.1.122/32`, and approve that
   route in the admin console. Only the NAS is advertised, not the home /24.
2. **This Mac, once:** `sudo scripts/office-bridge/install-nas-alias.sh`. It
   installs a root LaunchDaemon whose watcher holds `192.168.1.122` as a **lo0**
   alias, with `net.inet.ip.check_interface=0`, while en0 is on the office subnet,
   and removes both (restoring the recorded `check_interface`) anywhere else,
   checking every 2 s. At home 192.168.1.122 is the real NAS. It also removes the
   old pf redirect. Undo with `--remove`; log `/var/log/retro-office-nas-alias.log`.
3. **The relay** listens on `*:445` and `*:139` (the only way an unprivileged
   process binds a port below 1024 on macOS) and serves only connections made
   TO 192.168.1.122 FROM the office subnet while the Mac is in the office.
4. **The box's route is automatic.** `share-relay.py` (run by the login item)
   sets `route -p add 192.168.1.122 mask 255.255.255.255 <Mac office IP>` through
   the agent and reads `route print` back. It does this again whenever the Mac's
   DHCP address changes, and never while the Mac is off-site.

`status` prints a `share:` line (relay listening, where the alias is, NAS
reachable through the tailnet). The relay logs to
`~/.retro-fleet/office-bridge/share-relay.log`.

### Three designs that did NOT work (measured 2026-12-14, Darwin 24.6)

- **pf `rdr ... -> (en0) port 14450`** (the first design). pf matched and
  translated every SYN, the stack answered none, and the rule also black-holed
  DIRECT connections to `<mac>:14450`: a plain listener there was unreachable from
  the box while one on 14451 answered, and flushing the anchor fixed 14450 at once.
- **pf `rdr ... -> 127.0.0.1 port 14450`**, with or without IP forwarding:
  translated (`127.0.0.1:14450 <- 192.168.1.122:445`), never answered.
- **The alias on en0.** The box's connections arrived, but tailscaled treats every
  address on a real interface as a local route that beats the advertised
  `192.168.1.122/32`, so the relay's own SOCKS dial for the NAS came back to the
  relay (`refused 192.168.1.122 -> 192.168.1.122`). On lo0 it goes home.
  `status` flags an en0 alias as a loop.

The login item's service script must be the current one: a service started
before the relay restart loop existed does not respawn a relay that exits.
`office-bridge.sh enable` reinstalls and restarts it.

### Speed: XP's SMB1 is bound by the round trip, not by bandwidth

Measured 2026-12-14: an HTTP download from the home host through the bridge's
SOCKS port ran at **~25 MB/s in one stream**, but the box copied a 62.7 MB file
from the share at **~1.2 MB/s**. XP's redirector reads ~60 KB per request and
waits for each reply, and every request crosses box -> Mac (5-6 ms) -> tailnet
(26 ms, direct, no DERP) -> NAS and back, so ~60 KB / ~32 ms is the ceiling
however fast either internet connection is. A full GAMESYNC of a fresh box over
this path takes many hours. To go faster the bulk copy has to stop paying one
WAN round trip per block (a local copy of the library at the office, or a
pipelined transfer), not get more bandwidth.

**Everything else is inbound only.** Apart from the NAS (above), the box cannot
reach home addresses: game servers, other fleet boxes and the tailnet are off
limits to anything the box itself starts.
