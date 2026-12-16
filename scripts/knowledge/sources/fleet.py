"""Fleet and host sources (scripts/knowledge/DESIGN.md §6.2) -> index.db.
Read-only, every 30 minutes unless noted:

  fleetbook  recipes and the per-box change log (fleetbook.db, mode=ro)
  inventory  every box's own hardware record on the share; for each address
             the newest record is current, older ones are kept as superseded
             history, build-VM records stand apart; the operator's roster
             note is added to the current record
  library    each staged title's launch.txt + requires.json, and the
             library's _patches records
  compat     the compatibility matrix, one doc per title
  host       host:duties (host-duties.py --json), host:facts, host:units,
             host:backends (no key, key file or token ever)
  opnotes    the operator's project memory notes (trusted)
  hostfiles  scripts and notes beside the build VMs
  tasks      the deferred task queue's finished and failed tasks
  primer     primer.txt - one line per current box, byte-stable between
             hardware changes, built only from reads that succeeded

A share source first asks ctx.share_ok(); the first OSError abandons it for
the pass (no deletes). Nothing here ever writes to a source.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from .. import config
from ..chunk import chunk_for_path, chunk_markdown, chunk_plain
from ..redact import is_never_read
from .common import PRIO, Sync, day, doc, local_ts, new_out, read_text, sig

PCI_VENDORS = {"10DE": "NVIDIA", "1002": "ATI/AMD", "121A": "3dfx", "8086": "Intel", "1013": "Cirrus Logic",
               "5333": "S3", "102B": "Matrox", "1039": "SiS", "1106": "VIA", "1023": "Trident"}
# Named from the PCI ids each box reports (never the driver's display name,
# which changes with every driver and would make the primer churn).
PCI_CARDS = {
    ("121A", "0001"): "Voodoo Graphics", ("121A", "0002"): "Voodoo2", ("121A", "0003"): "Voodoo Banshee",
    ("121A", "0005"): "Voodoo3", ("121A", "0009"): "Voodoo4/5 (VSA-100)",
    ("10DE", "0150"): "GeForce2 GTS", ("10DE", "0250"): "GeForce4 Ti 4600", ("10DE", "0326"): "GeForce FX 5500",
    ("10DE", "0041"): "GeForce 6800", ("10DE", "00F5"): "GeForce 7800 GS", ("10DE", "0291"): "GeForce 7900 GT/GTO",
    ("10DE", "0641"): "GeForce 9400 GT", ("10DE", "10C3"): "GeForce 8400 GS", ("10DE", "1F82"): "GeForce GTX 1650",
    ("10DE", "1B82"): "GeForce GTX 1070 Ti", ("10DE", "2702"): "GeForce RTX 4080 SUPER",
    ("10DE", "2B85"): "GeForce RTX 5090", ("10DE", "2E03"): "RTX Spark N1X",
    ("1002", "9515"): "Radeon HD 3850 AGP", ("1002", "7280"): "Radeon X1950 Pro",
    ("1002", "67EF"): "Radeon RX 460/560", ("1002", "164E"): "Radeon integrated (Raphael)",
    ("1013", "00AC"): "GD5436", ("1013", "00B8"): "GD5446", ("8086", "2572"): "82865G",
}
CPU_VENDORS = {"GenuineIntel": "Intel", "AuthenticAMD": "AMD", "CyrixInstead": "Cyrix", "CentaurHauls": "VIA/Centaur"}
SECRETISH_KEY = re.compile(r"key|token|secret|passw|auth|cred", re.I)
SECRETISH_ENV = re.compile(r"^\s*Environment\s*=.*(TOKEN|KEY|SECRET|PASSW|CRED)", re.I)
# "Setting=" or "Environment=NAME=": the entropy rule sees only the value. Its
# token class includes '=' and '_', so a whole "Environment=LONG_NAME=7200"
# line otherwise reads as one high-entropy token and is wiped.
ASSIGN_RE = re.compile(r"^(\s*[A-Za-z][A-Za-z0-9_.-]*=)([A-Za-z_][A-Za-z0-9_]*=)?(.*)$")
PRIMER_MAX = 3500


def fleet_cfg(cfg) -> dict:
    return config.get(cfg, "sources.fleet", {}) or {}


def _mc(cfg) -> int:
    return int(config.get(cfg, "chunk.max_chars", 1000) or 1000)


def _stopped(ctx) -> bool:
    return ctx.stop.is_set() or ctx.deadline_passed()


def _hex4(v) -> str:
    s = str(v or "").lower().replace("0x", "").strip()
    return s.upper().rjust(4, "0")[-4:] if re.fullmatch(r"[0-9a-f]{1,8}", s) else ""


def card_name(ven, dev) -> str:
    v, d = _hex4(ven), _hex4(dev)
    if not v or v == "0000":
        return "no display adapter reported"
    name = PCI_CARDS.get((v, d))
    vendor = PCI_VENDORS.get(v, f"PCI vendor {v}")
    return f"{vendor} {name}" if name else f"{vendor} {v}:{d}"


def _vram(mb) -> str:
    try:
        mb = int(mb)
    except (TypeError, ValueError):
        return ""
    if mb <= 0:
        return ""
    return "4+ GB" if mb >= 4095 else (f"{mb // 1024} GB" if mb % 1024 == 0 else f"{mb} MB")


def _ipv4s(rec: dict) -> list[str]:
    out = []
    for i in ((rec.get("network") or {}).get("interfaces") or []):
        for ip in (i.get("ipv4") or []) if isinstance(i, dict) else []:
            try:
                a = ipaddress.IPv4Address(str(ip))
            except ValueError:
                continue
            if a.is_loopback or a.is_link_local or a.is_unspecified:
                continue
            if str(a) not in out:
                out.append(str(a))
    return out


def primary_ip(ips: list[str], vm_addrs) -> str | None:
    """The fleet address: 192.168.x first, then another private address that
    is not a build VM's NAT address or a container bridge, then anything."""
    lan = [ip for ip in ips if ip.startswith("192.168.")]
    if lan:
        return lan[0]
    other = [ip for ip in ips if ip not in vm_addrs and ipaddress.IPv4Address(ip).is_private
             and not ipaddress.IPv4Address(ip) in ipaddress.IPv4Network("172.16.0.0/12")]
    return (other or [ip for ip in ips if ip not in vm_addrs] or [None])[0]


