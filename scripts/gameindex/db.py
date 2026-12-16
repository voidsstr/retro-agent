"""db.py — the fleet's game + server index (SQLite).

One file at ~/.retro-fleet/gameservers.db, alongside the fleetbook. Four
tables, each answering one question:

  machines         which boxes have we indexed, and what was the index hash
  installed_games  what is installed on each box
  servers          which internet servers are alive right now, per engine
  favorites_state  what we last WROTE to each box, so we can skip a no-op

`favorites_state.applied_hash` is what makes "refresh only if there are
changes" real: the sync pass computes the favorites payload it would write,
hashes it, and writes nothing when the hash matches what is already on the
box. Without it every cycle would rewrite every config file on every machine
every five minutes, which on a Pentium III over SMB is not free -- and would
also clobber a game's config while someone is playing.

WAL mode: the sync timer, an operator on the CLI, and the chat brain all read
this concurrently.
"""
import os
import sqlite3
import time
from pathlib import Path

DB_PATH = os.environ.get(
    "RETRO_GAMEINDEX_DB",
    str(Path.home() / ".retro-fleet" / "gameservers.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS machines (
    ip            TEXT PRIMARY KEY,
    hostname      TEXT DEFAULT '',
    os            TEXT DEFAULT '',
    agent_version TEXT DEFAULT '',
    index_hash    TEXT DEFAULT '',
    indexed_at    TEXT,
    last_seen     TEXT,
    note          TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS installed_games (
    ip        TEXT NOT NULL,
    game_key  TEXT NOT NULL,
    dir       TEXT NOT NULL,
    name      TEXT DEFAULT '',
    engine    TEXT DEFAULT '',
    exe       TEXT DEFAULT '',
    launcher  TEXT DEFAULT '',
    source    TEXT DEFAULT '',
    seen_at   TEXT,
    PRIMARY KEY (ip, game_key, dir)
);
CREATE INDEX IF NOT EXISTS idx_games_engine ON installed_games(engine);
CREATE INDEX IF NOT EXISTS idx_games_ip     ON installed_games(ip);

CREATE TABLE IF NOT EXISTS servers (
    engine       TEXT NOT NULL,
    addr         TEXT NOT NULL,           -- "ip:port"
    hostname     TEXT DEFAULT '',
    map          TEXT DEFAULT '',
    players      INTEGER DEFAULT 0,
    maxplayers   INTEGER DEFAULT 0,
    ping_ms      INTEGER DEFAULT 0,
    query_port   INTEGER DEFAULT 0,      -- UT99 wants this, NOT the game port
    gamename     TEXT DEFAULT '',
    passworded   INTEGER DEFAULT 0,
    is_local     INTEGER DEFAULT 0,       -- our own server on .132
    source       TEXT DEFAULT '',
    first_seen   TEXT,
    last_seen    TEXT,
    PRIMARY KEY (engine, addr)
);
CREATE INDEX IF NOT EXISTS idx_servers_live
    ON servers(engine, players DESC, ping_ms ASC);

CREATE TABLE IF NOT EXISTS favorites_state (
    ip           TEXT NOT NULL,
    game_key     TEXT NOT NULL,
    dir          TEXT NOT NULL,
    applied_hash TEXT DEFAULT '',
    applied_at   TEXT,
    detail       TEXT DEFAULT '',
    PRIMARY KEY (ip, game_key, dir)
);

-- What is STAGED on the box for the agent to put back at game launch
-- (agent 1.104.0, FAVAPPLY). One row per favourites FILE:
--   want    - the fingerprint of the bytes staged in `payload`
--   accepts - the fingerprints of the states we are willing to REPLACE: the
--             file as each render saw it, newest first. The library's own copy
--             is in there, which is what makes a GAMESYNC revert repairable;
--             anything NOT in the list is somebody's edit and is left alone.
-- A fingerprint is `<length>:<crc32 hex>` - see agent/shared/favapply.h for
-- why that, and not a cryptographic hash.
CREATE TABLE IF NOT EXISTS favorites_staged (
    ip        TEXT NOT NULL,
    target    TEXT NOT NULL,
    gamedir   TEXT DEFAULT '',
    payload   TEXT DEFAULT '',
    want      TEXT DEFAULT '',
    accepts   TEXT DEFAULT '',
    staged_at TEXT,
    PRIMARY KEY (ip, target)
);
"""


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def connect(path=None):
    con = sqlite3.connect(path or DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=30000")
    con.executescript(SCHEMA)
    _migrate(con)
    return con


def _migrate(con):
    """Add columns to a database that already exists.

    CREATE TABLE IF NOT EXISTS silently does nothing to a table that is
    already there, so a new column reaches an existing fleet DB only if we ask
    for it. Guarded by the actual table shape rather than a version number, so
    it is idempotent and cannot get out of step with the schema above.
    """
    have = {r["name"] for r in con.execute("PRAGMA table_info(servers)")}
    if "query_port" not in have:
        con.execute("ALTER TABLE servers ADD COLUMN query_port INTEGER DEFAULT 0")
        con.commit()


# --- machines + installed games ---------------------------------------------

def record_machine(con, ip, hostname="", os_ver="", agent_version="",
                   index_hash=None):
    cur = con.execute("SELECT index_hash FROM machines WHERE ip=?", (ip,))
    row = cur.fetchone()
    if row is None:
        con.execute(
            "INSERT INTO machines(ip,hostname,os,agent_version,index_hash,"
            "indexed_at,last_seen) VALUES(?,?,?,?,?,?,?)",
            (ip, hostname, os_ver, agent_version, index_hash or "",
             now() if index_hash else None, now()))
        return True  # changed
    changed = index_hash is not None and row["index_hash"] != index_hash
    con.execute(
        "UPDATE machines SET hostname=?, os=?, agent_version=?, last_seen=?"
        + (", index_hash=?, indexed_at=?" if changed else "")
        + " WHERE ip=?",
        ((hostname, os_ver, agent_version, now(), index_hash, now(), ip)
         if changed else (hostname, os_ver, agent_version, now(), ip)))
    return changed


def replace_games(con, ip, games):
    """Replace this machine's game list wholesale.

    Wholesale, not upsert: a game that was uninstalled must disappear, and the
    agent's index is the complete truth for that box at that moment.
    """
    con.execute("DELETE FROM installed_games WHERE ip=?", (ip,))
    con.executemany(
        "INSERT OR REPLACE INTO installed_games"
        "(ip,game_key,dir,name,engine,exe,launcher,source,seen_at)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        [(ip, g.get("key", ""), g.get("dir", ""), g.get("name", ""),
          g.get("engine", ""), g.get("exe", ""), g.get("launcher", ""),
          g.get("source", ""), now()) for g in games])


def games_for(con, ip=None, engine=None):
    q = "SELECT * FROM installed_games WHERE 1=1"
    args = []
    if ip:
        q += " AND ip=?"
        args.append(ip)
    if engine:
        q += " AND engine=?"
        args.append(engine)
    return con.execute(q + " ORDER BY ip, game_key", args).fetchall()


def keys_in_use(con):
    """Every game key installed anywhere on the fleet."""
    return [r["game_key"] for r in con.execute(
        "SELECT DISTINCT game_key FROM installed_games "
        "WHERE game_key <> '' ORDER BY game_key")]


def engines_in_use(con):
    """Engines actually present on the fleet -- do not scan masters for the rest."""
    return [r["engine"] for r in con.execute(
        "SELECT DISTINCT engine FROM installed_games "
        "WHERE engine NOT IN ('', '-') ORDER BY engine")]


# --- servers -----------------------------------------------------------------

def upsert_servers(con, engine, rows):
    for r in rows:
        con.execute(
            "INSERT INTO servers(engine,addr,hostname,map,players,maxplayers,"
            "ping_ms,query_port,gamename,passworded,is_local,source,"
            "first_seen,last_seen)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(engine,addr) DO UPDATE SET"
            " hostname=excluded.hostname, map=excluded.map,"
            " players=excluded.players, maxplayers=excluded.maxplayers,"
            " ping_ms=excluded.ping_ms, query_port=excluded.query_port,"
            " gamename=excluded.gamename,"
            " passworded=excluded.passworded, is_local=excluded.is_local,"
            " source=excluded.source, last_seen=excluded.last_seen",
            (engine, r["addr"], r.get("hostname", ""), r.get("map", ""),
             r.get("players", 0), r.get("maxplayers", 0), r.get("ping_ms", 0),
             int(r.get("query_port", 0) or 0),
             r.get("gamename", ""), int(r.get("passworded", 0)),
             int(r.get("is_local", 0)), r.get("source", ""), now(), now()))


def prune_servers(con, older_than_s=3600):
    """Drop servers we have not seen in a while, so favorites stay joinable."""
    cutoff = time.strftime("%Y-%m-%d %H:%M:%S",
                           time.localtime(time.time() - older_than_s))
    return con.execute("DELETE FROM servers WHERE last_seen < ? AND is_local=0",
                       (cutoff,)).rowcount


def best_servers(con, engine, limit=16, fresh_s=900, accepts=None,
                 local_only=False, strict_accepts=False, incumbent=None,
                 incumbent_fresh_s=3600):
    """Live servers for an engine, our own first, then busiest-and-closest.

    `accepts`, when given, is the set of gamenames the asking TITLE can
    actually join. It is applied to every server WE CURATED -- our own on .132
    and the seeded ones -- and not to a master's output, unless
    `strict_accepts`: then an internet server must NAME one of those games
    too. Team Arena is why that exists - its game module reports
    "missionpack", and a Team Arena client cannot join a baseq3 server, so
    the permissive rule would hand it a list it can join none of.

    `incumbent`, when given, is a predicate true for a server that is ALREADY
    in the favourites file on the box. Those are kept ahead of the ranking
    while they are still alive and eligible; the ranking only fills vacancies.
    Without it, with ~575 live Quake III servers and 16 slots, a server
    crossing a player bucket anywhere in the world reshuffled the cut and
    every box was rewritten on every pass - a steady state that never said
    "unchanged".

    "Alive" for an incumbent is judged over `incumbent_fresh_s` (an hour - the
    horizon `prune_servers` keeps a row for), not the 15 minutes a NEWCOMER
    must have been seen in. Discovery does not re-probe every server every
    pass: what the masters return varies (the 05:34 pass on 2026-09-29 was
    handed 389 addresses, the passes either side 862), a third of what they
    list does not answer any one probe, and the 32-port bot farms answer a
    burst of queries partially - so a live server's last_seen routinely sits
    15-60 minutes old
    (measured on the live DB 2026-09-29 05:04 and 05:24: 34-40 Q3 rows that
    reported players sat in that band). With the 15-minute rule an incumbent
    fell out whenever a pass happened to miss it, the file was rewritten, and
    a sibling port of the same host took its place: replaying the boxes' own
    files through five sampled real passes (05:04-05:39) rewrote all 7 Q3
    autoexecs in three of them, every time for incumbents 15-30 minutes old
    that still reported players (-50.116.39.92:32025 +:32022, then -:32022).
    With the hour: one rewrite, for a server unseen for over an hour.
    An incumbent still needs people on at its LAST observation (or to be a
    curated seed): one that emptied is replaced on the next pass, one that
    stopped answering at the latest when its row is pruned.

    The line is drawn at "did we choose this address". For our own servers and
    a hand-kept seed list we know exactly what is running, so handing a
    Counter-Strike client the Specialists server, a Quake III client the
    OpenArena one, or Unreal Gold and Deus Ex a list of UT99 servers is a dead
    entry we can simply prevent -- and the last of those was about to happen.
    For a master's list we have no reliable mod taxonomy, so the permissive
    behaviour is kept rather than silently shrinking a list that works.

    `local_only` is the stronger statement, and RTCW is why it exists. RTCW is
    a Quake III ENGINE but a different GAME: it shares the `q3` bucket, so the
    permissive master rule handed it sixteen live Quake III Arena servers,
    every one of which refuses a WolfMP client. Where a title's engine bucket
    is dominated by a game it cannot join, "our own servers or nothing" is the
    only honest list -- and an empty favourites list is better than sixteen
    entries that all fail to connect.

    Deduped by host IP, but again only for the internet ones. Big hosts run
    eight ports of the same server and would otherwise eat every favourite
    slot -- that is a lesson from the Q3 recipe, not a hypothetical. Applying
    it to OUR servers was a bug: they all live on .132, so a box was given one
    of them and never the rest. Applying it to the CURATED SEEDS was the same
    bug again (2026-09-29): the UT99 seed list names 85.214.243.170:7777 and
    :9000 on purpose - two different servers - so only one could survive, and
    which one was decided by a "ping" that is really a 2.5 s read timeout.
    UT99's favourites flipped between the two on every other pass on every
    box. Seeds are chosen by hand; each one is its own server.
    """
    now_t = time.time()
    cutoff = time.strftime("%Y-%m-%d %H:%M:%S",
                           time.localtime(now_t - fresh_s))
    # A row old enough to be only an INCUMBENT's is fetched too, and filtered
    # below: only a server the box already lists may be that stale.
    fetch_cutoff = cutoff if incumbent is None else time.strftime(
        "%Y-%m-%d %H:%M:%S",
        time.localtime(now_t - max(fresh_s, incumbent_fresh_s)))
    # Rank on BUCKETED liveliness, not the raw numbers.
    #
    # There are ~575 live Quake III servers and only 16 slots, so the cut is
    # made at rank 16 of 575. Ranking on exact player counts means one person
    # joining a server anywhere in the world can reshuffle which servers make
    # the cut, and the file is rewritten on every box on the next pass. A
    # server with 12 players is not meaningfully better than one with 11, so
    # they are grouped in fours (and pings in 25ms bands) and the tie is
    # broken on the address, which never moves. Membership then changes only
    # when a server crosses a band -- much rarer, and a real change when it
    # happens.
    # `players > 0` is a defence against a MASTER's list -- 900 addresses of
    # which 584 answer and most are empty, so without it the favourites are
    # 16 ghost towns. It is the wrong rule for an address we chose ourselves:
    # a curated UT99 server that happens to be empty right now is still one of
    # the known-good community servers, and dropping it churns the file every
    # time somebody quits. Curated entries need only to be ALIVE.
    rows = con.execute(
        "SELECT * FROM servers WHERE engine=? AND passworded=0"
        " AND (is_local=1 OR (last_seen >= ?"
        "      AND (source='seed' OR players > 0)))"
        " ORDER BY is_local DESC, (players/4) DESC, (ping_ms/25) ASC, addr ASC",
        (engine, fetch_cutoff)).fetchall()
    eligible = []
    for r in rows:
        if local_only and not r["is_local"]:
            continue
        if not r["is_local"] and (r["last_seen"] or "") < cutoff and \
                not (incumbent is not None and incumbent(r)):
            continue           # seen too long ago for anything but an incumbent
        curated = bool(r["is_local"]) or (r["source"] or "") == "seed"
        gamename = (r["gamename"] or "").strip().lower()
        if accepts and curated:
            if gamename and gamename not in accepts:
                continue
        elif accepts and strict_accepts and gamename not in accepts:
            continue
        eligible.append(r)

    out, seen_hosts, taken = [], set(), set()

    def take(r):
        if len(out) >= limit or r["addr"] in taken:
            return
        if not (r["is_local"] or (r["source"] or "") == "seed"):
            host = r["addr"].rsplit(":", 1)[0]
            if host in seen_hosts:
                return
            seen_hosts.add(host)
        out.append(r)
        taken.add(r["addr"])

    # Ours first (the ORDER BY puts them there), then whatever the box
    # already lists and is still eligible, then the ranking for what is left.
    for r in eligible:
        if r["is_local"]:
            take(r)
    if incumbent is not None:
        for r in eligible:
            if not r["is_local"] and incumbent(r):
                take(r)
    for r in eligible:
        if not r["is_local"]:
            take(r)

    # SELECT by liveliness, but RENDER in a stable order.
    #
    # Ordering the output by player count means the file's content changes
    # every time anybody joins or leaves a server anywhere in the world, so
    # the applied-hash check never matches and every box is rewritten every
    # five minutes -- the exact cost "refresh only if there are changes"
    # exists to avoid. Measured on .171: two passes ninety seconds apart both
    # rewrote Quake III and both UT99 trees, purely from reordering.
    #
    # Sorting by address instead means a rewrite happens only when the SET of
    # servers actually changes. Our own servers keep the top slots, because on
    # this LAN they are the ones that matter.
    return sorted(out, key=lambda r: (0 if r["is_local"] else 1, r["addr"]))


# --- favorites state ---------------------------------------------------------

def applied_hash(con, ip, game_key, dir_):
    row = con.execute(
        "SELECT applied_hash FROM favorites_state WHERE ip=? AND game_key=? AND dir=?",
        (ip, game_key, dir_)).fetchone()
    return row["applied_hash"] if row else None


def record_applied(con, ip, game_key, dir_, h, detail=""):
    con.execute(
        "INSERT INTO favorites_state(ip,game_key,dir,applied_hash,applied_at,detail)"
        " VALUES(?,?,?,?,?,?)"
        " ON CONFLICT(ip,game_key,dir) DO UPDATE SET"
        " applied_hash=excluded.applied_hash, applied_at=excluded.applied_at,"
        " detail=excluded.detail",
        (ip, game_key, dir_, h, now(), detail))


# --- staged favourites (what the agent puts back at game launch) -------------

MAX_ACCEPT = 8


def staged_row(con, ip, target):
    """The staged entry for one favourites file, or None."""
    return con.execute(
        "SELECT * FROM favorites_staged WHERE ip=? AND target=?",
        (ip, target)).fetchone()


def record_staged(con, ip, target, gamedir, payload, want, accepts):
    """`accepts` is a list of fingerprints, newest first; it is capped here."""
    acc = []
    for a in accepts:
        if a and a != want and a not in acc:
            acc.append(a)
    con.execute(
        "INSERT INTO favorites_staged(ip,target,gamedir,payload,want,accepts,"
        "staged_at) VALUES(?,?,?,?,?,?,?)"
        " ON CONFLICT(ip,target) DO UPDATE SET gamedir=excluded.gamedir,"
        " payload=excluded.payload, want=excluded.want,"
        " accepts=excluded.accepts, staged_at=excluded.staged_at",
        (ip, target, gamedir, payload, want, ",".join(acc[:MAX_ACCEPT]), now()))
    con.commit()
    return acc[:MAX_ACCEPT]


def staged_for(con, ip):
    return list(con.execute(
        "SELECT * FROM favorites_staged WHERE ip=? ORDER BY target", (ip,)))
