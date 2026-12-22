"""Security Center : contrôles locaux réels, score, explications et correctifs.

Un contrôle qui ne peut pas s'exécuter est rendu « unknown » : il ne compte
ni comme réussi ni comme échoué, et la couverture affichée baisse d'autant.
"""
import glob
import os
import re
import stat
import time

from mavos import core

NAME = "security"
SUMMARY = "Security Center : audit local, score et recommandations"
PENALTY = {"critical": 25, "high": 12, "medium": 5, "low": 2}
HISTORY = "/var/lib/mavos/security/history.jsonl"
REPORT = "/var/lib/mavos/state/security.json"
CHECKS = []


class Unknown(Exception):
    """Contrôle impossible à réaliser (droits, outil absent)."""


class NotApplicable(Exception):
    """Contrôle sans objet sur cette machine."""


def check(cid, title, severity, why, fix, deep=False):
    def deco(fn):
        CHECKS.append({"id": cid, "title": title, "severity": severity, "why": why, "fix": fix, "deep": deep, "fn": fn})
        return fn
    return deco


def _root():
    if not core.is_root():
        raise Unknown("nécessite sudo")


def _tool(name):
    if not core.have(name):
        raise Unknown(f"{name} n'est pas installé")


# --- Pare-feu et réseau ----------------------------------------------------
@check("fw-input", "Le pare-feu bloque les connexions entrantes par défaut", "high",
       "Sans politique « drop », tout service qui écoute est joignable depuis le réseau.",
       "sudo mavos firewall enable")
def _fw():
    _root()
    _tool("nft")
    data = core.run_json(["nft", "-j", "list", "ruleset"])
    if data is None:
        raise Unknown("lecture nftables impossible")
    chains = [x["chain"] for x in data.get("nftables", []) if "chain" in x]
    drops = [c for c in chains if c.get("hook") == "input" and c.get("policy") == "drop"]
    return bool(drops), f"{len(drops)} chaîne(s) input en politique drop"


@check("net-exposed", "Aucun service sensible n'écoute sur toutes les interfaces", "medium",
       "Bases de données, Redis, API Docker ou Telnet exposés sont des cibles directes.",
       "Restreindre l'écoute à 127.0.0.1 dans la configuration du service concerné")
def _exposed():
    risky = {23: "telnet", 2375: "docker", 3306: "mysql", 5432: "postgresql", 6379: "redis",
             9200: "opensearch", 11211: "memcached", 27017: "mongodb", 11434: "ollama"}
    r = core.run(["ss", "-Htln"])
    if not r.ok:
        raise Unknown(r.err)
    bad = set()
    for line in r.out.splitlines():
        addr, _, port = line.split()[3].rpartition(":")
        if port.isdigit() and int(port) in risky and not (addr.startswith("127.") or addr in ("[::1]", "[::ffff:127.0.0.1]")):
            bad.add(f"{risky[int(port)]} sur {addr}:{port}")
    return not bad, ", ".join(sorted(bad)) or "aucun"


# --- SSH -------------------------------------------------------------------
def _sshd():
    if not core.unit_state("ssh.service")["active"] and not core.unit_state("ssh.socket")["active"]:
        raise NotApplicable("serveur SSH inactif")
    _root()
    r = core.run(["sshd", "-T"])
    if not r.ok:
        raise Unknown(r.err.strip())
    return dict(line.split(None, 1) for line in r.out.splitlines() if " " in line)


@check("ssh-root", "SSH refuse la connexion directe de root par mot de passe", "high",
       "root est le premier compte visé par les attaques automatisées.",
       "PermitRootLogin no dans /etc/ssh/sshd_config.d/, puis sudo systemctl reload ssh")
def _ssh_root():
    v = _sshd().get("permitrootlogin", "?")
    return v != "yes", f"PermitRootLogin {v}"


@check("ssh-password", "SSH n'accepte que les clés", "medium",
       "Un mot de passe peut être deviné par force brute, pas une clé Ed25519.",
       "Installer votre clé (mavos users key-add), puis sudo mavos profile set hardened")
