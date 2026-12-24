"""Supervision locale : mesures lues dans /proc et /sys, seuils configurables."""
import glob
import json
import os
import re
import shutil
import time

from mavos import core

NAME = "monitor"
SUMMARY = "Supervision : CPU, mémoire, disques, températures, services, alertes"
CONF = "/etc/mavos/monitoring.json"
SAMPLES = "/var/lib/mavos/state/metrics.jsonl"
ALERTS = "/var/log/mavos/alerts.jsonl"
DEFAULT = {"cpu_percent": 95, "memory_percent": 90, "disk_percent": 90, "temperature_c": 85, "swap_percent": 80}


def cpu_times():
    f = [int(x) for x in (core.read("/proc/stat") or "cpu 0 0 0 0 0").splitlines()[0].split()[1:9]]
    return sum(f), f[3] + (f[4] if len(f) > 4 else 0)


def temperatures():
    out = []
    for f in glob.glob(core.path("/sys/class/hwmon/hwmon*/temp*_input")):
        try:
            v = int(open(f).read()) / 1000
        except (OSError, ValueError):
            continue
        chip = (core.read(os.path.dirname(f) + "/name") or "?").strip()
        label = (core.read(f.replace("_input", "_label")) or os.path.basename(f)[:-6]).strip()
        out.append({"sensor": f"{chip} {label}", "celsius": v})
    return out


def disks():
    seen, out = set(), []
    for line in (core.read("/proc/mounts") or "").splitlines():
        dev, mnt, fs = line.split()[:3]
        if not dev.startswith("/dev/") or dev in seen or fs in ("squashfs", "iso9660") or dev.startswith("/dev/loop"):
            continue
        seen.add(dev)
        try:
            u = shutil.disk_usage(mnt.replace("\\040", " "))
        except OSError:
            continue
        if u.total:
            out.append({"device": dev, "mount": mnt, "fs": fs, "total": u.total, "used": u.used,
                        "percent": round(100 * u.used / (u.used + u.free), 1) if u.used + u.free else 0})
    return out


def smart():
    """Santé SMART ; None si illisible (disque virtuel, droits, outil absent)."""
    out = []
    if not core.is_root() or not core.have("smartctl"):
        return out
    for d in (core.run_json(["smartctl", "--scan", "-j"], {}) or {}).get("devices", []):
        r = core.run(["smartctl", "-H", "-A", "-j", d["name"]])
        try:
            j = json.loads(r.out)
        except ValueError:
            continue
        out.append({"device": d["name"], "healthy": (j.get("smart_status") or {}).get("passed"),
                    "celsius": (j.get("temperature") or {}).get("current")})
    return out


def raid():
    """Miroirs logiciels : disques présents et attendus, d'après /proc/mdstat."""
    out, name = [], None
    for l in (core.read("/proc/mdstat") or "").splitlines():
        m = re.match(r"(md\S+) : active", l)
        name = m[1] if m else name
        m = re.search(r"\[(\d+)/(\d+)\] \[[U_]+\]", l)
        if m and name:
            out.append({"device": name, "expected": int(m[1]), "active": int(m[2])})
    return out


def sample(wait=0.5):
    t0, i0 = cpu_times()
    time.sleep(wait)
    t1, i1 = cpu_times()
    mem = {k: int(v.split()[0]) * 1024 for k, v in (l.split(":", 1) for l in (core.read("/proc/meminfo") or "").splitlines())}
    load = os.getloadavg()
    total, avail = mem.get("MemTotal", 0), mem.get("MemAvailable", 0)
    st, sf = mem.get("SwapTotal", 0), mem.get("SwapFree", 0)
    failed = [l.split()[0] for l in core.run(["systemctl", "--failed", "--no-legend", "--plain"]).out.splitlines() if l.strip()]
    top = [l.split(None, 3) for l in core.run(["ps", "-eo", "pid,pcpu,pmem,comm", "--sort=-pcpu", "--no-headers"]).out.splitlines()[:8]]
    return {"time": core.now(), "host": os.uname().nodename, "kernel": os.uname().release, "cpus": os.cpu_count(),
            "uptime": float((core.read("/proc/uptime") or "0").split()[0]),
            "cpu_percent": round(100 * (1 - (i1 - i0) / (t1 - t0)), 1) if t1 > t0 else None, "load": load,
            "memory": {"total": total, "used": total - avail, "percent": round(100 * (total - avail) / total, 1) if total else None},
            "swap": {"total": st, "used": st - sf, "percent": round(100 * (st - sf) / st, 1) if st else 0},
            "disks": disks(), "temperatures": temperatures(), "smart": smart(), "raid": raid(), "failed_units": failed,
            "top": [{"pid": int(x[0]), "cpu": float(x[1]), "mem": float(x[2]), "name": x[3]} for x in top if len(x) == 4]}


