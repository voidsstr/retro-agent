#!/usr/bin/env python3
"""
Minimal PXE stack for the retro fleet: proxyDHCP + TFTP, pure stdlib.

Runs natively on Windows (whitebeast, 192.168.1.249) - NOT in WSL, because WSL2
is NAT'd and never sees the fleet's broadcast domain.

proxyDHCP means we do NOT hand out IP addresses: the LAN's existing DHCP server
keeps doing that, and we only answer the PXE-specific part (next-server + boot
file name).  That makes it safe to leave running on a shared network.

Usage:  python pxe_server.py [--config pxe_config.json]
"""

import argparse
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time

MAGIC_COOKIE = b'\x63\x82\x53\x63'

DHCP_DISCOVER, DHCP_OFFER, DHCP_REQUEST, DHCP_ACK, DHCP_INFORM = 1, 2, 3, 5, 8


# BINL lives beside us; a PXE-booted setupldr cannot install without it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import binl                                                   # noqa: E402
import pxe_rogue                                              # noqa: E402


def log(msg):
    ts = time.strftime('%H:%M:%S')
    line = f'[{ts}] {msg}'
    print(line, flush=True)
    if LOGFILE:
        try:
            with open(LOGFILE, 'a', encoding='ascii', errors='replace') as fh:
                fh.write(line + '\n')
        except OSError:
            pass


LOGFILE = None


# --------------------------------------------------------------------------
# DHCP packet helpers
# --------------------------------------------------------------------------

def parse_options(data):
    """Return {code: bytes} from the option area of a DHCP packet."""
    opts = {}
    if len(data) < 240 or data[236:240] != MAGIC_COOKIE:
        return opts
    i = 240
    while i < len(data):
        code = data[i]
        if code == 255:
            break
        if code == 0:
            i += 1
            continue
        if i + 1 >= len(data):
            break
        ln = data[i + 1]
        opts[code] = data[i + 2:i + 2 + ln]
        i += 2 + ln
    return opts


def opt(code, payload):
    if isinstance(payload, str):
        payload = payload.encode('ascii')
    return bytes([code, len(payload)]) + payload


class Request:
    def __init__(self, data, addr):
        self.data = data
        self.addr = addr
        self.op = data[0]
        self.xid = data[4:8]
        self.secs = data[8:10]
        self.flags = data[10:12]
        self.ciaddr = data[12:16]
        self.giaddr = data[24:28]
        self.chaddr = data[28:44]
        self.opts = parse_options(data)
        self.msgtype = self.opts.get(53, b'\x00')[0]
        self.vendor = self.opts.get(60, b'')
        self.arch = struct.unpack('!H', self.opts[93])[0] if len(self.opts.get(93, b'')) == 2 else 0

    @property
    def mac(self):
        return ':'.join('%02x' % b for b in self.chaddr[:6])

    @property
    def is_pxe(self):
        return self.vendor.startswith(b'PXEClient')


# --------------------------------------------------------------------------
# serve-once hold
# --------------------------------------------------------------------------

def mac_for_ip(ip):
    """MAC of a same-segment host, from the kernel ARP cache.

    TFTP only ever learns the client's IP, but the hold has to be keyed on
    something stable across the reboot - and the whole point is that the IP may
    change. The client has just DHCPed and talked to us, so it is in the cache.
    """
    try:
        with open('/proc/net/arp', encoding='ascii') as fh:
            next(fh, None)
            for line in fh:
                f = line.split()
                if len(f) >= 4 and f[0] == ip and f[3] != '00:00:00:00:00:00':
                    return f[3].lower()
    except FileNotFoundError:
        # Windows has no /proc/net/arp. Returning None here meant the Windows
        # copy of this server could NEVER arm a hold - it re-offered a boot file
        # on every reboot, installed machines included, and nothing said so.
        return pxe_rogue.mac_for_ip_windows(ip)
    except OSError:
        pass
    return None