def _ssh_pw():
    v = _sshd().get("passwordauthentication", "?")
    return v == "no", f"PasswordAuthentication {v}"


@check("ssh-bruteforce", "Les échecs SSH répétés sont bannis", "medium",
       "Fail2ban ou CrowdSec coupe une attaque par force brute après quelques essais.",
       "sudo systemctl enable --now fail2ban")
def _f2b():
    _sshd()
    ok = core.unit_state("fail2ban.service")["active"] or core.unit_state("crowdsec.service")["active"]
    return ok, "actif" if ok else "ni fail2ban ni crowdsec actif"


# --- Protections du système --------------------------------------------------
@check("apparmor", "AppArmor est actif", "high",
       "AppArmor confine les services : une faille n'ouvre pas tout le système.",
       "sudo apt install apparmor, puis redémarrer")
def _aa():
    v = core.read("/sys/module/apparmor/parameters/enabled")
    if v is None:
        return False, "module AppArmor absent du noyau"
    return v.strip() == "Y", f"enabled={v.strip()}"


@check("auditd", "Le journal d'audit du noyau est actif", "medium",
       "auditd garde la trace des accès sensibles, utile après un incident.",
       "sudo apt install auditd && sudo systemctl enable --now auditd")
def _auditd():
    ok = core.unit_state("auditd.service")["active"]
    return ok, "actif" if ok else "inactif"


SYSCTL = {"kernel/kptr_restrict": 1, "kernel/dmesg_restrict": 1, "kernel/yama/ptrace_scope": 1,
          "fs/protected_symlinks": 1, "fs/protected_hardlinks": 1, "net/ipv4/tcp_syncookies": 1,
          "net/ipv4/conf/all/accept_redirects": 0, "net/ipv6/conf/all/accept_redirects": 0}


@check("sysctl", "Les réglages de durcissement du noyau sont appliqués", "low",
       "Ces réglages limitent les fuites d'adresses noyau et les détournements de routes.",
       "sudo mavos profile set standard")
def _sysctl():
    bad = []
    for k, want in SYSCTL.items():
        v = core.read("/proc/sys/" + k)
        if v is None:
            continue
        v = int(v)
        if (v < want) if want else (v != 0):
            bad.append(f"{k.replace('/', '.')}={v}")
    return not bad, ", ".join(bad) or "conformes"


@check("secureboot", "Secure Boot est actif", "low",
       "Secure Boot empêche de démarrer un noyau modifié à votre insu.",
       "Activer Secure Boot dans le firmware UEFI (MavOS démarre via shim signé)")
def _sb():
    if not os.path.isdir(core.path("/sys/firmware/efi")):
        raise NotApplicable("démarrage BIOS")
    f = glob.glob(core.path("/sys/firmware/efi/efivars/SecureBoot-*"))
    if not f:
        return False, "variable SecureBoot absente"
    with open(f[0], "rb") as h:
        on = h.read()[-1] == 1
    return on, "actif" if on else "désactivé"


@check("disk-crypt", "Le disque système est chiffré", "medium",
       "Sans chiffrement, un disque volé se lit sur n'importe quelle machine.",
       "Réinstaller avec LUKS2 (option de l'installateur) : le chiffrement ne s'ajoute pas à chaud")
def _crypt():
    if os.path.isdir(core.path("/run/live")):
        raise NotApplicable("système live")
    src = core.run(["findmnt", "-no", "SOURCE", "/"]).out.strip().split("[")[0]
    if not src.startswith("/dev/"):
        raise Unknown(f"racine sur {src or '?'}")
    types = core.run(["lsblk", "-snro", "TYPE", src]).out.split()
    return "crypt" in types, f"{src} : {' > '.join(types)}"


# --- Mises à jour ------------------------------------------------------------
@check("auto-updates", "Les mises à jour de sécurité sont automatiques", "medium",
       "Beaucoup d'intrusions exploitent des failles déjà corrigées.",
       "sudo apt install unattended-upgrades")
def _auto():
    r = core.run(["apt-config", "dump", "APT::Periodic::Unattended-Upgrade"])
    ok = '"1"' in r.out and "unattended-upgrades" in core.installed_packages()
    return ok, r.out.strip() or "non configuré"