def os_short(rec: dict) -> str:
    o = rec.get("os") or {}
    if (rec.get("host_policy") or {}).get("modern"):
        return "Windows 10/11"
    prod = str(o.get("product") or "Windows").strip()
    sp = re.search(r"(\d+)", str(o.get("service_pack") or ""))
    if prod == "Windows 98" and str(o.get("version") or "").startswith("4.10.2222"):
        prod = "Windows 98 SE"
    return prod + (f" SP{sp.group(1)}" if sp else "")


def _sig2(n: float) -> int:
    """Two significant digits: 166/167 -> 170, 2004 -> 2000 (a measured clock wobbles)."""
    if n <= 0:
        return 0
    mag = 10 ** max(0, len(str(int(n))) - 2)
    return int(round(n / mag) * mag)


def cpu_short(rec: dict) -> str:
    c = rec.get("cpu") or {}
    brand = re.sub(r"\((?:tm|r|c)\)|\b(?:CPU|Processor)\b", "", str(c.get("brand") or ""), flags=re.I)
    brand = " ".join(brand.replace("@", " ").split()) or CPU_VENDORS.get(str(c.get("vendor")), str(c.get("vendor") or "CPU"))
    mhz = c.get("mhz")
    if isinstance(mhz, (int, float)) and mhz > 0 and not re.search(r"\d\s*[GM]Hz", brand, re.I):
        m = _sig2(mhz)
        brand += f" {m / 1000:g} GHz" if m >= 1000 else f" {m} MHz"
    n = c.get("count")
    if isinstance(n, int) and n > 1:
        brand += f" x{n}"
    return brand


def card_short(rec: dict) -> str:
    g = rec.get("gpu") or {}
    s = card_name(g.get("pci_ven"), g.get("pci_dev"))
    v = _vram(g.get("vram_mb"))
    if v and "no display adapter" not in s:
        s += f" {v}"
    gv, gd = _hex4(g.get("pci_ven")), _hex4(g.get("pci_dev"))
    for a in rec.get("accelerators") or []:
        if isinstance(a, dict) and (_hex4(a.get("pci_ven")), _hex4(a.get("pci_dev"))) != (gv, gd):
            s += " + " + card_name(a.get("pci_ven"), a.get("pci_dev"))
    return s


def load_roster(path) -> dict[str, tuple[str, str]]:
    """ip -> (expected hostname, note) from scripts/fleet/fleet-roster.txt."""
    out = {}
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = re.split(r"\t+|  +", line.strip(), maxsplit=2)
        out[parts[0].strip()] = (parts[1].strip() if len(parts) > 1 else "", parts[2].strip() if len(parts) > 2 else "")
    return out


def role_from(note: str, limit: int = 60) -> str:
    first = re.split(r"(?<=[.;])\s", note.strip(), maxsplit=1)[0].rstrip(".;")
    if len(first) <= limit:
        return first
    cut = first[:limit - 3].rsplit(" ", 1)[0]
    return cut + "..."


# ---------------------------------------------------------------- fleetbook

def _ro(path):
    con = sqlite3.connect(f"file:{Path(path)}?mode=ro", uri=True, timeout=5)
    con.execute("PRAGMA query_only=1")
    return con


def _is_ipv4(s) -> bool:
    try:
        ipaddress.IPv4Address(str(s))
        return True
    except ValueError:
        return False


def run_fleetbook(ctx) -> dict:
    out = new_out()
    db = config.expand(fleet_cfg(ctx.cfg).get("fleetbook_db") or "~/.retro-fleet/fleetbook.db")
    try:
        con = _ro(db)
        try:
            recipes = con.execute("SELECT slug, title, problem, symptoms, recipe, tags, source, created_at,"
                                  " updated_at, times_used, last_used_at FROM recipes ORDER BY id").fetchall()
            changes = con.execute("SELECT c.id, c.ts, c.host, c.summary, c.detail, r.slug FROM changes c"
                                  " LEFT JOIN recipes r ON r.id = c.recipe_id ORDER BY c.id").fetchall()
        finally:
            con.close()
    except sqlite3.Error as e:
        out["errors"].append(f"fleetbook:{type(e).__name__}")
        return out
    mc = _mc(ctx.cfg)
    s = Sync(ctx, "fleetbook:", out)
    for slug, title, problem, symptoms, recipe, tags, source, created, updated, used, last_used in recipes:
        if _stopped(ctx):
            s.close(complete=False)
            return out
        text = (f"# {title}\n\n## Problem\n{problem}\n\n" + (f"## Symptoms\n{symptoms}\n\n" if symptoms else "")
                + f"## Fix\n{recipe}\n" + (f"\nTags: {tags}\n" if tags else ""))
        d = doc(f"fleetbook:recipe:{slug}", source="fleet", corpus="fleetbook", title=f"Fleetbook recipe: {title}",
                wclass="fleetbook", ts=local_ts(updated) or local_ts(created),
                meta={"slug": slug, "tags": tags or "", "times_used": used, "last_used": last_used,
                      "created": created, "origin": source or ""})
        s.put(d, chunk_markdown(text, heading_prefix=f"fleetbook recipe {slug}", max_chars=mc), prio=PRIO["fleet"])
    for cid, ts, host, summary, detail, slug in changes:
        if _stopped(ctx):
            s.close(complete=False)
            return out
        text = (summary or "") + (f"\n\n{detail}" if detail else "") + (
            f"\n\nRecipe applied: fleetbook:recipe:{slug}" if slug else "")
        d = doc(f"fleetbook:change:{cid}", source="fleet", corpus="fleetbook",
                title=f"Fleet change {cid} on {host} ({str(ts)[:10]})", key=host if _is_ipv4(host) else None,
                wclass="fleetbook", ts=local_ts(ts), meta={"host": host, "recipe": slug})
        s.put(d, chunk_plain(text, heading_prefix=f"fleetbook change {cid} on {host}", max_chars=mc),
              prio=PRIO["fleet"])
    s.close(complete=True)
    return out