class BootHold:
    """Serve a machine once, then stand aside until released.

    WHY THIS EXISTS. A proxyDHCP server cannot tell a bare machine from one
    that has just finished installing - both send the same DISCOVER. So if
    network boot stays ahead of the disk in the BIOS order, the machine PXE
    boots again the moment text-mode setup reboots it, setup starts over, and
    with AutoPartition/Repartition in winnt.sif it REPARTITIONS AND REFORMATS
    the disk it was halfway through installing. The install can never finish,
    and nothing in the log looks like an error: it reads as a tidy, identical
    boot sequence every few minutes. Observed on the Gateway 550
    (00:d0:b7:40:96:a9) on 2026-08-27, looping every 5.5 minutes.

    A hold is armed when the machine successfully DOWNLOADS the boot file, not
    when it is offered one. Offers get retried several times within a single
    boot - the Intel Boot Agent here sends three - so arming on the offer would
    block the very boot it was meant to allow. A completed download means the
    ROM is committed and setup is starting.

    Retries inside one boot are unaffected: by the time the download finishes,
    the ROM already has the offer it needs.
    """

    def __init__(self, path, hold_seconds, grace_seconds=900, blocked=()):
        self.path = path
        self.hold = int(hold_seconds or 0)
        self.grace = int(grace_seconds or 0)
        # PERMANENT block, independent of the timed hold. The timed hold always
        # expires - six hours later a machine that boots from the network first
        # reinstalls itself, which is how an ASUS box lost a finished install on
        # 2026-09-02. Anything in here is never offered a boot file at all,
        # until it is explicitly unblocked.
        #
        # Do NOT try to fake this by writing a future timestamp into
        # pxe_state.json: with retry_grace_seconds at 0 a negative age still
        # satisfies `age < self.grace` below, so the machine lands in the retry
        # branch and gets RE-OFFERED - the exact opposite of blocking it.
        self.blocked = {m.strip().lower() for m in (blocked or ()) if m.strip()}
        # How many times a machine may be re-served inside the grace window
        # before we conclude it is looping rather than retrying.
        self.max_retries = 2
        self.retries = {}
        self.lock = threading.Lock()
        self.served = {}
        self.mtime = None
        if self.hold:
            self._load()

    def _load(self):
        try:
            with open(self.path, encoding='ascii') as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self.served = {k.lower(): float(v) for k, v in data.items()}
        except (OSError, ValueError):
            self.served = {}
        self._stamp()

    def _stamp(self):
        try:
            self.mtime = os.stat(self.path).st_mtime
        except OSError:
            self.mtime = None

    def _refresh(self):
        """Re-read the state file if something else changed it.

        `--release` runs as a SEPARATE process: it can only rewrite the file,
        it cannot reach into the running server. Without this the running
        server keeps its stale in-memory copy, happily overwrites the file on
        its next arm, and the release silently does nothing - which looks
        exactly like the hold being broken. Caller must hold the lock.
        """
        try:
            cur = os.stat(self.path).st_mtime
        except OSError:
            return
        if cur != self.mtime:
            try:
                with open(self.path, encoding='ascii') as fh:
                    data = json.load(fh)
                self.served = ({k.lower(): float(v) for k, v in data.items()}
                               if isinstance(data, dict) else {})
                log('boot-hold: reloaded state changed by another process')
            except (OSError, ValueError):
                pass
            self.mtime = cur

    def _save(self):
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w', encoding='ascii') as fh:
                json.dump(self.served, fh)
            os.replace(tmp, self.path)
        except OSError as exc:
            log(f'boot-hold: cannot write {self.path}: {exc}')
        self._stamp()

    def held(self, mac):
        """True if this MAC should NOT be offered a boot file right now.

        The hold exists to stop a machine reinstalling itself in a loop. But it
        armed on the boot-file DOWNLOAD, which means a machine that downloaded
        and then FAILED was locked out for six hours - and the operator, quite
        reasonably retrying, got 'no boot image provided' from a server that was
        refusing on purpose and saying so only in its own log. That happened on
        2026-08-27 and cost a diagnosis cycle.

        So there is a grace window. Coming back within it means the install did
        not get far enough to be worth protecting - text-mode setup takes far
        longer than the grace period, so a machine that reappears this quickly
        cannot have finished. Past the window, the original logic applies: a
        returning machine is one that installed and is now booting the wrong
        device, and must be left alone.
        """
        if mac and mac.lower() in self.blocked:
            return True
        if not self.hold or not mac:
            return False
        with self.lock:
            self._refresh()
            ts = self.served.get(mac.lower())
        if ts is None:
            return False
        age = time.time() - ts
        if age < self.grace:
            # The grace exists so a FAILED install can be retried without
            # waiting six hours. It must not become an unlimited licence: a
            # machine that reboots every ten minutes lands inside the window
            # every time and is re-served forever, which is precisely the
            # reinstall loop the hold was written to prevent. Seen on
            # 00:13:d4:a4:a4:13 - six cycles in under an hour, each one wiping
            # the disk and starting again.
            n = self.retries.get(mac.lower(), 0)
            if n < self.max_retries:
                self.retries[mac.lower()] = n + 1
                log(f'boot-hold: {mac} returned after {int(age)}s - re-offering '
                    f'(retry {n + 1} of {self.max_retries} inside the '
                    f'{self.grace}s grace)')
                return False
            log(f'boot-hold: {mac} has now been served {n + 1} times inside the '
                f'grace window - HOLDING. It is looping, not retrying; something '
                f'is failing during setup. --release {mac} once that is fixed.')
            return True
        return age < self.hold

    def arm(self, mac):
        if not self.hold or not mac:
            return
        with self.lock:
            self._refresh()
            self.served[mac.lower()] = time.time()
            self._save()
        log(f'boot-hold: armed for {mac} - not offering again for {self.hold}s '
            f'(release with --release {mac})')

    def release(self, mac):
        with self.lock:
            if mac == 'all':
                n = len(self.served)
                self.served = {}
            else:
                n = 1 if self.served.pop(mac.lower(), None) is not None else 0
            self._save()
        return n

    def listing(self):
        now = time.time()
        with self.lock:
            return sorted((m, max(0, int(self.hold - (now - t))))
                          for m, t in self.served.items())


class ChosenInstalls:
    """PCs whose NEXT network boot gets the unattended installer: {mac: expiry}.

    WHY NOT CHAIN IT FROM THE MENU. XP's SETUPLDR reads the name of its answer
    file out of the boot ROM's cached DHCP reply. Started from iPXE it finds
    iPXE's reply there, asks for a garbage file name and stops at "INF file is
    corrupt or missing" (measured 2026-12-28). So the menu records the choice
    here and restarts the PC, and its own ROM then loads XP the normal way.

    In a file because --release is a separate process. Used up when the PC
    downloads the installer, so the reboot during Setup cannot start it again.
    """
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()

    def _load(self):
        try:
            with open(self.path, encoding='ascii') as fh:
                data = json.load(fh)
            now = time.time()
            return {m: float(t) for m, t in data.items() if float(t) > now}
        except (OSError, ValueError, AttributeError, TypeError):
            return {}

    def _save(self, data):
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='ascii') as fh:
            json.dump(data, fh)
        os.replace(tmp, self.path)

    def wants(self, mac):
        with self.lock:
            return mac.lower() in self._load()

    def choose(self, mac, seconds):
        with self.lock:
            data = self._load()
            data[mac.lower()] = time.time() + seconds
            self._save(data)

    def clear(self, mac):
        with self.lock:
            data = self._load()
            if data.pop((mac or '').lower(), None) is not None:
                self._save(data)


# --------------------------------------------------------------------------
# proxyDHCP
# --------------------------------------------------------------------------

