"""Pare-feu nftables. Seule la table « inet mavos » est gérée : celles de
fail2ban, libvirt, podman ou docker ne sont jamais touchées."""
import copy
import glob
import ipaddress
import os
import re
import threading

from mavos import core

NAME = "firewall"
SUMMARY = "Pare-feu nftables : règles, NAT, listes, sauvegardes"
CONF = "/etc/mavos/firewall.json"
RULES = "/etc/mavos/firewall.nft"
BACKUPS = "/var/lib/mavos/firewall-backups"
DEFAULT = {"enabled": True, "input_policy": "drop", "output_policy": "accept", "forward_policy": "drop",
           "log_drops": True, "allow_ping": True,
           "trusted_forward_ifaces": ["virbr*", "podman*", "docker*", "br-*", "incusbr*"],
           "rules": [], "blocked": [], "trusted": [], "forwards": [], "masquerade": []}
IFACE = re.compile(r"^[A-Za-z0-9_.\-]{1,15}\*?$")


def load():
    conf = copy.deepcopy(DEFAULT)
    conf.update(core.load_json(CONF, {}))
    return conf


# --- Validation : rien de non vérifié n'atteint le fichier nft -----------------
def net(v):
    try:
        return str(ipaddress.ip_network(v, strict=False))
    except ValueError:
        raise core.MavosError(f"adresse ou réseau invalide : {v}")


def port(v):
    m = re.fullmatch(r"(\d{1,5})(?:-(\d{1,5}))?", str(v))
    if not m or not all(1 <= int(x) <= 65535 for x in m.groups() if x) or (m[2] and int(m[1]) >= int(m[2])):
        raise core.MavosError(f"port invalide : {v}")
    return str(v)


def iface(v):
    if not IFACE.match(v):
        raise core.MavosError(f"interface invalide : {v}")
    return v


def fam(n):
    return "ip6" if ":" in n else "ip"


def choice(v, allowed):
    if v not in allowed:
        raise core.MavosError(f"valeur invalide : {v} (attendu : {', '.join(allowed)})")
    return v


def rule_text(r):
    parts = []
    out = choice(r.get("direction", "in"), ("in", "out")) == "out"
    if r.get("iface"):
        parts.append(f'{"oifname" if out else "iifname"} "{iface(r["iface"])}"')
    if r.get("net"):
        n = net(r["net"])
        parts.append(f'{fam(n)} {"daddr" if out else "saddr"} {n}')
    proto = choice(r.get("proto", "tcp"), ("tcp", "udp", "icmp", "any"))
    if proto == "icmp":
        parts.append("meta l4proto { icmp, ipv6-icmp }")
    elif proto != "any":
        parts.append(f"{proto} dport {port(r['port'])}" if r.get("port") else f"meta l4proto {proto}")
    if r.get("limit"):
        if not re.fullmatch(r"\d{1,6}/(second|minute|hour)", r["limit"]):
            raise core.MavosError("limite attendue : N/second, N/minute ou N/hour")
        parts.append(f"limit rate {r['limit']}")
    parts.append(f"counter {choice(r.get('action', 'accept'), ('accept', 'drop', 'reject'))}")
    return " ".join(parts)