# ---------------------------------------------------------------- inventory

def render_record(rec: dict, *, ip: str | None, mtime: float) -> str:
    o, c, g = rec.get("os") or {}, rec.get("cpu") or {}, rec.get("gpu") or {}
    hp, d = rec.get("host_policy") or {}, rec.get("display") or {}
    lines = [f"{ip or '(no fleet address)'} {rec.get('hostname', '?')} - hardware record written "
             f"{day(mtime)} by agent {rec.get('agent_version', '?')} (the box's own clock said "
             f"{rec.get('reported_at', '?')}; trust the file date).",
             f"OS: {o.get('product', '?')} {o.get('service_pack', '')} ({o.get('version', '?')}), "
             f"level {o.get('level', '?')}; summary {os_short(rec)}. Host policy: "
             + ", ".join(k for k in ("modern", "managed", "games_only") if hp.get(k)) + ".",
             f"CPU: {c.get('brand') or c.get('vendor') or '?'}, {c.get('mhz', '?')} MHz "
             f"({c.get('mhz_source', '?')}), {c.get('count', 1)} CPU(s), family {c.get('family')} model "
             f"{c.get('model')} stepping {c.get('stepping')}; features: {', '.join(c.get('features') or []) or 'none reported'}.",
             f"RAM: {rec.get('ram_mb', '?')} MB.",
             f"Display adapter driving the desktop: {g.get('name') or '?'} = {card_name(g.get('pci_ven'), g.get('pci_dev'))}"
             f" ({_hex4(g.get('pci_ven'))}:{_hex4(g.get('pci_dev'))}), {_vram(g.get('vram_mb')) or 'VRAM unknown'}, "
             f"driver {g.get('driver_version', '?')} ({g.get('driver_date', '?')}), feature level "
             f"{g.get('feature_level', '?')}."]
    others = [v for v in rec.get("video_cards") or [] if isinstance(v, dict) and not v.get("attached_to_desktop")]
    if others:
        lines.append("Other video adapters in the registry: " + "; ".join(
            f"{v.get('name')} ({_hex4(v.get('pci_ven'))}:{_hex4(v.get('pci_dev'))})" for v in others[:6]) + ".")
    acc = [a for a in rec.get("accelerators") or [] if isinstance(a, dict)]
    lines.append("3dfx/3D accelerators: " + ("; ".join(
        f"{a.get('description')} = {card_name(a.get('pci_ven'), a.get('pci_dev'))} x{a.get('count', 1)}"
        for a in acc) if acc else "none") + ".")
    dx = rec.get("directx") or {}
    lines.append(f"DirectX: {dx.get('major', '?')} ({dx.get('version', '?')}).")
    lines.append(f"Desktop: {d.get('width')}x{d.get('height')}x{d.get('bpp')}; panel {d.get('panel_name') or '?'} "
                 f"{d.get('panel_w')}x{d.get('panel_h')}"
                 + (f" @{d.get('panel_hz')} Hz" if d.get("panel_hz") else "")
                 + (" (digital/LCD)" if d.get("panel_digital") else " (analog/CRT or unknown)")
                 + f", from {d.get('panel_source', '?')}.")
    disks = [f"{str(x.get('root', '?')).rstrip(chr(92))} {x.get('free_mb', '?')}/{x.get('total_mb', '?')} MB free"
             for x in rec.get("disk") or [] if isinstance(x, dict)]
    lines.append("Disks: " + (", ".join(disks) or "none reported") + ".")
    caps = rec.get("capabilities") or {}
    lines.append("Capabilities: " + (", ".join(
        f"{k} ({caps.get(k + '_evidence')})" if caps.get(k + "_evidence") else k
        for k in ("disc_mount", "glide") if caps.get(k)) or "none") + ".")
    nets = [f"{', '.join(i.get('ipv4') or [])} (MAC {i.get('mac', '?')}, {i.get('description', '?')})"
            for i in ((rec.get("network") or {}).get("interfaces") or []) if isinstance(i, dict)]
    lines.append("Network: " + ("; ".join(nets) or "none reported") + ".")
    ipx = rec.get("ipx") or {}
    if ipx:
        lines.append(f"IPX/SPX: {ipx.get('state', '?')} via {ipx.get('mechanism', '?')}.")
    return "\n".join(lines)


