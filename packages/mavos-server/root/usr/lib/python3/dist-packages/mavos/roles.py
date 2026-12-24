"""Rôles serveur : installe les services choisis et ouvre leurs ports."""
from mavos import core

NAME = "role"
SUMMARY = "Rôles serveur : web, base de données, mail, VPN, DNS, SOC…"
STATE = "/etc/mavos/roles.json"


def roles():
    return core.catalog()["roles"]


def get(name):
    r = roles().get(name)
    if not r:
        raise core.MavosError(f"rôle inconnu : {name}")
    return r


def status():
    pk, on = core.installed_packages(), core.load_json(STATE, [])
    return [{"id": k, "name": r["name"], "enabled": k in on, "installed": all(p in pk for p in r["packages"]),
             "services": {u: core.unit_state(u)["active"] for u in r["services"]} if k in on else {},
             "ports": r["ports"], "summary": r["summary"]} for k, r in roles().items()]


def cmd_list(a):
    a.render = lambda x: core.table([["✔" if r["enabled"] else "", r["id"], r["name"], " ".join(p["port"] + "/" + p["proto"] for p in r["ports"]) or "—",
                                      ", ".join(f"{u}{'' if ok else ' (ARRÊTÉ)'}" for u, ok in r["services"].items()), r["summary"]] for r in x],
                                    ["", "Rôle", "Nom", "Ports", "Services", "Contenu"])
    return status()


def cmd_add(a):
    core.need_root()
    r = get(a.role)
    ports = [] if a.no_firewall else r["ports"]
    print(f"{r['name']} : {', '.join(r['packages'])}\nPorts ouverts : {', '.join(p['port'] + '/' + p['proto'] for p in ports) or 'aucun'}")
    if r.get("note"):
        print("À savoir :", r["note"])
    if not core.confirm("Installer ce rôle ?", a.yes):
        return 1
    core.apt_install(r["packages"], True)
    for u in r["services"]:
        core.run(["systemctl", "enable", "--now", u], timeout=120)
    if ports:
        from mavos import firewall
        c = firewall.load()
        for p in ports:
            rule = {"direction": "in", "action": "accept", "proto": p["proto"], "port": p["port"], "comment": f"role:{a.role}"}
            if a.source:
                rule["net"] = firewall.net(a.source)
            if rule not in c["rules"]:
                c["rules"].append(rule)
        firewall.commit(c, f"role {a.role}")
    core.save_json(STATE, sorted(set(core.load_json(STATE, [])) | {a.role}))
    core.audit("role-add", role=a.role)
    down = [u for u in r["services"] if not core.unit_state(u)["active"]]
    if down:
        print("Services à configurer avant démarrage :", ", ".join(down))
        return 3
    print("Rôle actif.")


def cmd_remove(a):
    core.need_root()
    r = get(a.role)
    if not core.confirm(f"Arrêter {', '.join(r['services']) or r['name']} et refermer ses ports ? (données et paquets conservés)", a.yes):
        return 1
    for u in r["services"]:
        core.run(["systemctl", "disable", "--now", u], timeout=120)
    from mavos import firewall
    c = firewall.load()
    c["rules"] = [x for x in c["rules"] if x.get("comment") != f"role:{a.role}"]
    firewall.commit(c, f"role -{a.role}")
    core.save_json(STATE, [x for x in core.load_json(STATE, []) if x != a.role])
    core.audit("role-remove", role=a.role)
    print("Rôle retiré. Pour supprimer aussi les paquets : sudo apt remove " + " ".join(r["packages"]))


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("list", help="rôles et état des services").set_defaults(func=cmd_list)
    x = s.add_parser("add", help="installer un rôle")
    x.add_argument("role", choices=sorted(roles()) or None)
    x.add_argument("--from", dest="source", help="n'ouvrir les ports qu'à ce réseau")
    x.add_argument("--no-firewall", action="store_true", help="n'ouvrir aucun port")
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_add)
    x = s.add_parser("remove", help="arrêter un rôle")
    x.add_argument("role", choices=sorted(roles()) or None)
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_remove)