def render_nft(c):
    """Configuration -> texte nftables. add+delete rend le chargement atomique."""
    L = ["#!/usr/sbin/nft -f", "# Généré par « mavos firewall » : modifier /etc/mavos/firewall.json",
         "add table inet mavos", "delete table inet mavos"]
    if not c["enabled"]:
        return "\n".join(L) + "\n"
    L.append("table inet mavos {")
    for name, key in (("blocked", "blocked"), ("trusted", "trusted")):
        for suffix, typ in (("4", "ipv4_addr"), ("6", "ipv6_addr")):
            el = sorted({net(x) for x in c[key] if (":" in net(x)) == (suffix == "6")})
            L.append(f"  set {name}{suffix} {{ type {typ}; flags interval; auto-merge;" +
                     (f" elements = {{ {', '.join(el)} }};" if el else "") + " }")
    pol = {k: choice(c[k + "_policy"], ("accept", "drop")) for k in ("input", "forward", "output")}
    L += [f"  chain input {{ type filter hook input priority filter; policy {pol['input']};",
          '    iifname "lo" accept',
          "    ip saddr @blocked4 counter drop", "    ip6 saddr @blocked6 counter drop",
          "    ct state invalid counter drop", "    ct state established,related accept",
          "    tcp flags & (fin|syn) == (fin|syn) counter drop",
          "    tcp flags & (fin|syn|rst|psh|ack|urg) == 0x0 counter drop",
          "    ip saddr @trusted4 accept", "    ip6 saddr @trusted6 accept",
          "    icmpv6 type { nd-neighbor-solicit, nd-neighbor-advert, nd-router-advert, nd-router-solicit, packet-too-big, time-exceeded, parameter-problem, destination-unreachable } accept",
          "    icmp type { destination-unreachable, time-exceeded, parameter-problem } accept",
          "    udp sport 67 udp dport 68 accept", "    ip6 daddr fe80::/64 udp dport 546 accept"]
    if c["allow_ping"]:
        L += ["    icmp type echo-request limit rate 10/second accept", "    icmpv6 type echo-request limit rate 10/second accept"]
    L += ["    " + rule_text(r) for r in c["rules"] if r.get("direction", "in") == "in"]
    if c["log_drops"] and pol["input"] == "drop":
        # Annonces mDNS du réseau local : rejetées comme le reste, mais hors du journal où elles masqueraient les vrais rejets
        L += ["    ip daddr 224.0.0.251 udp dport 5353 counter drop", "    ip6 daddr ff02::fb udp dport 5353 counter drop"]
        L.append('    limit rate 20/minute burst 40 packets log prefix "mavos-drop: " level info')
    L += ["    counter", "  }",
          f"  chain forward {{ type filter hook forward priority filter; policy {pol['forward']};",
          "    ip saddr @blocked4 counter drop", "    ip6 saddr @blocked6 counter drop",
          "    ct state invalid counter drop", "    ct state established,related accept", "    ct status dnat accept"]
    for i in c["trusted_forward_ifaces"]:
        L += [f'    iifname "{iface(i)}" accept', f'    oifname "{iface(i)}" accept']
    for m in c["masquerade"]:
        n = net(m["net"])
        L.append(f'    {fam(n)} saddr {n} oifname "{iface(m["iface"])}" accept')
    L += ["  }", f"  chain output {{ type filter hook output priority filter; policy {pol['output']};",
          '    oifname "lo" accept', "    ct state established,related accept"]
    if pol["output"] == "drop":
        L += ["    meta l4proto { icmp, ipv6-icmp } accept", "    udp dport { 53, 67, 123, 547 } accept", "    tcp dport 53 accept"]
    L += ["    " + rule_text(r) for r in c["rules"] if r.get("direction", "in") == "out"] + ["  }"]
    if c["forwards"]:
        L.append("  chain prerouting { type nat hook prerouting priority dstnat; policy accept;")
        for f in c["forwards"]:
            ip = ipaddress.ip_address(f["to"])
            dst = f"[{ip}]" if ip.version == 6 else str(ip)
            L.append(f'    iifname "{iface(f["iface"])}" {choice(f["proto"], ("tcp", "udp"))} dport {port(f["port"])} '
                     f'dnat {"ip6" if ip.version == 6 else "ip"} to {dst}:{port(f["to_port"])}')
        L.append("  }")
    if c["masquerade"]:
        L.append("  chain postrouting { type nat hook postrouting priority srcnat; policy accept;")
        for m in c["masquerade"]:
            n = net(m["net"])
            L.append(f'    {fam(n)} saddr {n} oifname "{iface(m["iface"])}" masquerade')
        L.append("  }")
    return "\n".join(L + ["}"]) + "\n"


def nft_check(text):
    core.run(["nft", "-c", "-f", "-"], stdin=text, check=True)


def do_backup():
    p = f"{BACKUPS}/{core.stamp()}.json"
    core.save_json(p, load(), mode=0o600)
    return p


def commit(conf, reason):
    """Valide, sauvegarde l'ancienne configuration, applique, enregistre."""
    core.need_root()
    text = render_nft(conf)
    nft_check(text)
    saved = do_backup()
    core.run(["nft", "-f", "-"], stdin=text, check=True)
    core.save_json(CONF, conf, mode=0o640)
    core.write(RULES, text, mode=0o640)
    core.audit("firewall", reason=reason, backup=saved)
    return saved


def status():
    c = load()
    st = {"config": c, "active": None, "counters": None}
    if core.is_root() and core.have("nft"):
        data = core.run_json(["nft", "-j", "list", "table", "inet", "mavos"], default={})
        st["active"] = bool(data)
        pk = 0
        for x in data.get("nftables", []):
            for e in x.get("rule", {}).get("expr", []):
                if "drop" in e or "reject" in e:
                    pk += next((y["counter"]["packets"] for y in x["rule"]["expr"] if isinstance(y.get("counter"), dict)), 0)
        st["counters"] = {"blocked_packets": pk}
    return st