def run_inventory(ctx) -> dict:
    out = new_out()
    fc = fleet_cfg(ctx.cfg)
    ok, why = ctx.share_ok()
    if not ok:
        out["errors"].append(f"inventory:share-{why}")
        return out
    d = Path(fc.get("inventory_dir") or "")
    vm = set(fc.get("vm_addresses") or ["10.0.2.15"])
    recs = []
    try:
        for p in sorted(d.glob("*.json")):
            if _stopped(ctx):
                return out
            st = p.stat()
            txt = read_text(p, max_bytes=1 << 20)
            try:
                rec = json.loads(txt) if txt else None
            except ValueError:
                rec = None
            if not isinstance(rec, dict) or not rec.get("hostname"):
                out["errors"].append("inventory:unparsable")
                continue
            recs.append((p.stem, rec, st.st_mtime))
    except OSError as e:
        out["errors"].append(f"inventory:{type(e).__name__}")
        return out
    if not recs:
        out["errors"].append("inventory:empty")
        return out
    roster = load_roster(config.expand(fc.get("roster_file") or "~/development/retro-agent/scripts/fleet/fleet-roster.txt"))
    newest: dict[str, tuple] = {}
    placed = []
    for stem, rec, mt in recs:
        ips = _ipv4s(rec)
        if ips and all(ip in vm for ip in ips):
            placed.append((stem, rec, mt, None, "vm"))
            continue
        ip = primary_ip(ips, vm)
        placed.append((stem, rec, mt, ip, None))
        if ip and (ip not in newest or mt > newest[ip][2]):
            newest[ip] = (stem, rec, mt)
    mc = _mc(ctx.cfg)
    s = Sync(ctx, "inventory:", out)
    for stem, rec, mt, ip, kind in placed:
        host = str(rec.get("hostname"))
        body = render_record(rec, ip=ip, mtime=mt)
        meta = {"hostname": host, "ip": ip, "ips": _ipv4s(rec), "os": os_short(rec), "cpu": cpu_short(rec),
                "card": card_short(rec), "agent": rec.get("agent_version"), "profile_hash": rec.get("profile_hash")}
        if kind == "vm":
            meta["state"] = "vm"
            d = doc(f"inventory:{stem}", source="fleet", corpus="inventory-vm", key=host, trusted=1,
                    title=f"{host} (build VM record, NAT address only)", wclass="fleet", ts=mt, inject=0, meta=meta)
            prio = PRIO["fleet"]
        elif ip and newest.get(ip, (None,))[0] == stem:
            meta["state"] = "current"
            exp_host, note = roster.get(ip, ("", ""))
            if note:
                body += (f"\nOperator's roster note for {ip} (expected hostname {exp_host or '?'}): {note}")
                meta["role"] = role_from(note)
            d = doc(f"inventory:{stem}", source="fleet", corpus="inventory", key=ip, title=f"{ip} {host}",
                    wclass="fleet", ts=mt, trusted=1, meta=meta)
            prio = PRIO["fleet"]
        else:
            cur = newest.get(ip)
            meta["state"] = "superseded"
            sup = f"superseded by {cur[1].get('hostname')} at {ip}" if cur else "no fleet address"
            d = doc(f"inventory:{stem}", source="fleet", corpus="inventory", key=ip, trusted=1,
                    title=f"{host} (old record, {sup})", wclass="superseded", ts=mt, inject=0, meta=meta)
            prio = PRIO["superseded"]
        s.put(d, chunk_plain(body, heading_prefix=f"inventory {d['title']}", max_chars=mc), prio=prio)
    s.close(complete=True)
    return out


# ------------------------------------------------------------------ library

def _launch_lines(text: str) -> list[dict]:
    out = []
    for line in (text or "").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        f = line.rstrip("\r").split("\t")
        out.append({"target": f[0].strip(), "display": f[1].strip() if len(f) > 1 else "",
                    "icon": f[2].strip() if len(f) > 2 else "", "folder": f[3].strip() if len(f) > 3 else ""})
    return out


def _requires_text(text: str | None) -> str:
    if not text:
        return "No requires.json: the capability gate deploys this title everywhere (fail-open)."
    try:
        r = json.loads(text)
    except ValueError:
        return "requires.json (unparsable as JSON):\n" + text[:4000]
    if not isinstance(r, dict):
        return "requires.json: " + json.dumps(r)[:2000]
    lines, long = [], []
    for k, v in r.items():
        if isinstance(v, str) and len(v) > 160:
            long.append(f"{k}: {v}")
        elif isinstance(v, (dict, list)):
            long.append(f"{k}: {json.dumps(v, sort_keys=True)}")
        else:
            lines.append(f"{k}: {v}")
    return "Requirements (requires.json):\n" + "\n".join(lines) + ("\n\n" + "\n\n".join(long) if long else "")


def library_doc(name: str, launch: str | None, req: str | None, ts: float | None) -> tuple[dict, str]:
    sc = _launch_lines(launch or "")
    shown = ", ".join(x["display"] or x["target"] for x in sc[:3])
    title = f"Staged game {name}" + (f": {shown}" if shown else " (no launch.txt)")
    parts = [f"# {name} - staged title in Games-Library\\{name}"]
    if sc:
        parts.append("Shortcuts (launch.txt: target, display name, icon, desktop folder):\n" + "\n".join(
            f"- {x['display'] or '?'} -> {x['target']}" + (f" (icon {x['icon']})" if x["icon"] else "")
            + (f" [folder {x['folder']}]" if x["folder"] else "") for x in sc))
    else:
        parts.append("No launch.txt: GAMESYNC makes no shortcut for this title.")
    parts.append(_requires_text(req))
    return doc(f"library:{name}", source="fleet", corpus="library", title=title, wclass="fleet", ts=ts,
               trusted=1, meta={"title": name, "shortcuts": len(sc)}), "\n\n".join(parts)


def run_library(ctx) -> dict:
    out = new_out()
    fc = fleet_cfg(ctx.cfg)
    ok, why = ctx.share_ok()
    if not ok:
        out["errors"].append(f"library:share-{why}")
        return out
    lib = Path(fc.get("library_dir") or "")
    cur = ctx.state.setdefault("titles", {})
    mc = _mc(ctx.cfg)
    s = Sync(ctx, "library:", out)
    try:
        names = sorted(n for n in os.listdir(lib) if not n.startswith(("_", ".")) and (lib / n).is_dir())
        for name in names:
            if _stopped(ctx):
                s.close(complete=False)
                return out
            sigs = {}
            for f in ("launch.txt", "requires.json"):
                try:
                    sigs[f] = sig((lib / name / f).stat())
                except FileNotFoundError:
                    sigs[f] = None
            ref = f"library:{name}"
            if cur.get(name) == sigs and ref in s.existing:
                s.keep(ref)
                out["skipped"] += 1
                continue
            launch = read_text(lib / name / "launch.txt", max_bytes=65536) if sigs["launch.txt"] else None
            req = read_text(lib / name / "requires.json", max_bytes=204800) if sigs["requires.json"] else None
            ts = max([x[0] / 1e9 for x in sigs.values() if x] or [0]) or None
            d, text = library_doc(name, launch, req, ts)
            if s.put(d, chunk_markdown(text, heading_prefix=f"library {name}", max_chars=mc), prio=PRIO["fleet"]):
                cur[name] = sigs
        for f in fc.get("library_patch_files") or []:
            p = lib / "_patches" / f
            ref = f"library:_patches:{f}"
            try:
                st = p.stat()
            except FileNotFoundError:
                continue
            if cur.get("_patches/" + f) == sig(st) and ref in s.existing:
                s.keep(ref)
                out["skipped"] += 1
                continue
            text = read_text(p, max_bytes=1 << 20)
            if text is None:
                continue
            d = doc(ref, source="fleet", corpus="library", title=f"Games-Library _patches {f}", wclass="fleet",
                    ts=st.st_mtime, trusted=1, meta={"file": f})
            if s.put(d, chunk_markdown(text, heading_prefix=f"library _patches {f}", max_chars=mc),
                     prio=PRIO["fleet"]):
                cur["_patches/" + f] = sig(st)
    except OSError as e:
        out["errors"].append(f"library:{type(e).__name__}")
        s.close(complete=False)
        return out
    for gone in [k for k in cur if not k.startswith("_patches/") and k not in names]:
        del cur[gone]
    s.close(complete=True)
    return out