class ProxyDHCP(threading.Thread):
    daemon = True

    def __init__(self, cfg, port):
        super().__init__(name=f'proxydhcp:{port}')
        self.cfg = cfg
        self.port = port
        self.localboot_macs = {m.strip().lower()
                               for m in cfg.get('localboot_macs', ())}

    def bootfile(self, req):
        """Pick the NBP: a per-MAC override first, then the client's
        architecture (option 93), then the default.

        bootfile_by_mac is how ONE machine gets a different install (the
        Windows 7 iPXE chain, win7/undionly.kpxe) while every other machine
        keeps the default. The default is the interactive boot menu.

        unattended_bootfile (XP) repartitions the disk without asking, so a PC
        gets it only when someone asked for it: XP picked in the menu, or
        --release <mac>. It was the default until 2026-12-28, when a new PC
        network-booted in Legacy mode and went straight into it.
        """
        by_mac = {m.strip().lower(): f
                  for m, f in self.cfg.get('bootfile_by_mac', {}).items()}
        if req.mac and req.mac.lower() in by_mac:
            return by_mac[req.mac.lower()]
        unattended = self.cfg.get('unattended_bootfile')
        chosen = self.cfg.get('_chosen')
        if (unattended and chosen is not None and req.mac and req.arch == 0
                and chosen.wants(req.mac)):
            return unattended
        arches = self.cfg.get('bootfile_by_arch', {})
        return arches.get(str(req.arch)) or self.cfg['bootfile']

    def build_localboot_reply(self, req, msgtype):
        """A proxyDHCP answer that tells the ROM to boot its LOCAL DISK.

        WHY. A held machine used to get silence, and most ROMs read silence as
        "no boot server" and fall through to the next boot device. The Intel Boot
        Agent on a Dell Dimension 4600 does not: once no other PXE server was
        answering (2026-09-26), it cycled DHCP DISCOVERs and sat on "DHCP" until
        someone pressed F12. The PXE spec has an explicit answer for this: a
        boot menu (option 43 sub-option 9) whose first item is type 0 - "boot
        from local disk" - and a menu prompt (sub-option 10) with timeout 0,
        which selects that item immediately without showing anything. It is
        what dnsmasq sends for `pxe-service=x86PC,"...",` with no boot file.

        No boot file (field and option 67 empty): nothing to download. Discovery
        control 0x03 turns off broadcast/multicast server discovery, which a
        type-0 item never needs. Opt-in per MAC (localboot_macs) until proven on
        the ROMs this fleet has, because every held reboot passes through here.
        """
        server_ip = socket.inet_aton(self.cfg['server_ip'])
        pkt = bytearray(240)
        pkt[0], pkt[1], pkt[2], pkt[3] = 2, 1, 6, 0
        pkt[4:8] = req.xid
        pkt[10:12] = req.flags
        pkt[12:16] = req.ciaddr
        pkt[20:24] = server_ip
        pkt[24:28] = req.giaddr
        pkt[28:44] = req.chaddr
        pkt[236:240] = MAGIC_COOKIE
        desc = b'Boot from local disk'
        menu = struct.pack('!HB', 0, len(desc)) + desc          # type 0 = local
        prompt = b'\x00' + b'Local boot'                         # timeout 0
        pxe = opt(6, b'\x03') + opt(9, menu) + opt(10, prompt) + b'\xff'
        options = b''
        options += opt(53, bytes([msgtype]))
        options += opt(54, server_ip)
        options += opt(60, b'PXEClient')
        if 97 in req.opts:
            options += opt(97, req.opts[97])
        options += opt(43, pxe)
        options += b'\xff'
        return bytes(pkt) + options

    def build_reply(self, req, msgtype, bootfile):
        server_ip = socket.inet_aton(self.cfg['server_ip'])
        pkt = bytearray(240)
        pkt[0] = 2                      # BOOTREPLY
        pkt[1] = 1                      # ethernet
        pkt[2] = 6
        pkt[3] = 0
        pkt[4:8] = req.xid
        pkt[8:10] = b'\x00\x00'
        pkt[10:12] = req.flags
        pkt[12:16] = req.ciaddr
        pkt[16:20] = b'\x00\x00\x00\x00'   # yiaddr: proxyDHCP never assigns
        pkt[20:24] = server_ip             # siaddr = TFTP server
        pkt[24:28] = req.giaddr
        pkt[28:44] = req.chaddr
        sname = self.cfg['server_ip'].encode('ascii')[:63]
        pkt[44:44 + len(sname)] = sname
        bf = bootfile.encode('ascii')[:127]
        pkt[108:108 + len(bf)] = bf
        pkt[236:240] = MAGIC_COOKIE

        # PXE vendor options - option 6 is PXE_DISCOVERY_CONTROL, a BITFIELD:
        #   0x01  do not do broadcast boot-server discovery
        #   0x02  do not do multicast boot-server discovery
        #   0x04  accept ONLY boot servers named in PXE_BOOT_SERVERS (option 8)
        #   0x08  the boot file is in this offer - download it, skip discovery
        #
        # This used to send 0x07, described in the comment as "no prompt". That
        # is not what 0x04 means. 0x04 tells the ROM to accept only servers
        # from a list we never send, so the Gateway 440BX (Intel Boot Agent)
        # went looking for that list, found nothing, and stopped with
        # "bad or missing server discovery list" - 2026-08-26.
        #
        # 0x0B is what was meant all along: suppress both discovery cycles AND
        # set bit 3, which is the bit that actually says "just use the boot
        # file from this offer". No list needed, because no discovery happens.
        pxe = opt(6, b'\x0b') + b'\xff'

        options = b''
        options += opt(53, bytes([msgtype]))
        options += opt(54, server_ip)
        options += opt(60, b'PXEClient')
        if 97 in req.opts:
            options += opt(97, req.opts[97])
        options += opt(43, pxe)
        options += opt(66, self.cfg['server_ip'])
        options += opt(67, bootfile + '\x00')
        options += b'\xff'
        return bytes(pkt) + options

    def run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        bind_to_device(sock, self.cfg.get('bind_device', ''))
        sock.bind(('', self.port))
        log(f'proxyDHCP listening on UDP {self.port}')
        while True:
            try:
                data, addr = sock.recvfrom(2048)
            except OSError as exc:
                log(f'proxyDHCP recv error: {exc}')
                continue
            # A NetCard Query is 77 bytes beginning 0x81, so it must be
            # handled BEFORE the DHCP sanity check below - that guard is what
            # silently swallowed it and made every network install fail.
            if self.port == 4011 and data[0:4] == binl.NCQ_MAGIC:
                self.handle_ncq(data, addr, sock)
                continue
            if len(data) < 240 or data[0] != 1:
                continue
            try:
                req = Request(data, addr)
            except Exception as exc:            # malformed packet
                log(f'proxyDHCP parse error from {addr}: {exc}')
                continue
            if not req.is_pxe:
                continue
            if req.msgtype == DHCP_DISCOVER:
                reply_type = DHCP_OFFER
            elif req.msgtype in (DHCP_REQUEST, DHCP_INFORM):
                # ONLY on 4011. Answering a DHCPREQUEST on port 67 is what
                # stalled the Gateway 440BX (Intel Boot Agent, 00:d0:b7:...)
                # on 2026-08-26: the client broadcasts its REQUEST and gets
                # TWO acks - the router's, carrying the real lease, and ours,
                # carrying yiaddr 0.0.0.0 because a proxy never assigns. When
                # ours is the one it keeps, the machine has NO IP, and a PXE
                # client with no address cannot open a TFTP session. It waits,
                # times out, and starts the whole DISCOVER again - which in the
                # log looks like OFFER, OFFER, ACK, silence, retry, forever,
                # with the boot side apparently working perfectly.
                #
                # The spec puts this exchange on 4011 for exactly this reason:
                # there it is unicast to the client, cannot race the real DHCP
                # server, and cannot be mistaken for the address assignment.
                if self.port != 4011:
                    continue
                reply_type = DHCP_ACK
            else:
                continue
            hold = self.cfg.get('_hold')
            if hold is not None and hold.held(req.mac):
                # Already installed from us once. Staying quiet is what lets
                # most ROMs fall through to their own disk instead of
                # reinstalling - but not all of them (see localboot_macs).
                if req.mac in self.localboot_macs:
                    try:
                        sock.sendto(self.build_localboot_reply(req, reply_type),
                                    self.dest_for(req, addr))
                        log(f'proxyDHCP HOLD -> {req.mac} (told to boot its local '
                            f'disk; --release {req.mac} to reinstall)')
                    except OSError as exc:
                        log(f'proxyDHCP send error to {req.mac}: {exc}')
                    continue
                log(f'proxyDHCP HOLD -> {req.mac} (already served; '
                    f'--release {req.mac} to reinstall)')
                continue
            bootfile = self.bootfile(req)
            reply = self.build_reply(req, reply_type, bootfile)
            dest = self.dest_for(req, addr)
            try:
                sock.sendto(reply, dest)
                # Answer the rogue-server probe like any client - another copy of
                # this code must stay detectable - but do not log it every sweep.
                if req.mac == pxe_rogue.PROBE_MAC_TEXT:
                    continue
                log(f'proxyDHCP {"OFFER" if reply_type == DHCP_OFFER else "ACK"} '
                    f'-> {req.mac} arch={req.arch} via {dest[0]}:{dest[1]} file={bootfile}')
            except OSError as exc:
                log(f'proxyDHCP send error to {dest}: {exc}')

    def handle_ncq(self, data, addr, sock):
        """Answer setupldr's NetCard Query with the driver it should load.

        Setup asks us, not the image, which network driver to use. It waits
        through four timeouts and then aborts with a message blaming the image,
        so silence here is the most misleading failure in the whole stack -
        which is why every outcome below is logged, including the ones we
        cannot satisfy.
        """
        q = binl.parse_ncq(data)
        if q is None:
            log(f'BINL malformed NCQ from {addr[0]} ({len(data)} bytes)')
            return
        db = self.cfg.get('_nicdb')
        if db is not None:
            db.reload_if_changed()

        if q.nic_type != 2:
            # Setup rejects a non-PCI NIC before it ever reaches us, so this
            # should be unreachable; log it rather than answer nonsense.
            log(f'BINL {addr[0]} NCQ nic_type={q.nic_type} (expected 2/PCI)')

        entry, how = (db.lookup(q) if db else (None, None))
        if not entry:
            log(f'BINL NO DRIVER for {q} from {addr[0]} - '
                f'add it to the image and re-run build-nicdb.py')
            try:
                sock.sendto(binl.build_nce(), addr)
            except OSError as exc:
                log(f'BINL send error to {addr}: {exc}')
            return
        try:
            reply = binl.build_ncr(q.hardware_id, entry['sys'], entry['service'])
        except ValueError as exc:
            log(f'BINL cannot answer {q}: {exc}')
            sock.sendto(binl.build_nce(), addr)
            return
        try:
            sock.sendto(reply, addr)
            log(f'BINL {q} -> hwid={q.hardware_id} {entry["sys"]} '
                f'service={entry["service"]} ({how} match, '
                f'{entry.get("inf", "?")}) to {addr[0]}:{addr[1]}')
        except OSError as exc:
            log(f'BINL send error to {addr}: {exc}')

    def dest_for(self, req, addr):
        if self.port == 4011:                      # unicast follow-up request
            return addr
        if req.giaddr != b'\x00\x00\x00\x00':      # relayed
            return (socket.inet_ntoa(req.giaddr), 67)
        if req.ciaddr != b'\x00\x00\x00\x00':
            return (socket.inet_ntoa(req.ciaddr), 68)
        return ('255.255.255.255', 68)