def render(st):
    c = st["config"]
    state = {True: "ACTIF", False: "INACTIF", None: "inconnu (sudo requis)"}[st["active"]]
    out = [f"Pare-feu : {state}   entrée={c['input_policy']} transfert={c['forward_policy']} sortie={c['output_policy']}"]
    rows = [[i, r.get("direction", "in"), r.get("action", "accept"), r.get("proto"), r.get("port"), r.get("net") or "*",
             r.get("iface") or "*", r.get("limit"), r.get("comment")] for i, r in enumerate(c["rules"], 1)]
    out.append(core.table(rows, ["#", "Sens", "Action", "Proto", "Port", "Réseau", "Interface", "Limite", "Commentaire"])
               if rows else "Aucune règle : seules les réponses aux connexions sortantes entrent.")
    for label, key in (("Bloqués", "blocked"), ("De confiance", "trusted")):
        if c[key]:
            out.append(f"{label} : {', '.join(c[key])}")
    for i, f in enumerate(c["forwards"], 1):
        out.append(f"Redirection {i} : {f['iface']}:{f['port']}/{f['proto']} → {f['to']}:{f['to_port']}")
    for i, m in enumerate(c["masquerade"], 1):
        out.append(f"NAT {i} : {m['net']} sort par {m['iface']}")
    return "\n".join(out)


def cmd_status(a):
    a.render = render
    return status()


def cmd_show(a):
    print(render_nft(load()), end="")


def cmd_enable(a):
    c = load()
    c["enabled"] = a.on
    if not a.on and not core.confirm("Désactiver le pare-feu MavOS ?", a.yes):
        return 1
    if a.on and a.on_ssh and os.environ.get("SSH_CONNECTION") and not any(r.get("port") == "22" for r in c["rules"]):
        c["rules"].append({"direction": "in", "action": "accept", "proto": "tcp", "port": "22", "comment": "ssh (session en cours)"})
    commit(c, "enable" if a.on else "disable")
    print("Pare-feu activé." if a.on else "Pare-feu désactivé.")


def cmd_rule(a):
    c = load()
    r = {"direction": "out" if a.out else "in", "action": a.action, "proto": a.proto}
    if a.port:
        r["port"] = port(a.port)
    for k in ("iface", "limit", "comment"):
        if getattr(a, k):
            r[k] = getattr(a, k)
    if a.net:
        r["net"] = net(a.net)
    if a.proto in ("tcp", "udp") and not a.port and not a.net and not a.iface:
        raise core.MavosError("précisez au moins un port, un réseau ou une interface")
    rule_text(r)
    if r in c["rules"]:
        print("Règle déjà présente.")
        return 0
    # Un refus doit précéder les autorisations plus larges.
    c["rules"].insert(0 if a.action != "accept" else len(c["rules"]), r)
    apply_guarded(c, f"rule {a.action}", a.confirm)


def apply_guarded(conf, reason, seconds):
    """Avec --confirm N : retour automatique si l'administrateur ne valide pas
    (évite de s'enfermer dehors via SSH)."""
    old = load()
    commit(conf, reason)
    if not seconds:
        print("Appliqué.")
        return
    answered = threading.Event()

    def revert():
        if not answered.wait(seconds):
            commit(old, "retour automatique")
            print("\nPas de confirmation : anciennes règles rétablies.")
            os._exit(3)
    threading.Thread(target=revert, daemon=True).start()
    ans = input(f"Règles appliquées. Tapez « ok » sous {seconds}s pour les garder : ")
    answered.set()
    if ans.strip().lower() != "ok":
        commit(old, "annulé")
        print("Anciennes règles rétablies.")


def cmd_delete(a):
    c = load()
    lst = c[{"rule": "rules", "forward": "forwards", "nat": "masquerade"}[a.kind]]
    if not 1 <= a.index <= len(lst):
        raise core.MavosError("numéro inconnu : voir mavos firewall status")
    gone = lst.pop(a.index - 1)
    commit(c, f"delete {a.kind} {gone}")
    print("Supprimé :", gone)


def cmd_list(a):
    c = load()
    n = net(a.address)
    lst = c[a.key]
    if a.add and n not in lst:
        lst.append(n)
    if not a.add:
        if n not in lst:
            raise core.MavosError(f"{n} n'est pas dans la liste")
        lst.remove(n)
    commit(c, f"{a.key} {'+' if a.add else '-'}{n}")
    print("Appliqué.")