# ------------------------------------------------------------------- compat

COMPAT_FIELDS = (("deploy", "deploy"), ("gate", "gate"), ("deploy_limiting", "limited by"), ("deploy_have", "has"),
                 ("deploy_need", "needs"), ("deploy_reason", "why"), ("runs", "runs"), ("renderer", "renderer"),
                 ("fullscreen", "fullscreen"), ("mp", "multiplayer"), ("mp_partner", "partner"),
                 ("mp_transport", "transport"), ("mp_blocker", "blocker"), ("mp_remedy", "remedy"),
                 ("measured_at", "measured"), ("evidence", "evidence items"))
COMPAT_EMPTY = {"", "untested", "unknown", None}


def run_compat(ctx) -> dict:
    out = new_out()
    db = config.expand(fleet_cfg(ctx.cfg).get("fleetbook_db") or "~/.retro-fleet/fleetbook.db")
    try:
        con = _ro(db)
        try:
            con.row_factory = sqlite3.Row
            rows = con.execute("SELECT * FROM v_compat_matrix ORDER BY title, ip").fetchall()
            titles = {r["title"]: dict(r) for r in con.execute("SELECT * FROM compat_title").fetchall()}
        finally:
            con.close()
    except sqlite3.Error as e:
        out["errors"].append(f"compat:{type(e).__name__}")
        return out
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r["title"], []).append(dict(r))
    mc = _mc(ctx.cfg)
    s = Sync(ctx, "compat:", out)
    for title, rs in by.items():
        if _stopped(ctx):
            s.close(complete=False)
            return out
        t = titles.get(title, {})
        facts = ([f"engine {t['engine']}"] if t.get("engine") else []) + (
            [f"multiplayer design {t['mp_design']}"] if t.get("mp_design") else []) + [
            "in the library" if t.get("in_library", 1) else "not in the library"]
        head = (f"# Compatibility of {t.get('display_name') or title} ({title}) across the fleet\n"
                f"{title}: " + "; ".join(facts) + "." + (f"\n{t['note']}" if t.get("note") else ""))
        lines, untested = [], []
        for r in rs:
            bits = []
            for f, label in COMPAT_FIELDS:
                v = r.get(f)
                if v in COMPAT_EMPTY or (f == "evidence" and not (isinstance(v, int) and v > 0)):
                    continue
                if f == "renderer" and r.get("width"):
                    v = f"{v} {r['width']}x{r['height']}" + (f"@{r['refresh_hz']}" if r.get("refresh_hz") else "")
                bits.append(f"{label} {v}")
            if bits:
                lines.append(f"- {r['ip']} {r.get('hostname') or ''}: " + "; ".join(bits))
            else:
                untested.append(r["ip"])
        text = head + "\n\n" + ("\n".join(lines) or "No box has a measured or derived result.") + (
            f"\n\nUntested on: {', '.join(untested)}" if untested else "")
        d = doc(f"compat:{title}", source="fleet", corpus="compat",
                title=f"Fleet compatibility of {t.get('display_name') or title}", wclass="fleet", trusted=1,
                ts=max([local_ts(r.get("measured_at")) or 0 for r in rs] or [0]) or None,
                meta={"title": title, "boxes": len(rs), "tested": len(lines)})
        s.put(d, chunk_markdown(text, heading_prefix=f"compat {title}", max_chars=mc), prio=PRIO["fleet"])
    s.close(complete=bool(by))
    return out


# --------------------------------------------------------------------- host

def _run(cmd, timeout: float) -> tuple[int, str]:
    cp = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False,
                        env=dict(os.environ, SYSTEMD_PAGER="", SYSTEMD_COLORS="0", LC_ALL="C"))
    return cp.returncode, cp.stdout.decode("utf-8", errors="replace")


def read_duties(cfg) -> dict:
    """host-duties.py --json: rc 0 or 1 with parseable JSON is a successful
    read (1 only means a duty is faulty); anything else raises."""
    fc = fleet_cfg(cfg)
    script = config.expand(fc.get("host_duties_script") or "~/development/retro-agent/scripts/fleet/host-duties.py")
    rc, outp = _run([sys.executable, str(script), "--json"], float(fc.get("host_duties_timeout_s", 240)))
    if rc not in (0, 1):
        raise RuntimeError(f"rc{rc}")
    d = json.loads(outp)
    if not isinstance(d, dict) or "groups" not in d:
        raise ValueError("shape")
    return d


def render_duties(d: dict) -> tuple[str, dict]:
    lines = [f"Host duties (scripts/fleet/host-duties.py --json): {d.get('faults', 0)} fault(s). What must be "
             "running on the dev host, whether it is, and whether it will come back after a reboot."]
    services, gs = [], None
    for g in d.get("groups") or []:
        lines.append(f"\n## {g.get('group')}")
        for r in g.get("rows") or []:
            services.append(r.get("name") or r.get("unit"))
            lines.append(f"- {r.get('name') or r.get('unit')} ({r.get('manager', '?')}): {r.get('state', '?')} - "
                         f"active {r.get('active', '?')}, enabled {r.get('enabled', '?')}. {r.get('why', '')}".rstrip())
    lg = d.get("linger") or {}
    if lg:
        lines.append(f"\n## Linger\n{lg.get('user')}: {lg.get('linger')} ({lg.get('state')})")
    lines.append("\n## Probes")
    for p in d.get("probes") or []:
        lines.append(f"- {p.get('probe')}: {p.get('state')} - {p.get('detail', '')}")
        m = re.match(r"(\d+)/(\d+) responding", str(p.get("detail") or ""))
        if "game servers" in str(p.get("probe")) and m:
            gs = int(m.group(2))
    return "\n".join(lines), {"faults": d.get("faults", 0), "services": services, "game_servers": gs}


