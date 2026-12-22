"""Réseau : état réel des interfaces et configuration via NetworkManager."""
import ipaddress
import re
import time

from mavos import core

NAME = "network"
SUMMARY = "Réseau : interfaces, adresses, VLAN, ponts, VPN, diagnostic"


def counters():
    out = {}
    for line in (core.read("/proc/net/dev") or "").splitlines()[2:]:
        name, _, rest = line.partition(":")
        f = rest.split()
        out[name.strip()] = {"rx": int(f[0]), "tx": int(f[8]), "rx_err": int(f[2]), "tx_err": int(f[10])}
    return out


def dns():
    servers = re.findall(r"^nameserver\s+(\S+)", core.read("/etc/resolv.conf") or "", re.M)
    if servers == ["127.0.0.53"]:
        servers = re.findall(r"^nameserver\s+(\S+)", core.read("/run/systemd/resolve/resolv.conf") or "", re.M) or servers
    return servers


def status(sample=1.0):
    a = counters()
    t = time.monotonic()
    time.sleep(sample)
    b = counters()
    dt = max(time.monotonic() - t, 0.001)
    ifs = []
    for l in core.run_json(["ip", "-j", "-d", "addr"], []) or []:
        n = l.get("ifname")
        c = b.get(n, {})
        info = l.get("linkinfo", {})
        ifs.append({"name": n, "state": l.get("operstate"), "mac": l.get("address"), "mtu": l.get("mtu"),
                    "kind": info.get("info_kind", "physical" if l.get("link_type") == "ether" else l.get("link_type")),
                    "vlan": (info.get("info_data") or {}).get("id") if info.get("info_kind") == "vlan" else None,
                    "addresses": [f"{x['local']}/{x['prefixlen']}" for x in l.get("addr_info", []) if "local" in x],
                    "rx_rate": round((c.get("rx", 0) - a.get(n, {}).get("rx", 0)) / dt),
                    "tx_rate": round((c.get("tx", 0) - a.get(n, {}).get("tx", 0)) / dt), **c})
    routes = [{k: r.get(k) for k in ("dst", "gateway", "dev", "metric")}
              for v in ("-4", "-6") for r in (core.run_json(["ip", "-j", v, "route"], []) or [])]
    return {"time": core.now(), "interfaces": ifs, "routes": routes, "dns": dns(),
            "gateways": [r["gateway"] for r in routes if r["dst"] == "default" and r["gateway"]],
            "connections": connections()}


def connections():
    listening, active = [], []
    for proto, flag in (("tcp", "-Htan"), ("udp", "-Huan")):
        r = core.run(["ss", flag + ("p" if core.is_root() else "")])
        for line in r.out.splitlines():
            f = line.split(None, 5)
            if len(f) < 5:
                continue
            m = re.search(r'\(\("([^"]+)",pid=(\d+)', f[5]) if len(f) > 5 else None
            item = {"proto": proto, "local": f[3], "peer": f[4], "state": f[0], "process": m[1] if m else None}
            (listening if f[0] in ("LISTEN", "UNCONN") else active).append(item)
    return {"listening": listening, "active": active[:200], "active_total": len(active)}


def render(s):
    out = [core.table([[i["name"], i["state"], i["kind"], i["vlan"], ", ".join(i["addresses"]) or "—",
                        core.human(i["rx_rate"]) + "/s", core.human(i["tx_rate"]) + "/s"] for i in s["interfaces"]],
                      ["Interface", "État", "Type", "VLAN", "Adresses", "Entrant", "Sortant"]), "",
           f"Passerelle : {', '.join(s['gateways']) or '—'}   DNS : {', '.join(s['dns']) or '—'}",
           f"Connexions actives : {s['connections']['active_total']}", "",
           core.table([[c["proto"], c["local"], c["process"]] for c in s["connections"]["listening"]], ["Proto", "Écoute", "Processus"])]
    return "\n".join(out)


def cmd_status(a):
    a.render = render
    return status()


def cmd_ping(a):
    """Latence et pertes vers la passerelle, le DNS et une cible."""
    st = status(0)
    targets = [a.target] if a.target else list(dict.fromkeys(st["gateways"] + st["dns"]))
    if not targets:
        raise core.MavosError("aucune passerelle ni DNS à tester ; précisez une cible")
    res = []
    for t in targets:
        if t.startswith("-"):
            raise core.MavosError("cible invalide")
        r = core.run(["ping", "-c", str(a.count), "-i", "0.3", "-W", "2", t], timeout=60 + a.count)
        loss = re.search(r"([\d.]+)% packet loss", r.out)
        rtt = re.search(r"= [\d.]+/([\d.]+)/", r.out)
        res.append({"target": t, "loss_percent": float(loss[1]) if loss else None, "latency_ms": float(rtt[1]) if rtt else None,
                    "error": None if loss else (r.err.strip() or "pas de réponse")})
    a.render = lambda x: core.table([[i["target"], i["loss_percent"], i["latency_ms"], i["error"]] for i in x],
                                    ["Cible", "Pertes %", "Latence ms", "Erreur"])
    return res


DIAG = {"trace": ["mtr", "-rwc", "5"], "route": ["traceroute"], "dig": ["dig"], "nslookup": ["nslookup"],
        "bandwidth": ["iperf3", "-c"], "capture": ["tcpdump", "-nni"]}