# --------------------------------------------------------------------------
# TFTP (RFC 1350 + RFC 2347/2348/2349 options)
# --------------------------------------------------------------------------

OP_RRQ, OP_WRQ, OP_DATA, OP_ACK, OP_ERROR, OP_OACK = 1, 2, 3, 4, 5, 6


class _Busy:
    """Counts transfers in progress, so a reload never cuts one off."""
    def __init__(self):
        self.lock, self.n, self.last = threading.Lock(), 0, 0.0

    def __call__(self):
        return self

    def __enter__(self):
        with self.lock:
            self.n += 1

    def __exit__(self, *exc):
        with self.lock:
            self.n -= 1
            self.last = time.time()

    def idle_for(self):
        return 0 if self.n else time.time() - self.last


busy = _Busy()


class SelfReload:
    """Restart in place when this code or the config changes on disk.

    WHY. The unit runs from the repo checkout, but a running server keeps the
    old code, and restarting it needs sudo. On 2026-12-28 a config fix sat
    unloaded for that reason while a new PC was sent into the XP installer.

    CODE counts only once COMMITTED, so an edit in progress never goes live;
    the config counts at once (--block edits it). A version that does not start
    is refused and the old one keeps serving. Waits for 60 s without transfers.
    """
    def __init__(self, config, here=None):
        self.config = os.path.abspath(config)
        self.here = here or os.path.dirname(os.path.abspath(__file__))
        self.code = [os.path.join(self.here, n)
                     for n in ('pxe_server.py', 'binl.py', 'pxe_rogue.py')]
        self.loaded = self.read()
        self.refused = None

    def read(self):
        out = []
        for path in self.code + [self.config]:
            try:
                with open(path, 'rb') as fh:
                    out.append(fh.read())
            except OSError:
                out.append(None)
        return out

    def ready(self):
        """True when there is a new version on disk that should be running."""
        now = self.read()
        if now == self.loaded or now == self.refused:
            return False
        if now[:-1] != self.loaded[:-1]:
            try:
                if subprocess.run(['git', '-C', self.here, 'diff', '--quiet', 'HEAD',
                                   '--'] + self.code, timeout=30,
                                  stderr=subprocess.DEVNULL).returncode:
                    return False
            except (OSError, subprocess.SubprocessError):
                return False
        try:
            test = subprocess.run([sys.executable, self.code[0], '--config', self.config,
                                   '--check'], capture_output=True, text=True, timeout=60)
            error = test.stderr.strip()[-300:] if test.returncode else ''
            failed = test.returncode != 0
        except (OSError, subprocess.SubprocessError) as exc:
            failed, error = True, str(exc)
        if failed:
            log(f'reload: the new version does not start, keeping the old one: {error}')
            self.refused = now
            return False
        return self.read() == now       # changed again meanwhile: next round

    def run(self):
        while True:
            time.sleep(15)
            if busy.idle_for() > 60 and self.ready() and busy.idle_for() > 60:
                log('reload: code or config changed, restarting in place')
                os.execv(sys.executable, [sys.executable] + sys.argv)