@check("pending-security", "Aucune mise à jour de sécurité en attente", "high",
       "Une mise à jour de sécurité en attente correspond à une faille publiée.",
       "sudo mavos update apply --security")
def _pending():
    r = core.run(["apt-get", "-s", "-o", "Debug::NoLocking=1", "upgrade"], timeout=90)
    if not r.ok:
        raise Unknown("simulation apt impossible")
    if not glob.glob(core.path("/var/lib/apt/lists/*Packages*")):
        raise Unknown("listes apt vides : sudo apt update")
    pk = [l.split()[1] for l in r.out.splitlines() if l.startswith("Inst ") and "Security" in l]
    return not pk, f"{len(pk)} en attente" + (": " + ", ".join(pk[:8]) if pk else "")


@check("cve", "Aucune CVE corrigée par Debian ne reste installée", "high",
       "debsecan compare les paquets installés au suivi de sécurité officiel de Debian.",
       "sudo mavos update apply --security", deep=True)
def _cve():
    _tool("debsecan")
    suite = re.search(r"^VERSION_CODENAME=(\S+)", core.read("/etc/os-release") or "", re.M)
    r = core.run(["debsecan", "--suite", suite.group(1) if suite else "trixie", "--only-fixed"], timeout=180)
    if not r.ok:
        raise Unknown("données debsecan inaccessibles (réseau ?)")
    cves = [l for l in r.out.splitlines() if l.startswith(("CVE-", "TEMP-"))]
    return not cves, f"{len(cves)} CVE corrigeable(s)" + (" : " + "; ".join(cves[:6]) if cves else "")


# --- Comptes -----------------------------------------------------------------
@check("uid0", "Seul root possède l'UID 0", "critical",
       "Un second compte UID 0 est un accès root caché, trace classique d'intrusion.",
       "Examiner puis supprimer le compte : sudo userdel NOM")
def _uid0():
    names = [f[0] for f in (l.split(":") for l in (core.read("/etc/passwd") or "").splitlines()) if len(f) > 2 and f[2] == "0"]
    return names == ["root"], ", ".join(names)


@check("empty-password", "Aucun compte n'a de mot de passe vide", "critical",
       "Un mot de passe vide permet d'ouvrir une session sans secret.", "sudo passwd NOM")
def _empty():
    _root()
    s = core.read("/etc/shadow")
    if s is None:
        raise Unknown("/etc/shadow illisible")
    bad = [f[0] for f in (l.split(":") for l in s.splitlines()) if len(f) > 1 and f[1] == ""]
    return not bad, ", ".join(bad) or "aucun"


@check("sudo-nopasswd", "sudo exige toujours un mot de passe", "medium",
       "Avec NOPASSWD, tout programme lancé par ce compte peut devenir root.",
       "sudo visudo : retirer NOPASSWD")
def _nopw():
    _root()
    bad = []
    for f in [core.path("/etc/sudoers")] + glob.glob(core.path("/etc/sudoers.d/*")):
        for line in (open(f, errors="replace") if os.path.isfile(f) else []):
            if "NOPASSWD" in line and not line.lstrip().startswith("#"):
                bad.append(os.path.basename(f))
    if bad and os.path.isdir(core.path("/run/live")):
        raise NotApplicable("système live")
    return not bad, ", ".join(sorted(set(bad))) or "aucun"


# --- Intégrité et comportements -----------------------------------------------
@check("etc-writable", "Aucun fichier de /etc n'est modifiable par tous", "high",
       "N'importe quel compte pourrait modifier la configuration du système.", "sudo chmod o-w FICHIER")
def _etcw():
    bad = []
    for d, _, files in os.walk(core.path("/etc")):
        for f in files:
            p = os.path.join(d, f)
            try:
                m = os.lstat(p).st_mode
            except OSError:
                continue
            if stat.S_ISREG(m) and m & stat.S_IWOTH:
                bad.append(p)
    return not bad, ", ".join(bad[:5]) or "aucun"