def _host_ips() -> list[str]:
    try:
        rc, outp = _run(["ip", "-j", "-4", "addr"], 10)
        data = json.loads(outp) if rc == 0 else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    return [a.get("local") for i in data for a in i.get("addr_info") or []
            if a.get("local") and not a.get("local", "").startswith("127.")]


def live_ids(dev: Path) -> str | None:
    """The device's vendor:device read LIVE from its config space, "gone"
    when the read returns all FF (a card that fell off the bus), None when it
    cannot be read. sysfs 'vendor'/'device' - and lspci's id line - are the
    kernel's cached copies and keep naming a card that is no longer there."""
    try:
        with open(dev / "config", "rb") as fh:
            b = fh.read(4)
    except OSError:
        return None
    if len(b) < 4:
        return None
    if b == b"\xff\xff\xff\xff":
        return "gone"
    return f"{b[1]:02X}{b[0]:02X}:{b[3]:02X}{b[2]:02X}"


def read_facts(sys_root: str = "/") -> tuple[str, dict]:
    root = Path(sys_root)
    lines = [f"# Dev host facts: {socket.gethostname()}", f"Kernel {os.uname().release}."]
    try:
        cpuinfo = (root / "proc/cpuinfo").read_text(errors="replace")
        model = re.search(r"^model name\s*:\s*(.+)$", cpuinfo, re.M)
        lines.append(f"CPU: {model.group(1).strip() if model else '?'}, {cpuinfo.count('processor')} threads.")
    except OSError:
        pass
    try:
        m = re.search(r"^MemTotal:\s+(\d+) kB", (root / "proc/meminfo").read_text(), re.M)
        if m:
            lines.append(f"RAM: {int(m.group(1)) / 1048576:.0f} GB.")
    except OSError:
        pass
    gpus, off = [], []
    for dev in sorted((root / "sys/bus/pci/devices").glob("*")):
        try:
            cls = (dev / "class").read_text().strip()
            if not cls.startswith("0x03"):
                continue
            name = f"{card_name((dev / 'vendor').read_text(), (dev / 'device').read_text())} at {dev.name}"
        except OSError:
            continue
        live = live_ids(dev)
        if live == "gone":
            off.append(dev.name)
            name += (" - OFF THE BUS (its PCI config space reads all FF; the name comes from the kernel's cached"
                     " ids, and no driver or tool can use it until a cold power cycle)")
        elif live is None:
            name += " (liveness could not be read)"
        gpus.append(name)
    lines.append("Display adapters enumerated on the PCI bus: " + ("; ".join(gpus) or "NONE") + ".")
    try:
        nv = (root / "proc/driver/nvidia/version").read_text().splitlines()[0]
        lines.append(f"NVIDIA kernel module loaded: {nv.strip()} (loaded is not working: see the bus line above).")
    except (OSError, IndexError):
        lines.append("NVIDIA kernel driver: not loaded.")
    disks = []
    try:
        for line in (root / "proc/mounts").read_text().splitlines():
            f = line.split()
            if len(f) > 2 and f[2] in ("ext4", "xfs", "btrfs", "vfat", "f2fs") and not f[1].startswith(("/snap", "/boot")):
                st = os.statvfs(f[1])
                disks.append(f"{f[1]} {st.f_bavail * st.f_frsize / 1e9:.0f}/{st.f_blocks * st.f_frsize / 1e9:.0f} GB free")
    except OSError:
        pass
    lines.append("Local filesystems: " + (", ".join(disks) or "?") + ".")
    ips = _host_ips()
    if ips:
        lines.append("IPv4: " + ", ".join(ips) + ".")
    return "\n".join(lines), {"gpus": gpus, "gpus_off_bus": off, "ips": ips, "hostname": socket.gethostname()}


def read_units() -> str:
    rc, cat = _run(["systemctl", "--user", "cat", "retro-*"], 30)
    if rc != 0 and not cat.strip():
        raise RuntimeError(f"rc{rc}")
    cat = "\n".join("Environment=<a secret-named variable, dropped>" if SECRETISH_ENV.match(ln) else ln
                    for ln in cat.splitlines())
    _, timers = _run(["systemctl", "--user", "list-timers", "--all", "--no-legend", "--plain"], 20)
    _, units = _run(["systemctl", "--user", "list-units", "retro-*", "--all", "--no-legend", "--plain"], 20)
    return ("# The fleet's systemd --user units on the dev host\n\n## State\n" + units.strip()
            + "\n\n## Timers\n" + (timers.strip() or "none") + "\n\n## Unit files\n" + cat.strip())


def redact_assignments(red, text: str) -> str:
    out = []
    for ln in text.splitlines():
        m = ASSIGN_RE.match(ln)
        if m:
            ln = m.group(1) + (m.group(2) or "") + red.redact(m.group(3), entropy=True)[0]
        else:
            ln = red.redact(ln, entropy=True)[0]
        out.append(ln)
    return "\n".join(out)


def render_backends(path) -> str:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    lines = ["# Chat brain backends (backends.json; keys and key files omitted)",
             f"Default {d.get('default')}, fallback {d.get('fallback')}."]
    for b in d.get("backends") or []:
        if not isinstance(b, dict):
            continue
        keep = {k: v for k, v in b.items() if not SECRETISH_KEY.search(k)}
        lines.append("- " + ", ".join(f"{k}={v}" for k, v in keep.items()))
    for sect in ("openai", "ollama", "omen"):
        if isinstance(d.get(sect), dict):
            lines.append(f"{sect} settings: " + ", ".join(
                f"{k}={v}" for k, v in d[sect].items() if not SECRETISH_KEY.search(k)))
    return "\n".join(lines)