def cmd_diag(a):
    if a.target.startswith("-"):
        raise core.MavosError("cible invalide")
    return core.interactive(DIAG[a.tool] + [a.target])


def nm(*args):
    core.need_root()
    r = core.run(["nmcli", *args], timeout=60, check=True)
    core.audit("network", nmcli=list(args))
    print(r.out.strip())


def con_for(dev):
    r = core.run(["nmcli", "-g", "GENERAL.CONNECTION", "device", "show", dev])
    name = r.out.strip()
    if r.ok and name and name != "--":
        return name
    nm("connection", "add", "type", "ethernet", "ifname", dev, "con-name", f"mavos-{dev}")
    return f"mavos-{dev}"


def cmd_dhcp(a):
    c = con_for(a.iface)
    nm("connection", "modify", c, "ipv4.method", "auto", "ipv4.addresses", "", "ipv4.gateway", "", "ipv4.dns", "",
       "ipv6.method", "auto")
    nm("connection", "up", c)


def cmd_static(a):
    ip = ipaddress.ip_interface(a.address)
    v = f"ipv{ip.version}"
    c = con_for(a.iface)
    args = [f"{v}.method", "manual", f"{v}.addresses", str(ip)]
    if a.gateway:
        args += [f"{v}.gateway", str(ipaddress.ip_address(a.gateway))]
    if a.dns:
        args += [f"{v}.dns", ",".join(str(ipaddress.ip_address(d)) for d in a.dns.split(","))]
    # ordre imposé par nmcli : l'adresse avant la méthode manuelle
    nm("connection", "modify", c, *args[2:4], *args[0:2], *args[4:])
    nm("connection", "up", c)


def cmd_vlan(a):
    name = f"{a.iface}.{a.id}"
    nm("connection", "add", "type", "vlan", "con-name", f"vlan-{name}", "ifname", name, "dev", a.iface, "id", str(a.id))


def cmd_bridge(a):
    nm("connection", "add", "type", "bridge", "con-name", a.name, "ifname", a.name, "stp", "yes")
    for i in a.port or []:
        nm("connection", "add", "type", "ethernet", "con-name", f"{a.name}-{i}", "ifname", i, "master", a.name)


def cmd_vpn(a):
    nm("connection", "import", "type", a.type, "file", a.file)


def cmd_wifi(a):
    if a.ssid:
        core.need_root()
        return core.interactive(["nmcli", "--ask", "device", "wifi", "connect", a.ssid])
    return core.interactive(["nmcli", "device", "wifi", "list"])


def cmd_route(a):
    dst = ipaddress.ip_network(a.dst)
    gw = ipaddress.ip_address(a.gateway)
    c = con_for(a.iface)
    nm("connection", "modify", c, f"{'+' if a.op == 'add' else '-'}ipv{dst.version}.routes", f"{dst} {gw}")
    nm("connection", "up", c)


def cmd_routing(a):
    core.need_root()
    f = "/etc/sysctl.d/70-mavos-routing.conf"
    v = 1 if a.state == "on" else 0
    core.write(f, f"net.ipv4.ip_forward = {v}\nnet.ipv6.conf.all.forwarding = {v}\n", backup=True)
    core.run(["sysctl", "-p", f], check=True)
    core.audit("routing", state=a.state)
    print(f"Routage IP : {a.state}")


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("status", help="interfaces, routes, DNS, débits, connexions").set_defaults(func=cmd_status)
    x = s.add_parser("ping", help="latence et pertes")
    x.add_argument("target", nargs="?")
    x.add_argument("-c", "--count", type=int, default=5)
    x.set_defaults(func=cmd_ping)
    x = s.add_parser("diag", help="lancer un outil de diagnostic")
    x.add_argument("tool", choices=sorted(DIAG))
    x.add_argument("target")
    x.set_defaults(func=cmd_diag)
    x = s.add_parser("dhcp", help="configuration automatique")
    x.add_argument("iface")
    x.set_defaults(func=cmd_dhcp)
    x = s.add_parser("static", help="adresse fixe IPv4 ou IPv6")
    x.add_argument("iface")
    x.add_argument("address", help="192.0.2.10/24")
    x.add_argument("--gateway")
    x.add_argument("--dns", help="séparés par des virgules")
    x.set_defaults(func=cmd_static)
    x = s.add_parser("vlan", help="créer un VLAN")
    x.add_argument("iface")
    x.add_argument("id", type=int, choices=range(1, 4095), metavar="ID")
    x.set_defaults(func=cmd_vlan)
    x = s.add_parser("bridge", help="créer un pont")
    x.add_argument("name")
    x.add_argument("--port", action="append")
    x.set_defaults(func=cmd_bridge)
    x = s.add_parser("vpn", help="importer un VPN")
    x.add_argument("type", choices=["wireguard", "openvpn"])
    x.add_argument("file")
    x.set_defaults(func=cmd_vpn)
    x = s.add_parser("wifi", help="lister ou rejoindre un Wi-Fi")
    x.add_argument("ssid", nargs="?")
    x.set_defaults(func=cmd_wifi)
    x = s.add_parser("route", help="route statique")
    x.add_argument("op", choices=["add", "del"])
    x.add_argument("dst")
    x.add_argument("gateway")
    x.add_argument("iface")
    x.set_defaults(func=cmd_route)
    x = s.add_parser("routing", help="activer le routage IP")
    x.add_argument("state", choices=["on", "off"])
    x.set_defaults(func=cmd_routing)