@check("proc-suspect", "Aucun processus ne s'exécute depuis un dossier temporaire", "high",
       "Les logiciels malveillants s'exécutent souvent depuis /tmp ou /dev/shm, ou effacent leur binaire.",
       "Examiner : ls -l /proc/PID/exe ; puis isoler la machine si le processus est inconnu")
def _proc():
    _root()
    bad = []
    for p in glob.glob("/proc/[0-9]*/exe"):
        try:
            exe = os.readlink(p)
        except OSError:
            continue
        if exe.startswith(("/tmp/", "/var/tmp/", "/dev/shm/", "/memfd:")):
            bad.append(f"PID {p.split('/')[2]} {exe}")
    return not bad, "; ".join(bad[:5]) or "aucun"


@check("failed-units", "Aucun service système n'est en échec", "low",
       "Un service en échec peut être une protection arrêtée.", "systemctl --failed ; journalctl -u SERVICE")
def _failed():
    r = core.run(["systemctl", "--failed", "--no-legend", "--plain"])
    if not r.ok:
        raise Unknown("systemd inaccessible")
    u = [l.split()[0] for l in r.out.splitlines() if l.strip()]
    return not u, ", ".join(u) or "aucun"


@check("suid", "Les binaires SUID appartiennent tous à un paquet", "high",
       "Un binaire SUID inconnu donne les droits root à qui l'exécute.", "sudo chmod u-s FICHIER après examen", deep=True)
def _suid():
    _root()
    found = []
    for base in ("/usr", "/opt", "/home", "/tmp", "/var"):
        for d, dirs, files in os.walk(core.path(base)):
            dirs[:] = [x for x in dirs if x not in ("containers", "docker", "overlay2")]
            for f in files:
                p = os.path.join(d, f)
                try:
                    m = os.lstat(p).st_mode
                except OSError:
                    continue
                if stat.S_ISREG(m) and m & stat.S_ISUID:
                    found.append(p)
    # /usr fusionné : dpkg peut référencer /bin/x au lieu de /usr/bin/x
    orphan = [p for p in found if not core.run(["dpkg", "-S", p]).ok and not core.run(["dpkg", "-S", p.replace("/usr", "", 1)]).ok]
    return not orphan, f"{len(found)} SUID" + (", inconnus : " + ", ".join(orphan[:5]) if orphan else "")


@check("pkg-integrity", "Les fichiers des paquets n'ont pas été modifiés", "critical",
       "Un binaire différent de celui publié par Debian peut être une porte dérobée.",
       "sudo apt install --reinstall PAQUET ; enquêter si la modification est inexpliquée", deep=True)
def _verify():
    _root()
    r = core.run(["dpkg", "--verify"], timeout=900)
    bad = []
    for l in r.out.splitlines():
        parts = l.split()
        # colonne 3 = « 5 » : somme différente ; « c » : fichier de configuration (normal)
        if len(parts) == 2 and len(parts[0]) > 2 and parts[0][2] == "5":
            bad.append(parts[1])
    return not bad, ", ".join(bad[:8]) or "aucune modification"


@check("aide", "Une base d'intégrité AIDE existe", "low",
       "AIDE détecte les fichiers ajoutés ou modifiés depuis une référence saine.", "sudo aideinit")
def _aide():
    ok = os.path.exists(core.path("/var/lib/aide/aide.db"))
    if not ok and not core.is_root() and os.path.isdir(core.path("/var/lib/aide")):
        raise Unknown("nécessite sudo")
    return ok, "présente" if ok else "absente"


@check("clamav", "Les signatures antivirus ont moins de 7 jours", "low",
       "Des signatures anciennes ne reconnaissent pas les menaces récentes.", "sudo systemctl enable --now clamav-freshclam")
def _clam():
    _tool("clamscan")
    f = [x for x in glob.glob(core.path("/var/lib/clamav/daily.c?d"))]
    if not f:
        return False, "aucune signature"
    age = (time.time() - os.path.getmtime(f[0])) / 86400
    return age < 7, f"{age:.0f} jour(s)"


