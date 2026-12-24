#!/usr/bin/env python3
"""Vérifie que tous les paquets référencés existent dans Debian trixie.
Code 1 si une dépendance, une entrée du catalogue ou d'une édition est introuvable."""
import glob, json, lzma, os, re, sys, urllib.request
R = os.path.abspath(os.path.dirname(__file__) + "/..")
M = os.environ.get("MAVOS_MIRROR", "http://deb.debian.org/debian/")
have = set()
for comp in ("main", "contrib", "non-free-firmware"):
    txt = lzma.decompress(urllib.request.urlopen(f"{M}dists/trixie/{comp}/binary-amd64/Packages.xz").read()).decode()
    have |= set(re.findall(r"^Package: (\S+)", txt, re.M))
    for l in re.findall(r"^Provides: (.*)", txt, re.M):
        have |= {x.split()[0] for x in l.split(", ")}
ours = {os.path.basename(p) for p in glob.glob(R + "/packages/mavos-*")}
bad = []
def need(names, where):
    bad.extend(f"{where} : {n}" for n in names if n not in have | ours)
c = json.load(open(R + "/packages/mavos-core/root/usr/share/mavos/catalog.json"))
for t in c["tools"]: need(t.get("packages", []), "catalogue " + t["id"])
for k, r in c["roles"].items(): need(r["packages"], "rôle " + k)
for f in glob.glob(R + "/packages/*/DEBIAN/control"):
    for l in re.findall(r"^(?:Depends|Recommends|Suggests): (.+)", open(f).read(), re.M):
        need([re.sub(r"\s*\(.*", "", x).strip() for x in l.split(",")], f.split("/")[-3])
for f in glob.glob(R + "/configs/editions/*.list"):
    need([l.strip() for l in open(f) if l.strip() and not l.startswith("#")], os.path.basename(f))
print("\n".join(bad) or "Tous les paquets existent dans trixie.")
sys.exit(bool(bad))