def cmd_forward(a):
    c = load()
    c["forwards"].append({"iface": a.iface, "proto": a.proto, "port": port(a.port), "to": a.to, "to_port": port(a.to_port or a.port)})
    commit(c, "forward")
    print("Appliqué.", note_forwarding())


def cmd_nat(a):
    c = load()
    c["masquerade"].append({"net": net(a.net), "iface": iface(a.iface)})
    commit(c, "nat")
    print("Appliqué.", note_forwarding())


def note_forwarding():
    if (core.read("/proc/sys/net/ipv4/ip_forward") or "0").strip() == "1":
        return ""
    return "Le routage IP est désactivé : sudo mavos network routing on"


def cmd_backup(a):
    core.need_root()
    print(do_backup())


def cmd_backups(a):
    core.need_root()
    for f in sorted(glob.glob(core.path(BACKUPS) + "/*.json")):
        print(f)


def cmd_restore(a):
    conf = copy.deepcopy(DEFAULT)
    conf.update(core.load_json(os.path.abspath(a.file), None) or {})
    apply_guarded(conf, f"restore {a.file}", a.confirm)


def cmd_load(a):
    """Utilisé par mavos-firewall.service au démarrage."""
    core.need_root()
    text = render_nft(load())
    nft_check(text)
    core.run(["nft", "-f", "-"], stdin=text, check=True)
    core.write(RULES, text, mode=0o640)


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("status", help="état et règles").set_defaults(func=cmd_status)
    s.add_parser("show", help="afficher le jeu de règles nftables").set_defaults(func=cmd_show)
    s.add_parser("load", help="charger la configuration (démarrage)").set_defaults(func=cmd_load)
    x = s.add_parser("enable", help="activer")
    x.add_argument("--no-ssh", action="store_false", dest="on_ssh", help="ne pas garder ouverte la session SSH en cours")
    x.set_defaults(func=cmd_enable, on=True, yes=True)
    x = s.add_parser("disable", help="désactiver")
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_enable, on=False, on_ssh=False)
    for name, act, h in (("allow", "accept", "autoriser"), ("deny", "drop", "refuser")):
        x = s.add_parser(name, help=h)
        x.add_argument("port", nargs="?", help="port ou plage (8000-8100)")
        x.add_argument("--proto", default="tcp", choices=["tcp", "udp", "icmp", "any"])
        x.add_argument("--from", "--to", dest="net", help="adresse ou réseau distant")
        x.add_argument("--iface", help="interface, VLAN compris (eth0.20)")
        x.add_argument("--out", action="store_true", help="trafic sortant")
        x.add_argument("--limit", help="ex. 10/minute")
        x.add_argument("--comment")
        x.add_argument("--confirm", type=int, metavar="S", help="retour automatique sans confirmation sous S secondes")
        x.set_defaults(func=cmd_rule, action=act)
    x = s.add_parser("delete", help="supprimer un élément par numéro")
    x.add_argument("kind", choices=["rule", "forward", "nat"])
    x.add_argument("index", type=int)
    x.set_defaults(func=cmd_delete)
    for name, key, add in (("block", "blocked", 1), ("unblock", "blocked", 0), ("trust", "trusted", 1), ("untrust", "trusted", 0)):
        x = s.add_parser(name, help=f"{'ajouter à' if add else 'retirer de'} la liste {'noire' if key == 'blocked' else 'blanche'}")
        x.add_argument("address")
        x.set_defaults(func=cmd_list, key=key, add=bool(add))
    x = s.add_parser("forward", help="rediriger un port")
    x.add_argument("iface")
    x.add_argument("port")
    x.add_argument("to")
    x.add_argument("--to-port")
    x.add_argument("--proto", default="tcp", choices=["tcp", "udp"])
    x.set_defaults(func=cmd_forward)
    x = s.add_parser("nat", help="partager une connexion (masquerade)")
    x.add_argument("net")
    x.add_argument("iface")
    x.set_defaults(func=cmd_nat)
    s.add_parser("backup", help="sauvegarder les règles").set_defaults(func=cmd_backup)
    s.add_parser("backups", help="lister les sauvegardes").set_defaults(func=cmd_backups)
    x = s.add_parser("restore", help="restaurer une sauvegarde")
    x.add_argument("file")
    x.add_argument("--confirm", type=int, metavar="S")
    x.set_defaults(func=cmd_restore)