def audit(deep=False):
    """Exécute les contrôles et renvoie le rapport complet."""
    results = []
    for c in CHECKS:
        if c["deep"] and not deep:
            continue
        item = {k: c[k] for k in ("id", "title", "severity", "why", "fix")}
        try:
            ok, evidence = c["fn"]()
            item.update(status="pass" if ok else "fail", evidence=evidence)
        except NotApplicable as e:
            item.update(status="na", evidence=str(e))
        except Unknown as e:
            item.update(status="unknown", evidence=str(e))
        except Exception as e:  # un contrôle défaillant ne doit pas masquer les autres
            item.update(status="unknown", evidence=f"{type(e).__name__}: {e}")
        results.append(item)
    return summarize(results, deep)


def summarize(results, deep=False):
    fails = [r for r in results if r["status"] == "fail"]
    done = sum(r["status"] in ("pass", "fail") for r in results)
    scope = sum(r["status"] != "na" for r in results)
    counts = {s: sum(f["severity"] == s for f in fails) for s in core.SEVERITIES}
    score = max(0, 100 - sum(PENALTY[f["severity"]] for f in fails)) if done else None
    risk = next((s for s in core.SEVERITIES if counts[s]), "none")
    order = {"fail": 0, "unknown": 1, "pass": 2, "na": 3}
    results = sorted(results, key=lambda r: (order[r["status"]], core.SEVERITIES.index(r["severity"])))
    return {"time": core.now(), "host": os.uname().nodename, "deep": deep, "score": score, "risk": risk,
            "coverage": {"done": done, "total": scope}, "counts": counts, "results": results}


ICON = {"pass": "✔", "fail": "✘", "unknown": "?", "na": "–"}
RISK = {"critical": "CRITIQUE", "high": "ÉLEVÉ", "medium": "MOYEN", "low": "FAIBLE", "none": "AUCUN CONSTAT"}


def render(rep):
    c = rep["counts"]
    out = [f"SECURITY SCORE : {rep['score'] if rep['score'] is not None else '—'}/100   Risque : {RISK[rep['risk']]}",
           f"Contrôles effectués : {rep['coverage']['done']}/{rep['coverage']['total']}   "
           f"Critiques {c['critical']} · Élevées {c['high']} · Moyennes {c['medium']} · Faibles {c['low']}", ""]
    for r in rep["results"]:
        out.append(f" {ICON[r['status']]} [{RISK[r['severity']].lower()}] {r['title']} — {r['evidence']}")
        if r["status"] == "fail":
            out += [f"     Pourquoi : {r['why']}", f"     Corriger : {r['fix']}"]
    if rep["coverage"]["done"] < rep["coverage"]["total"]:
        out += ["", "« ? » : contrôle non réalisé, non compté dans le score."]
    return "\n".join(out)


def cmd_audit(a):
    rep = audit(a.deep)
    if core.is_root() and not a.no_save:
        core.save_json(REPORT, rep, mode=0o640, group="mavos-admin")
        core.append_jsonl(HISTORY, {k: rep[k] for k in ("time", "score", "risk", "counts", "coverage", "deep")} |
                          {"failed": [r["id"] for r in rep["results"] if r["status"] == "fail"]})
    a.render = render
    if a.strict and rep["risk"] in ("critical", "high"):
        print(render(rep))
        return 2
    return rep


def cmd_history(a):
    a.render = lambda h: core.table([[x["time"], x["score"], x["risk"], " ".join(x["failed"])] for x in h],
                                    ["Date (UTC)", "Score", "Risque", "Échecs"]) if h else "Aucun audit enregistré."
    return core.read_jsonl(HISTORY, a.limit)


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    x = s.add_parser("audit", help="lancer l'audit")
    x.add_argument("--deep", action="store_true", help="ajoute CVE, SUID et intégrité des paquets (plusieurs minutes)")
    x.add_argument("--strict", action="store_true", help="code 2 si risque élevé ou critique (CI)")
    x.add_argument("--no-save", action="store_true", help="ne pas enregistrer le rapport")
    x.set_defaults(func=cmd_audit)
    x = s.add_parser("history", help="historique des scores")
    x.add_argument("--limit", type=int, default=20)
    x.set_defaults(func=cmd_history)