def run_host(ctx) -> dict:
    out = new_out()
    mc = _mc(ctx.cfg)
    s = Sync(ctx, "host:", out)
    reads = (("duties", lambda: render_duties(read_duties(ctx.cfg))),
             ("facts", lambda: read_facts()),
             ("units", lambda: (redact_assignments(ctx.redactor, read_units()), {})),
             ("backends", lambda: (render_backends(config.expand(
                 fleet_cfg(ctx.cfg).get("backends_file") or "~/.config/retro-chat-brain/backends.json")), {})))
    for name, fn in reads:
        if _stopped(ctx):
            break
        try:
            text, meta = fn()
        except Exception as e:  # noqa: BLE001 - a failed read keeps the previous doc
            out["errors"].append(f"host:{name}-{type(e).__name__}")
            continue
        # State, not an event: no ts, so an unchanged host rewrites nothing.
        d = doc(f"host:{name}", source="host", corpus="host", title=f"Dev host {name}", wclass="host",
                trusted=1, meta=meta)
        s.put(d, chunk_markdown(text, heading_prefix=f"host {name}", max_chars=mc), prio=PRIO["fleet"])
    s.close(complete=False)              # fixed refs, never deleted
    return out


# ------------------------------------------------------------------ opnotes

FRONT_RE = re.compile(r"\A---\n(.*?)\n---\n?", re.S)


def split_front(text: str) -> tuple[dict, str]:
    m = FRONT_RE.match(text)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if mm and mm.group(2):
            fm[mm.group(1)] = mm.group(2).strip().strip('"')
    return fm, text[m.end():]


def run_opnotes(ctx) -> dict:
    out = new_out()
    mc = _mc(ctx.cfg)
    for ent in config.get(ctx.cfg, "sources.opnotes", []) or []:
        name, d = ent.get("name"), config.expand(ent.get("dir") or "")
        if not name or not d:
            continue
        deny = {x.lower() for x in ent.get("deny") or []}
        only = {x.lower() for x in ent.get("only") or []} if ent.get("only") is not None else None
        s = Sync(ctx, f"opnote:{name}:", out)
        try:
            files = sorted(p for p in d.glob("*.md") if p.is_file())
        except OSError as e:
            out["errors"].append(f"opnotes:{type(e).__name__}")
            continue
        complete = True
        for p in files:
            stem = p.stem
            if stem.lower() in deny or (only is not None and stem.lower() not in only) or is_never_read(str(p), cfg=ctx.cfg):
                continue
            if _stopped(ctx):
                complete = False
                break
            try:
                st = p.stat()
                text = read_text(p)
            except OSError:
                complete = False
                continue
            if text is None:
                continue
            fm, body = split_front(text)
            title = f"Operator note ({name}): " + (fm.get("description") or fm.get("name") or stem)
            dd = doc(f"opnote:{name}:{stem}", source="opnote", corpus="opnote", title=title, wclass="opnote",
                     ts=st.st_mtime, trusted=1, visibility=ent.get("visibility") or "all",
                     meta={"project": name, "stem": stem, "name": fm.get("name") or stem})
            s.put(dd, chunk_markdown(body, heading_prefix=f"opnote {name} {stem}", max_chars=mc), prio=PRIO["fleet"])
        s.close(complete=complete)
    return out


# ---------------------------------------------------------------- hostfiles

def run_hostfiles(ctx) -> dict:
    out = new_out()
    mc = _mc(ctx.cfg)
    vendor = set(config.get(ctx.cfg, "generic_excludes.vendor_dirs", []) or [])
    cur = ctx.state.setdefault("files", {})
    for ent in config.get(ctx.cfg, "sources.hostfiles", []) or []:
        name, root = ent.get("name"), config.expand(ent.get("dir") or "")
        if not name or not root.is_dir():
            continue
        exts = {e.lower() for e in ent.get("ext") or []}
        depth = int(ent.get("depth", 2))
        s = Sync(ctx, f"hostfile:{name}:", out)
        complete = True
        for dirpath, dirnames, filenames in os.walk(root):
            # depth counts a file's path components, as find -maxdepth does.
            if len(Path(dirpath).relative_to(root).parts) + 1 >= depth:
                dirnames[:] = []
            dirnames[:] = sorted(x for x in dirnames if x not in vendor and not x.startswith(".")
                                 and not is_never_read(os.path.join(dirpath, x) + "/", cfg=ctx.cfg))
            for fn in sorted(filenames):
                p = Path(dirpath) / fn
                if p.suffix.lower() not in exts or p.is_symlink() or is_never_read(str(p), cfg=ctx.cfg):
                    continue
                if _stopped(ctx):
                    s.close(complete=False)
                    return out
                rel = p.relative_to(root).as_posix()
                ref = f"hostfile:{name}:{rel}"
                try:
                    st = p.stat()
                    if cur.get(ref) == sig(st) and ref in s.existing:
                        s.keep(ref)
                        out["skipped"] += 1
                        continue
                    text = read_text(p)
                except OSError:
                    complete = False
                    continue
                if text is None:
                    continue
                d = doc(ref, source="hostfile", corpus=f"hostfile:{name}", title=f"{name}/{rel} (host file)",
                        wclass="hostfile", ts=st.st_mtime, trusted=1, visibility=ent.get("visibility") or "all",
                        meta={"name": name, "path": rel})
                if s.put(d, chunk_for_path(rel, text, heading_prefix=f"hostfile:{name}:{rel}", max_chars=mc),
                         prio=PRIO["fleet"]):
                    cur[ref] = sig(st)
        s.close(complete=complete)
    return out


# -------------------------------------------------------------------- tasks

def render_task(ip: str, state: str, t: dict) -> str:
    lines = [f"Deferred agent commands for {ip} ({state}), queued {day(t.get('created'))}"
             + (f", finished {day(t.get('finished'))}" if t.get("finished") else "")
             + f", {t.get('attempts', 0)} failed attempt(s) before sending.",
             f"Label: {t.get('label') or '(none)'}"]
    results = {r.get("cmd"): r for r in t.get("results") or [] if isinstance(r, dict)}
    for c in t.get("cmds") or []:
        r = results.get(c)
        if r is None:
            lines.append(f"- {c} -> not run")
        else:
            outp = str(r.get("output") or r.get("error") or "")[:600]
            lines.append(f"- {c} -> {'ok' if r.get('ok') else 'FAILED'}: {outp}")
    if t.get("error"):
        lines.append(f"Error: {str(t['error'])[:600]}")
    return "\n".join(lines)