def evaluate(s, limits):
    """Compare une mesure aux seuils ; renvoie la liste des alertes."""
    al = []

    def over(name, value, limit, what):
        if value is not None and value >= limit:
            al.append({"time": s["time"], "metric": name, "value": value, "limit": limit, "message": f"{what} : {value} (seuil {limit})"})
    over("cpu", s["cpu_percent"], limits["cpu_percent"], "CPU %")
    over("memory", s["memory"]["percent"], limits["memory_percent"], "Mémoire %")
    over("swap", s["swap"]["percent"], limits["swap_percent"], "Swap %")
    for d in s["disks"]:
        over("disk:" + d["mount"], d["percent"], limits["disk_percent"], f"Disque {d['mount']} %")
    for t in s["temperatures"]:
        over("temp:" + t["sensor"], t["celsius"], limits["temperature_c"], f"Température {t['sensor']} °C")
    for d in s.get("raid", []):
        if d["active"] < d["expected"]:
            al.append({"time": s["time"], "metric": "raid:" + d["device"], "message": f"RAID dégradé : {d['device']} n'a plus que {d['active']} disque(s) sur {d['expected']}"})
    for d in s["smart"]:
        if d["healthy"] is False:
            al.append({"time": s["time"], "metric": "smart:" + d["device"], "message": f"SMART : panne annoncée sur {d['device']}"})
    for u in s["failed_units"]:
        al.append({"time": s["time"], "metric": "unit:" + u, "message": f"Service en échec : {u}"})
    return al


def limits():
    return {**DEFAULT, **core.load_json(CONF, {})}


def collect():
    """Appelé chaque minute par mavos-collect : historique et nouvelles alertes."""
    s = sample()
    s["alerts"] = evaluate(s, limits())
    prev = core.load_json("/var/lib/mavos/state/monitor.json", {})
    known = {x["metric"] for x in prev.get("alerts", [])}
    for al in s["alerts"]:
        if al["metric"] not in known:
            core.append_jsonl(ALERTS, al)
            core.run(["logger", "-t", "mavos-alert", "-p", "user.warning", "--", al["message"]])
    hist = core.read_jsonl(SAMPLES, 359)
    hist.append({"time": s["time"], "cpu": s["cpu_percent"], "memory": s["memory"]["percent"], "load": s["load"][0]})
    core.write(SAMPLES, "\n".join(json.dumps(h) for h in hist) + "\n", mode=0o640, group="mavos-admin")
    return s


def render(s):
    out = [f"{s['host']} — Linux {s['kernel']} — {s['cpus']} CPU — actif depuis {s['uptime'] / 3600:.1f} h",
           f"CPU {s['cpu_percent']} %   Charge {' '.join(f'{x:.2f}' for x in s['load'])}   "
           f"Mémoire {core.human(s['memory']['used'])}/{core.human(s['memory']['total'])} ({s['memory']['percent']} %)   Swap {s['swap']['percent']} %", "",
           core.table([[d["mount"], d["fs"], core.human(d["used"]), core.human(d["total"]), f"{d['percent']} %"] for d in s["disks"]],
                      ["Montage", "Type", "Utilisé", "Total", "%"])]
    out += [f"Température {t['sensor']} : {t['celsius']:.0f} °C" for t in s["temperatures"]] or ["Températures : aucun capteur exposé"]
    al = evaluate(s, limits())
    out += [""] + ([f"⚠ {x['message']}" for x in al] or ["Aucune alerte."])
    return "\n".join(out)


def cmd_status(a):
    a.render = render
    return sample()


def cmd_alerts(a):
    a.render = lambda x: "\n".join(f"{i['time']}  {i['message']}" for i in x) or "Aucune alerte enregistrée."
    return core.read_jsonl(ALERTS, a.limit)


def cmd_threshold(a):
    if a.metric:
        core.need_root()
        if a.value is None:
            raise core.MavosError("valeur manquante")
        conf = core.load_json(CONF, {})
        conf[a.metric] = a.value
        core.save_json(CONF, conf, backup=True)
        core.audit("threshold", metric=a.metric, value=a.value)
    return limits()


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("status", help="mesures instantanées").set_defaults(func=cmd_status)
    x = s.add_parser("alerts", help="alertes enregistrées")
    x.add_argument("--limit", type=int, default=50)
    x.set_defaults(func=cmd_alerts)
    x = s.add_parser("threshold", help="voir ou modifier les seuils")
    x.add_argument("metric", nargs="?", choices=sorted(DEFAULT))
    x.add_argument("value", nargs="?", type=float)
    x.set_defaults(func=cmd_threshold)
