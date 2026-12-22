"""Logiciels : catalogue par catégorie, dépôts et signatures. Installe via APT."""
import glob
import os
import re

from mavos import core

NAME = "software"
SUMMARY = "Logiciels : catalogue, installation, dépôts, signatures"


def state(tools, pk=None):
    pk = core.installed_packages() if pk is None else pk
    out = []
    for t in tools:
        names = t.get("packages", [])
        ok = all(p in pk for p in names) if names else any(core.have(c) for c in t.get("commands", []))
        out.append({**t, "installed": ok, "version": pk.get(names[0]) if names and ok else None})
    return out


def find(name):
    for t in core.catalog()["tools"]:
        if t["id"] == name.lower():
            return t
    raise core.MavosError(f"« {name} » n'est pas au catalogue : mavos software list")


def install(ids, yes=False, remove=False):
    pkgs = []
    for i in ids:
        t = find(i)
        if t["source"] != "debian":
            raise core.MavosError(f"{t['name']} n'est pas dans Debian ({t['licence']}). Installation par l'éditeur : {t['url']}\n{t.get('note', '')}")
        pkgs += t["packages"]
    core.apt_install(pkgs, yes, remove)


def repos():
    """Dépôts configurés ; signale ceux dont la signature n'est pas vérifiée."""
    out = []
    for f in ["/etc/apt/sources.list"] + sorted(glob.glob(core.path("/etc/apt/sources.list.d/*"))):
        txt = core.read(f) if f == "/etc/apt/sources.list" else open(f, errors="replace").read()
        if not txt:
            continue
        if f.endswith(".sources"):
            for block in re.split(r"\n\s*\n", txt):
                d = {m[1].lower(): m[2].strip() for m in re.finditer(r"^([A-Za-z-]+):[ \t]*(.*)$", block, re.M)}
                if "uris" in d and d.get("enabled", "yes").lower() != "no":
                    out.append({"file": f, "uri": d["uris"], "suite": d.get("suites"), "signed_by": d.get("signed-by"),
                                "verified": d.get("trusted", "no").lower() != "yes"})
        elif f.endswith(".list"):
            for m in re.finditer(r"^\s*deb\s+(?:\[([^\]]*)\]\s+)?(\S+)\s+(\S+)", txt, re.M):
                s = re.search(r"signed-by=(\S+)", m[1] or "")
                out.append({"file": f, "uri": m[2], "suite": m[3], "signed_by": s[1] if s else None, "verified": "trusted=yes" not in (m[1] or "")})
    return out


def cmd_list(a):
    t = [x for x in state(core.catalog()["tools"]) if (not a.category or x["category"] == a.category) and (not a.installed or x["installed"])]
    a.render = lambda x: core.table([["✔" if i["installed"] else "", i["id"], i["category"], i["source"], i["licence"], i["summary"]] for i in x],
                                    ["", "Nom", "Catégorie", "Source", "Licence", "Description"])
    return t


def cmd_search(a):
    r = core.run(["apt-cache", "search", "--", *a.words], timeout=60)
    print(r.out.strip() or "Aucun résultat.")


def cmd_install(a):
    install(a.name, a.yes)


def cmd_remove(a):
    install(a.name, a.yes, remove=True)


def cmd_deb(a):
    """Paquet .deb local : montre son contenu avant d'agir, APT gère les dépendances."""
    core.need_root()
    f = os.path.abspath(a.file)
    r = core.run(["dpkg-deb", "-f", f, "Package", "Version", "Maintainer", "Depends"], check=True)
    print(r.out + "\nUn .deb isolé n'est pas signé : vérifiez sa provenance et son SHA-256.")
    if core.confirm("Installer ?", a.yes):
        return core.interactive(["apt-get", "install", "--", f])


def cmd_history(a):
    print((core.read("/var/log/apt/history.log") or "Historique APT vide.").strip())


def cmd_repos(a):
    a.render = lambda x: core.table([["✔" if i["verified"] else "✘ NON VÉRIFIÉ", i["uri"], i["suite"], i["signed_by"] or "trousseau système"] for i in x],
                                    ["Signature", "Dépôt", "Suite", "Clé"])
    return repos()


def cats():
    return sorted({t["category"] for t in core.catalog()["tools"]})


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    x = s.add_parser("list", help="catalogue MavOS")
    x.add_argument("category", nargs="?", choices=cats() or None)
    x.add_argument("--installed", action="store_true")
    x.set_defaults(func=cmd_list)
    x = s.add_parser("search", help="chercher dans les dépôts")
    x.add_argument("words", nargs="+")
    x.set_defaults(func=cmd_search)
    for n, f, h in (("install", cmd_install, "installer"), ("remove", cmd_remove, "désinstaller")):
        x = s.add_parser(n, help=h)
        x.add_argument("name", nargs="+")
        x.add_argument("--yes", action="store_true")
        x.set_defaults(func=f)
    x = s.add_parser("deb", help="installer un fichier .deb")
    x.add_argument("file")
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_deb)
    s.add_parser("history", help="historique APT").set_defaults(func=cmd_history)
    s.add_parser("repos", help="dépôts et signatures").set_defaults(func=cmd_repos)
