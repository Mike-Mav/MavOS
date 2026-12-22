"""Socle commun : exécution de commandes, fichiers, journalisation, confirmation.

Conventions
-----------
* Aucune commande ne passe par un shell : toujours une liste d'arguments.
* Tout fichier de configuration est sauvegardé avant d'être modifié.
* MAVOS_ROOT permet de rediriger tous les chemins vers une racine de test.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile

SEVERITIES = ("critical", "high", "medium", "low")


class MavosError(Exception):
    """Erreur attendue, affichée sans trace d'exécution."""


def path(p):
    """Chemin absolu, relatif à MAVOS_ROOT si défini (tests)."""
    root = os.environ.get("MAVOS_ROOT", "")
    return os.path.join(root, p.lstrip("/")) if root else p


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def have(cmd):
    return shutil.which(cmd) is not None


class Result:
    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out, err

    @property
    def ok(self):
        return self.code == 0


def run(cmd, timeout=30, stdin=None, check=False, env=None):
    """Exécute cmd et capture sa sortie. code=127 si la commande est absente."""
    full_env = dict(os.environ, LC_ALL="C.UTF-8", **(env or {}))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                           timeout=timeout, input=stdin, env=full_env)
        res = Result(r.returncode, r.stdout, r.stderr)
    except FileNotFoundError:
        res = Result(127, "", f"commande absente : {cmd[0]}")
    except subprocess.TimeoutExpired:
        res = Result(124, "", f"délai dépassé ({timeout}s) : {cmd[0]}")
    if check and not res.ok:
        raise MavosError(f"{' '.join(cmd)} a échoué ({res.code}) : {res.err.strip() or res.out.strip()}")
    return res


def run_json(cmd, default=None, timeout=30):
    r = run(cmd, timeout=timeout)
    if not r.ok or not r.out.strip():
        return default
    try:
        return json.loads(r.out)
    except ValueError:
        return default


def interactive(cmd):
    """Exécute cmd attaché au terminal de l'utilisateur."""
    try:
        return subprocess.call(cmd)
    except FileNotFoundError:
        raise MavosError(f"commande absente : {cmd[0]}")


def read(p, default=None):
    try:
        with open(path(p), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return default


def write(p, text, mode=0o644, backup=False, group=None):
    """Écriture atomique ; conserve une copie datée si backup=True."""
    dst = path(p)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if backup and os.path.exists(dst):
        save = path("/var/lib/mavos/saved-configs/" + p.strip("/").replace("/", "_") + "." + stamp())
        os.makedirs(os.path.dirname(save), mode=0o700, exist_ok=True)
        shutil.copy2(dst, save)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dst))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        if group:
            try:
                shutil.chown(tmp, group=group)
            except (LookupError, PermissionError):
                os.chmod(tmp, 0o600)
        os.replace(tmp, dst)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load_json(p, default):
    text = read(p)
    if text is None:
        return default
    try:
        return json.loads(text)
    except ValueError as e:
        raise MavosError(f"{p} : JSON invalide ({e})")


def save_json(p, data, **kw):
    write(p, json.dumps(data, indent=2, ensure_ascii=False) + "\n", **kw)


def append_jsonl(p, entry, mode=0o640):
    dst = path(p)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_APPEND, mode)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_jsonl(p, limit=None):
    lines = (read(p) or "").splitlines()
    if limit:
        lines = lines[-limit:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def audit(action, **details):
    """Trace une action d'administration (qui, quoi, quand)."""
    append_jsonl("/var/log/mavos/actions.jsonl", {
        "time": now(), "user": os.environ.get("SUDO_USER") or os.environ.get("USER") or str(os.getuid()),
        "action": action, **details})


def is_root():
    return os.geteuid() == 0


def need_root():
    if not is_root() and not os.environ.get("MAVOS_ROOT"):
        raise MavosError("droits administrateur requis : relancez avec sudo")


def confirm(question, assume_yes=False, word=None):
    """Demande une confirmation. word impose de retaper un mot précis."""
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        raise MavosError("confirmation requise : terminal interactif ou option --yes")
    if word:
        return input(f"{question}\nTapez « {word} » pour confirmer : ").strip() == word
    return input(f"{question} [o/N] ").strip().lower() in ("o", "oui", "y", "yes")


def installed_packages():
    r = run(["dpkg-query", "-W", "-f=${Package}\t${Version}\t${db:Status-Status}\n"])
    pk = {}
    for line in r.out.splitlines():
        f = line.split("\t")
        if len(f) == 3 and f[2] == "installed":
            pk[f[0]] = f[1]
    return pk


def unit_state(unit):
    """{'active','enabled','exists'} pour une unité systemd."""
    r = run(["systemctl", "show", unit, "-p", "ActiveState,UnitFileState,LoadState"])
    d = dict(x.split("=", 1) for x in r.out.splitlines() if "=" in x)
    return {"active": d.get("ActiveState") == "active",
            "enabled": d.get("UnitFileState") in ("enabled", "enabled-runtime", "static", "generated"),
            "exists": d.get("LoadState") == "loaded"}


def apt_install(packages, assume_yes=False, remove=False):
    """Passe par apt : signatures et dépendances restent vérifiées par Debian."""
    need_root()
    cmd = ["apt-get", "remove" if remove else "install"] + (["-y"] if assume_yes else []) + ["--"] + list(packages)
    code = interactive(cmd)
    audit("apt-remove" if remove else "apt-install", packages=list(packages), code=code)
    if code:
        raise MavosError(f"apt-get a échoué (code {code})")


def table(rows, headers):
    rows = [[str("" if c is None else c) for c in r] for r in rows]
    w = [max([len(h)] + [len(r[i]) for r in rows]) for i, h in enumerate(headers)]
    lines = ["  ".join(h.ljust(w[i]) for i, h in enumerate(headers)), "  ".join("─" * x for x in w)]
    lines += ["  ".join(c.ljust(w[i]) for i, c in enumerate(r)).rstrip() for r in rows]
    return "\n".join(lines)


def human(n):
    n = float(n or 0)
    for u in ("o", "Kio", "Mio", "Gio", "Tio"):
        if n < 1024 or u == "Tio":
            return f"{n:.0f} {u}" if u == "o" else f"{n:.1f} {u}"
        n /= 1024


def catalog():
    p = "/usr/share/mavos/catalog.json"
    return load_json(os.environ.get("MAVOS_CATALOG", p), {"tools": [], "roles": {}})