def norm_bootpath(name):
    """'\\win7\\undionly.kpxe' / '/win7/undionly.kpxe' -> 'win7/undionly.kpxe'."""
    return str(name).replace('\\', '/').strip('/').lower()


def servable_bootfiles(cfg):
    """Every boot file whose download arms the boot hold: all that the proxy
    can hand out, minus `no_hold_bootfiles`. Only an INTERACTIVE image belongs
    in that list (the Ubuntu menu): booting it again wipes nothing, and a hold
    would refuse the retry after a failed first try. Never list an unattended
    installer there - the hold is what stops it reinstalling in a loop."""
    files = [cfg.get('bootfile', '')]
    files += list(cfg.get('bootfile_by_arch', {}).values())
    files += list(cfg.get('bootfile_by_mac', {}).values())
    files.append(cfg.get('unattended_bootfile', ''))
    exempt = {norm_bootpath(f) for f in cfg.get('no_hold_bootfiles', ())}
    return {norm_bootpath(f) for f in files if f} - exempt


class HTTPServer(threading.Thread):
    """Read-only HTTP for the big iPXE payloads (win7/boot.wim is 145 MB).

    WHY NOT TFTP. Measured 2026-10-14: three full TFTP transfers of boot.wim
    that this server logged as DONE, and iPXE accepted only the third - the
    first stalled at 59% on screen, near the 65535-block wrap. iPXE has HTTP
    built in, and TCP does not care how many blocks a file has. Serves the
    TFTP root (so a file's URL path equals its TFTP path), GET/HEAD only, no
    directory listings.
    """
    daemon = True

    def __init__(self, cfg):
        super().__init__(name='http')
        self.cfg = cfg
        self.root = cfg['tftp_root']
        self.port = int(cfg.get('http_port', 8069))

    def choose_xp(self, ip):
        """The menu's XP entry. The MAC comes from ARP, never from the request,
        so a PC can only choose for itself. Returns the iPXE script to run."""
        mac, chosen = mac_for_ip(ip), self.cfg.get('_chosen')
        hold = self.cfg.get('_hold')
        if not mac or chosen is None or not self.cfg.get('unattended_bootfile'):
            return None
        if hold is not None:
            if mac.lower() in hold.blocked:
                return None
            hold.release(mac)
        chosen.choose(mac, 1800)
        log(f'menu: {mac} chose the unattended installer for its next network boot')
        return ('#!ipxe\necho\n'
                'echo Windows XP will install the NEXT time this PC network-boots.\n'
                'echo Pick network boot again after the restart, within 30 minutes.\n'
                'prompt --timeout 15000 Press any key to restart now... ||\n'
                'reboot\n')

    def run(self):
        import functools
        import http.server

        server = self

        class Handler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                with busy():
                    if self.path != '/choose/xp':
                        super().do_GET()
                        return
                    body = server.choose_xp(self.client_address[0])
                    if body is None:
                        self.send_error(404)
                        return
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/plain')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body.encode('ascii'))

            def list_directory(self, path):
                self.send_error(404)
                return None

            def log_message(self, fmt, *args):
                log(f'http {self.client_address[0]} ' + fmt % args)

        handler = functools.partial(Handler, directory=self.root)
        try:
            srv = http.server.ThreadingHTTPServer(('', self.port), handler)
        except OSError as exc:
            log(f'http: cannot bind port {self.port}: {exc}')
            return
        log(f'HTTP listening on TCP {self.port}, root={self.root}')
        srv.serve_forever()


