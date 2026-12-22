"""SOC local : collecte, corrélation, incidents. Toutes les données viennent des
journaux de la machine (sshd, pare-feu MavOS, Suricata, fail2ban)."""
import datetime
import ipaddress
import json
import os
import re
import sqlite3

from mavos import core

NAME = "soc"
SUMMARY = "SOC : événements, corrélation, incidents, sources des attaques"
DB = "/var/lib/mavos/soc/soc.db"
EVE = "/var/log/suricata/eve.json"
STATES = ("open", "investigating", "closed", "false_positive")
SCHEMA = """
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, time TEXT, epoch REAL, source TEXT, type TEXT,
  severity TEXT, src_ip TEXT, src_port INTEGER, dst_ip TEXT, dst_port INTEGER, proto TEXT, country TEXT,
  host TEXT, message TEXT, uid TEXT UNIQUE);
CREATE INDEX IF NOT EXISTS ev_ip ON events(src_ip, epoch);
CREATE INDEX IF NOT EXISTS ev_t ON events(epoch);
CREATE TABLE IF NOT EXISTS incidents(id INTEGER PRIMARY KEY, opened TEXT, updated TEXT, last_epoch REAL, rule TEXT,
  severity TEXT, src_ip TEXT, country TEXT, events INTEGER, status TEXT DEFAULT 'open', summary TEXT, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS cursors(name TEXT PRIMARY KEY, value TEXT);
"""
SSH_FAIL = re.compile(r"(?:Failed \S+ for (?:invalid user )?(?P<user>\S*) from|Invalid user (?P<iu>\S*) from) (?P<ip>[0-9a-fA-F.:]+) port (?P<port>\d+)")
SSH_OK = re.compile(r"Accepted (?P<how>\S+) for (?P<user>\S+) from (?P<ip>[0-9a-fA-F.:]+) port (?P<port>\d+)")
BAN = re.compile(r"\[(?P<jail>[^\]]+)\] Ban (?P<ip>[0-9a-fA-F.:]+)")


def connect():
    p = core.path(DB)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    db = sqlite3.connect(p, timeout=20)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


_geo = {}


def country(ip):
    """Pays estimé (indicatif) via la base GeoIP locale ; None si inconnu."""
    if ip in _geo:
        return _geo[ip]
    cc = None
    try:
        a = ipaddress.ip_address(ip)
        if a.is_global:
            r = core.run(["geoiplookup6" if a.version == 6 else "geoiplookup", ip], timeout=5)
            m = re.search(r": ([A-Z]{2}),", r.out)
            cc = m[1] if m else None
    except ValueError:
        pass
    _geo[ip] = cc
    return cc


# --- Analyse des sources ------------------------------------------------------
def parse_journal(j):
    """Entrée journald (dict) -> événement ou None."""
    msg = j.get("MESSAGE")
    if not isinstance(msg, str):
        return None
    ident = j.get("SYSLOG_IDENTIFIER", "")
    ev = {"epoch": int(j.get("__REALTIME_TIMESTAMP", 0)) / 1e6, "host": j.get("_HOSTNAME"), "uid": j.get("__CURSOR"),
          "message": msg[:500]}
    if ident.startswith("sshd"):
        m = SSH_FAIL.search(msg)
        if m:
            return {**ev, "source": "sshd", "type": "ssh_fail", "severity": "low", "src_ip": m["ip"], "src_port": int(m["port"]),
                    "dst_port": 22, "proto": "tcp"}
        m = SSH_OK.search(msg)
        if m:
            return {**ev, "source": "sshd", "type": "ssh_login", "severity": "info", "src_ip": m["ip"], "src_port": int(m["port"]),
                    "dst_port": 22, "proto": "tcp"}
    if ident == "kernel" and msg.startswith("mavos-drop: "):
        f = dict(x.split("=", 1) for x in msg.split() if "=" in x)
        if f.get("SRC"):
            return {**ev, "source": "firewall", "type": "fw_drop", "severity": "info", "src_ip": f["SRC"], "dst_ip": f.get("DST"),
                    "src_port": int(f["SPT"]) if f.get("SPT") else None, "dst_port": int(f["DPT"]) if f.get("DPT") else None,
                    "proto": f.get("PROTO", "").lower()}
    if ident.startswith("fail2ban"):
        m = BAN.search(msg)
        if m:
            return {**ev, "source": "fail2ban", "type": "ban", "severity": "medium", "src_ip": m["ip"]}
    return None