def run_tasks(ctx) -> dict:
    out = new_out()
    root = config.expand(fleet_cfg(ctx.cfg).get("tasks_dir") or "~/.retro-fleet/chat-tasks")
    cur = ctx.state.setdefault("files", {})
    mc = _mc(ctx.cfg)
    s = Sync(ctx, "task:", out)
    try:
        ips = sorted(x for x in os.listdir(root) if _is_ipv4(x))
    except OSError:
        return out
    for ip in ips:
        for state in ("done", "failed"):
            try:
                files = sorted((root / ip / state).glob("*.json"))
            except OSError:
                continue
            for p in files:
                if _stopped(ctx):
                    s.close(complete=False)
                    return out
                try:
                    st = p.stat()
                    key = f"{ip}/{state}/{p.name}"
                    seen = cur.get(key) or {}
                    if seen.get("sig") == sig(st) and seen.get("ref") in s.existing:
                        s.keep(seen["ref"])
                        out["skipped"] += 1
                        continue
                    t = json.loads(read_text(p) or "null")
                except (OSError, ValueError):
                    out["errors"].append("tasks:unreadable")
                    continue
                if not isinstance(t, dict):
                    continue
                tid = re.sub(r"[^A-Za-z0-9._-]", "_", str(t.get("id") or p.stem))[:80]
                d = doc(f"task:{ip}:{tid}", source="task", corpus="task", key=ip, wclass="task",
                        title=f"Deferred task {tid[:40]} for {ip} - {state}", ts=t.get("finished") or t.get("created"),
                        inject=0, meta={"ip": ip, "state": state, "cmds": len(t.get("cmds") or [])})
                if s.put(d, chunk_plain(render_task(ip, state, t), heading_prefix=f"task {ip} {tid}", max_chars=mc),
                         prio=PRIO["fleet"], entropy=True):
                    cur[key] = {"sig": sig(st), "ref": d["ref"]}
    s.close(complete=False)              # a task record is history: it stays after the queue prunes it
    return out


# ------------------------------------------------------------------- primer

def build_primer(ctx, now: float | None = None) -> str | None:
    """From the stored inventory and host docs (each the last SUCCESSFUL
    read). None when there is no current box to describe."""
    now = time.time() if now is None else now
    max_age = float(fleet_cfg(ctx.cfg).get("primer_max_age_days", 60)) * 86400
    cur, seen = [], []
    for ref in sorted(ctx.index.refs("inventory:")):
        d = ctx.index.doc(ref, unfiltered=True, parts=())
        if d is None:
            continue
        m = d.get("meta") or {}
        if m.get("state") == "current" and d.get("ts") and now - d["ts"] <= max_age and m.get("ip"):
            cur.append(m)
        else:
            seen.append(m.get("hostname") or ref.split(":", 1)[1])
    if not cur:
        return None
    cur.sort(key=lambda m: tuple(int(x) for x in m["ip"].split(".")))
    lines = ["Retro fleet (each box's own hardware record; newest per address, written in the last 60 days):"]
    for m in cur:
        line = f"{m['ip']} {m.get('hostname')}: {m.get('os')}, {m.get('cpu')}, {m.get('card')}"
        lines.append(line + (f" - {m['role']}" if m.get("role") else ""))
    host = ctx.index.doc("host:duties", unfiltered=True, parts=())
    facts = ctx.index.doc("host:facts", unfiltered=True, parts=())
    tail = []
    if host:
        hm = host.get("meta") or {}
        ips = [ip for ip in ((facts or {}).get("meta") or {}).get("ips") or [] if ip.startswith("192.168.")]
        svc = [x for x in hm.get("services") or [] if x and x.startswith("retro-")]
        tail.append(f"Dev host{(' ' + ips[0]) if ips else ''} runs: " + ", ".join(svc)
                    + (f"; {hm['game_servers']} game servers" if hm.get("game_servers") else "") + ".")
    also = "Also seen (older or build-VM records): " + ", ".join(sorted(set(seen))) if seen else ""
    text = "\n".join(lines + tail + ([also] if also else []))
    if len(text) > PRIMER_MAX:
        text = "\n".join(lines + tail)
    if len(text) > PRIMER_MAX:
        text = text[:PRIMER_MAX - 4].rsplit("\n", 1)[0] + "\n..."
    return text + "\n"


def run_primer(ctx, now: float | None = None) -> dict:
    out = new_out(written=0)
    text = build_primer(ctx, now)
    if text is None:
        out["errors"].append("primer:no-current-box")
        return out
    p = config.primer_path(ctx.home)
    try:
        if p.exists() and p.read_text(encoding="utf-8") == text:
            out["skipped"] += 1
            return out
        config.atomic_write(p, text.encode("utf-8"), 0o600)
        out["written"] = 1
    except OSError as e:
        out["errors"].append(f"primer:{type(e).__name__}")
    return out


def passes(cfg) -> list:
    every = float(config.get(cfg, "intervals.fleet_s", 1800) or 1800)
    host_s = float(config.get(cfg, "intervals.host_s", 1800) or 1800)
    P = config.Pass
    return [P("fleetbook", every, run_fleetbook, first_delay_s=15, deadline_s=300),
            P("inventory", every, run_inventory, first_delay_s=25, deadline_s=300),
            P("library", every, run_library, first_delay_s=35, deadline_s=900),
            P("compat", every, run_compat, first_delay_s=45, deadline_s=300),
            P("host", host_s, run_host, first_delay_s=60, deadline_s=420),
            P("opnotes", every, run_opnotes, first_delay_s=70, deadline_s=300),
            P("hostfiles", every, run_hostfiles, first_delay_s=80, deadline_s=300),
            P("tasks", every, run_tasks, first_delay_s=90, deadline_s=300),
            P("primer", every, run_primer, first_delay_s=600, deadline_s=60)]
