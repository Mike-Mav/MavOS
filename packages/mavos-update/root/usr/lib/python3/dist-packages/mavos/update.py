"""Mises à jour : APT fait le travail, MavOS ajoute sauvegarde, historique et retour arrière."""
import os
import re

from mavos import core

NAME = "update"
SUMMARY = "Mises à jour : sécurité prioritaire, sauvegarde préalable, historique, retour arrière"
HISTORY = "/var/lib/mavos/update-history.jsonl"
LINE = re.compile(r"^Inst (\S+) (?:\[([^\]]+)\] )?\((\S+) (.*?)\)")


def parse(sim):
    """Analyse « apt-get -s » : paquets, versions et origine sécurité."""
    out = []
    for l in sim.splitlines():
        m = LINE.match(l)
        if m:
            out.append({"package": m[1], "old": m[2], "new": m[3], "security": "Security" in m[4],
                        "kernel": m[1].startswith("linux-image"), "tool": m[1] in TOOLS()})
    return out


_tools = None


def TOOLS():
    global _tools
    if _tools is None:
        _tools = {p for t in core.catalog()["tools"] for p in t.get("packages", [])}
    return _tools


def pending():
    r = core.run(["apt-get", "-s", "-o", "Debug::NoLocking=1", "dist-upgrade"], timeout=120)
    if not r.ok:
        raise core.MavosError("simulation apt : " + r.err.strip())
    return parse(r.out)


def render(p):
    if not p:
        return "Le système est à jour."
    sec = sum(x["security"] for x in p)
    return core.table([[x["package"], x["old"], x["new"], "sécurité" if x["security"] else "", "noyau" if x["kernel"] else "outil" if x["tool"] else ""]
                       for x in sorted(p, key=lambda x: (not x["security"], x["package"]))],
                      ["Paquet", "Installé", "Disponible", "Priorité", "Type"]) + f"\n\n{len(p)} mise(s) à jour, dont {sec} de sécurité."


def cmd_check(a):
    if core.is_root():
        core.run(["apt-get", "update"], timeout=600, check=True)
    a.render = render
    return pending()


def cmd_apply(a):
    core.need_root()
    core.run(["apt-get", "update"], timeout=600, check=True)
    p = [x for x in pending() if x["security"] or not a.security]
    print(render(p))
    if not p or not core.confirm("Installer ces mises à jour ?", a.yes):
        return 0
    saved = None
    try:
        from mavos import backup
        saved = backup.create(["/etc"], backup.conf()["destination"], label="avant-maj")
        print("Configuration sauvegardée :", saved)
    except ImportError:
        print("mavos-backup absent : pas de sauvegarde préalable.")
    before = core.installed_packages()
    env = ["env", "DEBIAN_FRONTEND=noninteractive"] if a.yes else []
    opts = ["-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold"]
    cmd = ["install", "--only-upgrade", "-y", "--"] + [x["package"] for x in p] if a.security else ["dist-upgrade", "-y"]
    code = core.interactive(env + ["apt-get", *opts, *cmd])
    after = core.installed_packages()
    changes = {k: [before.get(k), after.get(k)] for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)}
    core.append_jsonl(HISTORY, {"id": core.stamp(), "time": core.now(), "code": code, "backup": saved, "changes": changes})
    core.audit("update", packages=len(changes), code=code)
    if code:
        raise core.MavosError(f"apt a échoué (code {code}) ; état enregistré, voir mavos update history")
    print(f"{len(changes)} paquet(s) modifié(s)." + (" Redémarrage nécessaire." if os.path.exists("/run/reboot-required") else ""))


def cmd_history(a):
    a.render = lambda h: core.table([[x["id"], x["code"], len(x["changes"]), ", ".join(list(x["changes"])[:5])] for x in h],
                                    ["Identifiant", "Code", "Paquets", "Aperçu"]) if h else "Aucune mise à jour enregistrée."
    return core.read_jsonl(HISTORY, 50)


def cmd_rollback(a):
    """Réinstalle les versions précédentes, si elles sont encore dans les dépôts ou le cache."""
    core.need_root()
    h = [x for x in core.read_jsonl(HISTORY) if x["id"] == a.id]
    if not h:
        raise core.MavosError("identifiant inconnu : voir mavos update history")
    want, missing = [], []
    for pkg, (old, _) in h[0]["changes"].items():
        if not old:
            continue  # paquet ajouté par la mise à jour : laissé en place
        ok = core.run(["apt-cache", "show", f"{pkg}={old}"]).ok
        cached = core.run(["sh", "-c", 'ls /var/cache/apt/archives/"$1"_*.deb 2>/dev/null', "_", pkg]).out
        cached = [c for c in cached.splitlines() if core.run(["dpkg-deb", "-f", c, "Version"]).out.strip() == old]
        want.append(f"{pkg}={old}" if ok else cached[0]) if ok or cached else missing.append(f"{pkg}={old}")
    if missing:
        raise core.MavosError("versions introuvables, retour impossible sans elles : " + ", ".join(missing))
    if not want:
        raise core.MavosError("rien à rétablir")
    print("\n".join(want))
    if core.confirm("Rétablir ces versions (les failles corrigées reviennent) ?", a.yes):
        code = core.interactive(["apt-get", "install", "--allow-downgrades", *(["-y"] if a.yes else []), "--", *want])
        core.audit("rollback", id=a.id, code=code)
        return code


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("check", help="mises à jour disponibles").set_defaults(func=cmd_check)
    x = s.add_parser("apply", help="installer les mises à jour")
    x.add_argument("--security", action="store_true", help="correctifs de sécurité uniquement")
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_apply)
    s.add_parser("history", help="historique").set_defaults(func=cmd_history)
    x = s.add_parser("rollback", help="revenir aux versions précédentes")
    x.add_argument("id")
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_rollback)