def parse_eve(line):
    try:
        j = json.loads(line)
        if j.get("event_type") != "alert":
            return None
        al = j["alert"]
        ts = datetime.datetime.strptime(j["timestamp"], "%Y-%m-%dT%H:%M:%S.%f%z").timestamp()
    except (ValueError, KeyError, TypeError):
        return None
    return {"epoch": ts, "host": j.get("host") or os.uname().nodename, "source": "suricata", "type": al.get("category") or "ids_alert",
            "severity": {1: "high", 2: "medium", 3: "low"}.get(al.get("severity"), "low"),
            "uid": f"eve:{ts}:{j.get('flow_id')}:{al.get('signature_id')}", "message": al.get("signature", "")[:500],
            "src_ip": j.get("src_ip"), "src_port": j.get("src_port"), "dst_ip": j.get("dest_ip"), "dst_port": j.get("dest_port"),
            "proto": (j.get("proto") or "").lower()}


COLS = ("time", "epoch", "source", "type", "severity", "src_ip", "src_port", "dst_ip", "dst_port", "proto", "country", "host", "message", "uid")


def store(db, events):
    n = 0
    for e in events:
        e["time"] = datetime.datetime.fromtimestamp(e["epoch"], datetime.timezone.utc).isoformat(timespec="seconds")
        e["country"] = country(e["src_ip"]) if e.get("src_ip") else None
        n += db.execute(f"INSERT OR IGNORE INTO events({','.join(COLS)}) VALUES({','.join('?' * len(COLS))})",
                        [e.get(c) for c in COLS]).rowcount
    return n


def cursor(db, name, value=None):
    if value is None:
        r = db.execute("SELECT value FROM cursors WHERE name=?", (name,)).fetchone()
        return r["value"] if r else None
    db.execute("INSERT OR REPLACE INTO cursors VALUES(?,?)", (name, value))


def ingest(db):
    total = 0
    cur = cursor(db, "journal")
    cmd = ["journalctl", "-o", "json", "--no-pager", "-t", "sshd", "-t", "sshd-session", "-t", "kernel", "-t", "fail2ban.actions", "-t", "fail2ban-server"]
    r = core.run(cmd + ([f"--after-cursor={cur}"] if cur else ["--since", "-1d"]), timeout=120)
    if not r.ok and cur:  # curseur perdu après rotation du journal
        r = core.run(cmd + ["--since", "-1d"], timeout=120)
    evs, last = [], None
    for line in r.out.splitlines():
        try:
            j = json.loads(line)
        except ValueError:
            continue
        last = j.get("__CURSOR") or last
        e = parse_journal(j)
        if e:
            evs.append(e)
    total += store(db, evs)
    if last:
        cursor(db, "journal", last)
    p = core.path(EVE)
    if os.path.exists(p):
        st = os.stat(p)
        ino, _, off = (cursor(db, "eve") or "0:0").partition(":")
        off = int(off) if ino == str(st.st_ino) and int(off) <= st.st_size else 0
        with open(p, "rb") as f:
            f.seek(off)
            chunk = f.read(64 << 20)
        cut = chunk.rfind(b"\n") + 1  # ne pas consommer une ligne en cours d'écriture
        total += store(db, [e for e in (parse_eve(l) for l in chunk[:cut].decode("utf-8", "replace").splitlines()) if e])
        cursor(db, "eve", f"{st.st_ino}:{off + cut}")
    return total