class TFTPServer(threading.Thread):
    daemon = True

    def __init__(self, cfg):
        super().__init__(name='tftp')
        self.root = os.path.abspath(cfg['tftp_root'])
        self.cfg = cfg

    def resolve(self, name):
        """Map a TFTP filename onto a real path, case-insensitively.

        PXE ROMs and NTLDR send backslashes and mixed case; Windows is
        case-insensitive anyway, but keep this portable and reject escapes.
        """
        name = name.replace('\\', '/').lstrip('/')
        if not name:
            return None
        parts = []
        for part in name.split('/'):
            if part in ('', '.'):
                continue
            if part == '..':
                return None
            parts.append(part)
        path = os.path.join(self.root, *parts)
        if os.path.isfile(path):
            return path
        # case-insensitive walk
        cur = self.root
        for part in parts:
            try:
                entries = os.listdir(cur)
            except OSError:
                return None
            match = next((e for e in entries if e.lower() == part.lower()), None)
            if match is None:
                return None
            cur = os.path.join(cur, match)
        return cur if os.path.isfile(cur) else None

    def run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        bind_to_device(sock, self.cfg.get('bind_device', ''))
        sock.bind(('', 69))
        log(f'TFTP listening on UDP 69, root={self.root}')
        while True:
            try:
                data, addr = sock.recvfrom(2048)
            except OSError as exc:
                log(f'tftp recv error: {exc}')
                continue
            if len(data) < 4 or struct.unpack('!H', data[:2])[0] != OP_RRQ:
                continue
            threading.Thread(target=self.serve, args=(data, addr), daemon=True).start()

    def serve(self, data, addr):
        with busy():
            self._serve(data, addr)

    def _serve(self, data, addr):
        fields = data[2:].split(b'\x00')
        filename = fields[0].decode('latin-1')
        options = {}
        rest = [f.decode('latin-1') for f in fields[2:] if f != b'']
        for i in range(0, len(rest) - 1, 2):
            options[rest[i].lower()] = rest[i + 1]

        path = self.resolve(filename)
        # Every TFTP transfer gets its own socket, and it needs pinning just
        # like the listeners. It did not, and on a host that also carried a
        # macvlan on the fleet subnet the reply left from the wrong address:
        # the client sent its request to .132, got an answer from .133, and
        # discarded it. The log showed a GET and then nothing - which reads as
        # a slow or missing file rather than a routing problem.
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        bind_to_device(sock, self.cfg.get('bind_device', ''))
        sock.settimeout(5)
        if path is None:
            log(f'tftp {addr[0]} MISS {filename}')
            sock.sendto(struct.pack('!HH', OP_ERROR, 1) + b'File not found\x00', addr)
            sock.close()
            return
        size = os.path.getsize(path)
        log(f'tftp {addr[0]} GET {filename} ({size} bytes) opts={options or "-"}')

        blksize = 512
        oack = {}
        if 'blksize' in options:
            blksize = max(8, min(int(options['blksize']), 1428))
            oack['blksize'] = str(blksize)
        if 'tsize' in options:
            oack['tsize'] = str(size)
        if 'timeout' in options:
            oack['timeout'] = options['timeout']

        try:
            with open(path, 'rb') as fh:
                if oack:
                    payload = b''
                    for k, v in oack.items():
                        payload += k.encode() + b'\x00' + v.encode() + b'\x00'
                    if not self.send_and_wait(sock, struct.pack('!H', OP_OACK) + payload, addr, 0):
                        log(f'tftp {addr[0]} no ACK for OACK, aborting {filename}')
                        return
                block = 1
                while True:
                    chunk = fh.read(blksize)
                    pkt = struct.pack('!HH', OP_DATA, block & 0xFFFF) + chunk
                    if not self.send_and_wait(sock, pkt, addr, block & 0xFFFF):
                        log(f'tftp {addr[0]} timeout on block {block} of {filename}')
                        return
                    if len(chunk) < blksize:
                        break
                    block += 1
            log(f'tftp {addr[0]} DONE {filename}')
            # Arm only on the boot file itself. Setup fetches a dozen other
            # files over TFTP; any of them would be the wrong trigger.
            #
            # EVERY servable boot file arms it - the default, the per-arch and
            # the per-MAC ones. A machine served a boot file this did not
            # recognise would never arm the hold and would be re-offered on
            # every boot: an unbounded reinstall loop, the failure that
            # destroyed a finished install on 2026-09-02. Matched on the full
            # path, so win7/undionly.kpxe arms it and a stray file of the
            # same name elsewhere does not.
            hold = self.cfg.get('_hold')
            if hold is not None and norm_bootpath(filename) in servable_bootfiles(self.cfg):
                mac = mac_for_ip(addr[0])
                hold.arm(mac)
                if (self.cfg.get('_chosen') is not None and norm_bootpath(filename)
                        == norm_bootpath(self.cfg.get('unattended_bootfile', ''))):
                    self.cfg['_chosen'].clear(mac)
        except OSError as exc:
            log(f'tftp {addr[0]} error on {filename}: {exc}')
        finally:
            sock.close()

    @staticmethod
    def send_and_wait(sock, packet, addr, expect_block, retries=5):
        for _ in range(retries):
            sock.sendto(packet, addr)
            try:
                while True:
                    data, raddr = sock.recvfrom(1024)
                    if raddr[0] != addr[0]:
                        continue
                    if len(data) >= 4:
                        op, blk = struct.unpack('!HH', data[:4])
                        if op == OP_ERROR:
                            return False
                        if op == OP_ACK and blk == expect_block:
                            return True
            except socket.timeout:
                continue
        return False


# --------------------------------------------------------------------------

def bind_to_device(sock, dev):
    """Pin a socket to one interface.

    SO_BINDTODEVICE needs CAP_NET_RAW, which we already have - the DHCP ports
    require root anyway. Failure is logged and tolerated rather than fatal: a
    server answering on every interface is still useful, whereas refusing to
    start is not.
    """
    if not dev:
        return True
    try:
        sock.setsockopt(socket.SOL_SOCKET, 25, dev.encode() + b'\0')  # SO_BINDTODEVICE
        return True
    except OSError as exc:
        log(f'bind_device: cannot pin socket to {dev}: {exc}')
        return False