# --- Corrélation ----------------------------------------------------------------
def raise_incident(db, rule, sev, ip, n, last, summary):
    """Une même règle/IP active depuis moins d'une heure met à jour l'incident."""
    r = db.execute("SELECT * FROM incidents WHERE rule=? AND src_ip IS ? ORDER BY id DESC LIMIT 1", (rule, ip)).fetchone()
    if r and last <= r["last_epoch"]:
        return
    if r and (r["status"] in ("open", "investigating") or last - r["last_epoch"] < 3600):
        db.execute("UPDATE incidents SET updated=?, last_epoch=?, events=MAX(events,?), summary=? WHERE id=?", (core.now(), last, n, summary, r["id"]))
        return
    db.execute("INSERT INTO incidents(opened,updated,last_epoch,rule,severity,src_ip,country,events,summary) VALUES(?,?,?,?,?,?,?,?,?)",
               (core.now(), core.now(), last, rule, sev, ip, country(ip) if ip else None, n, summary))
    core.run(["logger", "-t", "mavos-soc", "-p", "auth.warning", "--", f"incident {rule} {ip}: {summary}"])


def correlate(db, now=None):
    now = now or datetime.datetime.now().timestamp()
    for r in db.execute("SELECT src_ip, COUNT(*) n, MAX(epoch) t, MIN(epoch) t0 FROM events WHERE type='ssh_fail' AND epoch>? "
                        "GROUP BY src_ip HAVING n>=5", (now - 600,)).fetchall():
        raise_incident(db, "ssh_bruteforce", "medium", r["src_ip"], r["n"], r["t"], f"{r['n']} échecs SSH en 10 minutes")
    for r in db.execute("SELECT o.src_ip ip, o.epoch t, o.message m, (SELECT COUNT(*) FROM events f WHERE f.src_ip=o.src_ip AND "
                        "f.type='ssh_fail' AND f.epoch BETWEEN o.epoch-3600 AND o.epoch) n FROM events o WHERE o.type='ssh_login' AND o.epoch>?",
                        (now - 3600,)).fetchall():
        if r["n"] >= 5:
            raise_incident(db, "ssh_compromise", "critical", r["ip"], r["n"] + 1, r["t"], f"Connexion SSH réussie après {r['n']} échecs")
    for r in db.execute("SELECT src_ip, COUNT(DISTINCT dst_port) p, COUNT(*) n, MAX(epoch) t FROM events WHERE type='fw_drop' AND epoch>? "
                        "GROUP BY src_ip HAVING p>=15", (now - 300,)).fetchall():
        raise_incident(db, "port_scan", "medium", r["src_ip"], r["n"], r["t"], f"{r['p']} ports différents essayés en 5 minutes")
    for r in db.execute("SELECT src_ip, message, COUNT(*) n, MAX(epoch) t FROM events WHERE source='suricata' AND severity='high' AND epoch>? "
                        "GROUP BY src_ip, message", (now - 3600,)).fetchall():
        raise_incident(db, f"ids:{r['message'][:80]}", "high", r["src_ip"], r["n"], r["t"], r["message"])


def collect():
    """Appelé chaque minute. Conserve 90 jours d'événements."""
    db = connect()
    with db:
        n = ingest(db)
        correlate(db)
        db.execute("DELETE FROM events WHERE epoch < ?", (datetime.datetime.now().timestamp() - 90 * 86400,))
    s = summary(db)
    s["ingested"] = n
    db.close()
    return s


HOSTILE = "type NOT IN ('ssh_login')"


def summary(db, hours=24):
    since = datetime.datetime.now().timestamp() - hours * 3600
    q = lambda sql, *a: [dict(r) for r in db.execute(sql, a).fetchall()]
    src = {"sshd/journald": core.have("journalctl"), "suricata": os.path.exists(core.path(EVE)),
           "fail2ban": core.unit_state("fail2ban.service")["active"], "geoip": core.have("geoiplookup")}
    return {"time": core.now(), "hours": hours, "sources": src,
            "events": q(f"SELECT COUNT(*) n FROM events WHERE epoch>? AND {HOSTILE}", since)[0]["n"],
            "open_incidents": q("SELECT COUNT(*) n FROM incidents WHERE status IN ('open','investigating')")[0]["n"],
            "by_type": q(f"SELECT type, COUNT(*) n FROM events WHERE epoch>? AND {HOSTILE} GROUP BY type ORDER BY n DESC LIMIT 10", since),
            "by_country": q(f"SELECT country, COUNT(*) n, COUNT(DISTINCT src_ip) ips FROM events WHERE epoch>? AND country IS NOT NULL AND {HOSTILE} GROUP BY country ORDER BY n DESC", since),
            "top_sources": q(f"SELECT src_ip, country, COUNT(*) n, MAX(time) last FROM events WHERE epoch>? AND src_ip IS NOT NULL AND {HOSTILE} GROUP BY src_ip ORDER BY n DESC LIMIT 15", since),
            "by_hour": q(f"SELECT CAST((epoch-?)/3600 AS INT) h, COUNT(*) n FROM events WHERE epoch>? AND {HOSTILE} GROUP BY h ORDER BY h", since, since),
            "incidents": q("SELECT * FROM incidents ORDER BY (status IN ('open','investigating')) DESC, last_epoch DESC LIMIT 50"),
            "recent": q("SELECT time,source,type,severity,src_ip,src_port,dst_ip,dst_port,proto,country,host,message FROM events ORDER BY epoch DESC LIMIT 60")}


def render(s):
    on = [k for k, v in s["sources"].items() if v]
    out = [f"SOC — {s['hours']} dernières heures : {s['events']} événements, {s['open_incidents']} incident(s) ouvert(s)",
           f"Sources actives : {', '.join(on) or 'aucune'}", ""]
    if s["incidents"]:
        out.append(core.table([[i["id"], i["severity"], i["status"], i["src_ip"], i["country"], i["events"], i["summary"]] for i in s["incidents"][:15]],
                              ["#", "Criticité", "Statut", "Source", "Pays*", "Évts", "Résumé"]))
    if s["top_sources"]:
        out += ["", core.table([[t["src_ip"], t["country"], t["n"], t["last"]] for t in s["top_sources"]], ["IP source", "Pays*", "Évts", "Dernier"]),
                "* Estimation par base GeoIP : ne prouve pas l'emplacement réel de l'attaquant."]
    return "\n".join(out)


def cmd_status(a):
    core.need_root()
    a.render = render
    db = connect()
    return summary(db, a.hours)


def cmd_collect(a):
    core.need_root()
    print(f"{collect()['ingested']} nouvel(s) événement(s)")


def cmd_incident(a):
    core.need_root()
    db = connect()
    with db:
        n = db.execute("UPDATE incidents SET status=?, note=CASE WHEN ? != '' THEN ? ELSE note END, updated=? WHERE id=?",
                       (a.status, a.note, a.note, core.now(), a.id)).rowcount
    if not n:
        raise core.MavosError(f"incident {a.id} inconnu")
    core.audit("incident", id=a.id, status=a.status, note=a.note)
    print(f"Incident {a.id} : {a.status}")


def cmd_ioc(a):
    """Cherche des indicateurs (une IP par ligne, ou CSV/MISP exporté) dans les événements."""
    core.need_root()
    db = connect()
    ips = set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", core.read(os.path.abspath(a.file)) or ""))
    if not ips:
        raise core.MavosError("aucune adresse IP trouvée dans ce fichier")
    hits = [dict(r) for ip in sorted(ips) for r in db.execute(
        "SELECT src_ip, COUNT(*) n, MAX(time) last FROM events WHERE src_ip=? OR dst_ip=? GROUP BY src_ip", (ip, ip))]
    return {"indicators": len(ips), "matches": hits}


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    x = s.add_parser("status", help="synthèse")
    x.add_argument("--hours", type=int, default=24)
    x.set_defaults(func=cmd_status)
    s.add_parser("collect", help="lire les journaux maintenant").set_defaults(func=cmd_collect)
    x = s.add_parser("incident", help="changer le statut d'un incident")
    x.add_argument("id", type=int)
    x.add_argument("status", choices=STATES)
    x.add_argument("--note", default="")
    x.set_defaults(func=cmd_incident)
    x = s.add_parser("ioc", help="confronter une liste d'IP malveillantes aux événements")
    x.add_argument("file")
    x.set_defaults(func=cmd_ioc)