def detect_lan_ip():
    """This host's address on the route out to the fleet.

    Auto-detected rather than configured, because a hardcoded fleet IP is a
    thing that has already gone stale here more than once - and getting it
    wrong is silent: the PXE client is handed a next-server it cannot reach and
    just sits at "TFTP." until it times out. No traffic is sent; connect() on a
    UDP socket only picks the route.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.168.1.1', 9))
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


if os.name == 'nt':
    _ROOT = r'C:\development\pxe'
else:
    # /srv is where a served payload belongs on a Linux host, and it keeps the
    # TFTP root off the repo tree - the XP boot files are licensed content and
    # are deliberately not in git.
    _ROOT = '/srv/retro-pxe'

DEFAULT_CONFIG = {
    # 'auto' resolves through detect_lan_ip() at startup. An explicit address
    # still wins, for a host with several interfaces on the fleet LAN.
    'server_ip': 'auto',
    'tftp_root': os.path.join(_ROOT, 'tftp'),
    'bootfile': 'startrom.n12',
    # Given only to a PC someone chose it for - see ProxyDHCP.bootfile().
    'unattended_bootfile': '',
    'choice_file': os.path.join(_ROOT, 'pxe_chosen.json'),
    'bootfile_by_arch': {},
    # Boot files that do NOT arm the hold - see servable_bootfiles().
    'no_hold_bootfiles': [],
    # {"aa:bb:cc:dd:ee:ff": "win7/undionly.kpxe"} - see ProxyDHCP.bootfile().
    'bootfile_by_mac': {},
    # iPXE payloads (win7/*) are fetched over HTTP from the TFTP root.
    'http_port': 8069,
    'logfile': os.path.join(_ROOT, 'pxe_server.log'),
    # Once a machine has taken the boot file, stand aside for this long so
    # it can boot the disk it just installed. 0 disables the hold and
    # restores the old always-offer behaviour. See BootHold.
    #
    # This has to comfortably exceed a WHOLE install, not just the first
    # reboot. The fleet image carries a 7.6 GB $OEM$ payload copied over SMB1
    # by a Pentium III, so text-mode setup alone can run 60-90 minutes and GUI
    # setup follows it. An hour was the first value here and it was wrong: the
    # hold would have expired mid-install, and the reboot that ends text-mode
    # setup would have been answered with a fresh offer - reformatting the disk
    # at the worst possible moment. Six hours costs nothing (--release forces a
    # reinstall whenever you actually want one) and a too-short hold costs the
    # entire install.
    'boot_hold_seconds': 21600,
    # A machine that PXE boots again within this many seconds of being served
    # is almost certainly RETRYING a failed install, not booting a finished one -
    # a successful text-mode phase takes far longer than this. Re-offer in that
    # window instead of locking it out. See BootHold.held().
    # ZERO BY DEFAULT, and that is the lesson rather than a tuning choice.
    #
    # This was 900s on the theory that a machine returning within fifteen
    # minutes could not have finished installing, so it must have failed and
    # deserved another try. The theory is wrong: text-mode setup takes about ten
    # minutes on a modern machine, so a SUCCESSFUL install returns inside the
    # window - and got handed a fresh install that wiped the disk it had just
    # finished writing. One box did that six times in an hour before anyone
    # noticed, because from the outside it just looks like a long file copy.
    #
    # The problem the grace was meant to solve - a failed install locked out for
    # six hours - has a one-command answer: --release <mac>. Guessing intent
    # from timing does not.
    'retry_grace_seconds': 0,
    # Pin every socket to one interface. Normally empty, meaning 'all'.
    # Needed when the host has more than one link on the fleet LAN,
    # because the proxyDHCP OFFER is a broadcast to 255.255.255.255 and
    # the kernel picks its egress interface from the route table - which
    # sends it out the default route no matter which link the DISCOVER
    # arrived on. That silently loses every client on the other link.
    'bind_device': '',
    # PCI id -> NIC driver map answered to BINL NetCard Queries, built
    # from the image's INFs by build-nicdb.py. Without it a PXE-booted
    # setupldr cannot load a network driver and setup dies claiming the
    # IMAGE lacks drivers - see binl.py for why that message misleads.
    'nicdb': os.path.join(_ROOT, 'nicdb.json'),
    # MACs here are NEVER offered a boot file, no matter what the timed hold
    # says. Use for a machine whose install must be preserved indefinitely.
    'never_offer': [],
    'state_file': os.path.join(_ROOT, 'pxe_state.json'),
}


class RogueWatch(threading.Thread):
    """Re-probe for another PXE server every few minutes, and SAY so when one
    appears or goes away. A startup check alone would have missed the actual
    incident: whitebeast's copy came back on 2026-09-24, long after this server
    started, and a Dell then failed three installs before anyone looked."""
    daemon = True

    def __init__(self, server_ip, interval, first=None):
        super().__init__(name='rogue-watch')
        self.server_ip, self.interval = server_ip, max(60, int(interval))
        self.seen = set(first or ())

    def run(self):
        while True:
            time.sleep(self.interval)
            now = pxe_rogue.find_other_pxe_servers(self.server_ip)
            if now is None:
                log('rogue-watch: could not probe for another PXE server this pass')
                continue
            now = set(now)
            for ip in sorted(now - self.seen):
                announce_rogue([ip])
            for ip in sorted(self.seen - now):
                log(f'rogue-watch: the PXE server at {ip} has stopped answering')
            self.seen = now


def announce_rogue(ips):
    log('!' * 72)
    log(f'ANOTHER PXE SERVER IS ANSWERING ON THIS LAN: {", ".join(ips)}')
    log('Two proxyDHCP servers race for every DISCOVER, and whenever this one')
    log('HOLDS a machine the other one boots it instead. On 2026-09-25 that')
    log('turned three finished XP installs into "INF file txtsetup.sif is corrupt')
    log('or missing, status 21". Stop the other server (on whitebeast it is the')
    log('RetroPXE scheduled task).')
    log('!' * 72)


def main():
    global LOGFILE
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                     'pxe_config.json'))
    ap.add_argument('--release', metavar='MAC',
                    help="drop the serve-once hold on a MAC so it can install "
                         "again, then exit. 'all' needs --yes as well.")
    ap.add_argument('--menu', metavar='MAC',
                    help='drop the hold on a MAC WITHOUT choosing an install: '
                         'its next network boot shows the boot menu')
    ap.add_argument('--check', action='store_true',
                    help='load the code and config, then exit (used by the '
                         'automatic reload)')
    ap.add_argument('--arm', metavar='MAC',
                    help='arm the serve-once hold for a MAC WITHOUT it having '
                         'booted - use before rebooting a machine you do not '
                         'want reimaged, since these boxes boot from the '
                         'network first')
    ap.add_argument('--yes', action='store_true',
                    help="confirm a destructive release ('--release all')")
    ap.add_argument('--list-holds', action='store_true',
                    help='show which machines are being held, and for how long')
    ap.add_argument('--block', metavar='MAC',
                    help='NEVER offer this MAC a boot file again, whatever the '
                         'timed hold says. Survives hold expiry; use for a '
                         'machine whose install must be preserved.')
    ap.add_argument('--unblock', metavar='MAC',
                    help='remove a MAC from the permanent blocklist')
    args = ap.parse_args()

    cfg = dict(DEFAULT_CONFIG)
    if os.path.isfile(args.config):
        with open(args.config, encoding='ascii') as fh:
            cfg.update(json.load(fh))
    if args.check:
        servable_bootfiles(cfg)
        return 0 if cfg['bootfile'] else 1
    LOGFILE = cfg.get('logfile')
    nicdb = binl.NicDb(cfg.get('nicdb'))
    cfg['_nicdb'] = nicdb
    log(f'BINL nic database: {len(nicdb)} PCI ids from {cfg.get("nicdb")}'
        if len(nicdb) else
        f'BINL nic database MISSING or empty at {cfg.get("nicdb")} - '
        f'network installs will fail; run build-nicdb.py')
    hold = BootHold(cfg.get('state_file'), cfg.get('boot_hold_seconds', 0),
                    cfg.get('retry_grace_seconds', 900),
                    cfg.get('never_offer', ()))
    cfg['_hold'] = hold
    chosen = cfg['_chosen'] = ChosenInstalls(cfg['choice_file'])

    if args.menu:
        chosen.clear(args.menu)
        hold.release(args.menu)
        print(f'{args.menu} will get the boot menu')
        return 0
    if args.arm:
        chosen.clear(args.arm)
        hold.arm(args.arm)
        print(f'armed a hold for {args.arm} - it will not be offered a boot '
              f'file until released or the hold expires')
        return 0
    if args.release:
        # 'all' disarms every machine's protection at once. That is almost never
        # what is wanted: on 2026-08-28 it was used to let ONE machine reinstall,
        # and a different box - rebooted minutes later to check an unrelated
        # setting - PXE booted into a fresh install and repartitioned itself,
        # losing an hour of provisioning. Releasing one machine must not
        # unprotect the rest, so the blanket form now has to be asked for.
        if str(args.release).lower() == 'all' and not args.yes:
            rows = hold.listing()
            print(f"'--release all' would unprotect {len(rows)} machine(s):")
            for mac, left in rows:
                print(f'   {mac}  {left}s remaining' if left
                      else f'   {mac}  expired')
            print("\nThese boxes boot from the network FIRST, so an unprotected "
                  "machine\nreinstalls itself the next time it reboots for ANY "
                  "reason.\nRelease one at a time with --release <mac>, or repeat "
                  "with --yes.")
            return 1
        n = hold.release(args.release)
        print(f'released {n} hold(s)')
        # Releasing ONE machine means "reinstall it". 'all' must not: it has
        # wiped a bystander before (see above), so those get the menu.
        if cfg.get('unattended_bootfile') and str(args.release).lower() != 'all':
            chosen.choose(args.release, 86400)
            print(f'{args.release} gets the UNATTENDED installer, which WIPES ITS '
                  f'DISK, if it network-boots in the next 24 h (--menu undoes this)')
        return 0
    if hold.blocked:
        print('PERMANENTLY BLOCKED (never_offer in pxe_config.json):')
        for m in sorted(hold.blocked):
            print(f'   {m}')
    if args.block or args.unblock:
        mac = (args.block or args.unblock).strip().lower()
        with open(args.config, encoding='ascii') as fh:
            conf = json.load(fh)
        lst = [m.strip().lower() for m in conf.get('never_offer', [])]
        if args.block:
            if mac in lst:
                print(f'{mac} is already blocked')
            else:
                lst.append(mac)
                print(f'{mac} will NEVER be offered a boot file')
        else:
            if mac not in lst:
                print(f'{mac} was not blocked')
            else:
                lst.remove(mac)
                print(f'{mac} unblocked - the timed hold applies again')
        conf['never_offer'] = sorted(set(lst))
        tmp = args.config + '.tmp'
        with open(tmp, 'w', encoding='ascii') as fh:
            json.dump(conf, fh, indent=2)
        os.replace(tmp, args.config)
        print('the running server picks this up by itself in about a minute '
              '(watch pxe_server.log for "reload:")')
        return 0

    if args.list_holds:
        rows = hold.listing()
        if not rows:
            print('no machines held')
        for mac, left in rows:
            print(f'{mac}  {left}s remaining' if left else f'{mac}  expired')
        return 0

    if str(cfg.get('server_ip', '')).lower() in ('', 'auto'):
        cfg['server_ip'] = detect_lan_ip()

    log('=' * 60)
    log(f'PXE server starting: proxyDHCP + TFTP on {cfg["server_ip"]}')
    others = pxe_rogue.find_other_pxe_servers(cfg['server_ip'])
    if others is None:
        log('could not probe for another PXE server - NOT checked')
        others = []
    elif others:
        announce_rogue(others)
        # The Windows host is the failover copy: it must never run beside the
        # primary. On the Linux primary keep serving - refusing would hand the
        # LAN to the stale copy - but say it every time.
        if not os.path.exists('/proc/net/arp') and not cfg.get('allow_second_server'):
            log('FATAL: this copy yields to the PXE server already answering. '
                'Set "allow_second_server": true in pxe_config.json to override.')
            return 1
    else:
        log('no other PXE server answering on this LAN')
    log(f'boot file: {cfg["bootfile"]}   tftp root: {cfg["tftp_root"]}')
    if not os.path.isdir(cfg['tftp_root']):
        log(f'FATAL: tftp root {cfg["tftp_root"]} does not exist')
        return 1

    threads = [TFTPServer(cfg), HTTPServer(cfg), ProxyDHCP(cfg, 67), ProxyDHCP(cfg, 4011),
               RogueWatch(cfg['server_ip'], cfg.get('rogue_check_seconds', 600),
                          first=others)]
    for t in threads:
        t.start()
    try:
        SelfReload(args.config).run()
    except KeyboardInterrupt:
        log('shutting down')
    return 0


if __name__ == '__main__':
    sys.exit(main())
