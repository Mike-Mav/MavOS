"""Virtualisation : machines libvirt/KVM, laboratoires isolés, conteneurs Podman."""
import os
import re

from mavos import core

NAME = "virt"
SUMMARY = "Virtualisation : machines KVM, snapshots, laboratoires isolés, conteneurs"
VIRSH = ["virsh", "-c", "qemu:///system"]


def name(v):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}", v):
        raise core.MavosError(f"nom invalide : {v}")
    return v


def virsh(*args, check=True, stdin=None):
    return core.run(VIRSH + list(args), timeout=120, check=check, stdin=stdin)


def status():
    vms = []
    if core.have("virsh"):
        for n in virsh("list", "--all", "--name").out.split("\n"):
            if n.strip():
                d = dict((x.split(":", 1) + [""])[:2] for x in virsh("dominfo", n).out.splitlines() if ":" in x)
                vms.append({"name": n, "state": d.get("State", "").strip(), "cpus": d.get("CPU(s)", "").strip(), "memory": d.get("Max memory", "").strip()})
    cts = core.run_json(["podman", "ps", "-a", "--format", "json"], []) or []
    return {"kvm": os.path.exists("/dev/kvm"), "vms": vms, "containers": [{"name": c["Names"][0], "image": c.get("Image"), "state": c.get("State")} for c in cts]}


def render(s):
    out = [f"KVM : {'disponible' if s['kvm'] else 'absent (machines lentes, activez VT-x/AMD-V)'}"]
    out.append(core.table([[v["name"], v["state"], v["cpus"], v["memory"]] for v in s["vms"]], ["Machine", "État", "CPU", "Mémoire"]) if s["vms"] else "Aucune machine virtuelle.")
    if s["containers"]:
        out.append(core.table([[c["name"], c["state"], c["image"]] for c in s["containers"]], ["Conteneur", "État", "Image"]))
    return "\n\n".join(out)


def cmd_status(a):
    a.render = render
    return status()


def cmd_create(a):
    if a.iso and not os.path.isfile(a.iso):
        raise core.MavosError(f"ISO introuvable : {a.iso}")
    cmd = ["virt-install", "--connect", "qemu:///system", "--name", name(a.name), "--vcpus", str(a.cpus), "--memory", str(a.memory),
           "--disk", f"size={a.disk}", "--network", f"network={name(a.network)}", "--osinfo", "detect=on,require=off", "--noautoconsole"]
    cmd += ["--cdrom", os.path.abspath(a.iso)] if a.iso else ["--import"]
    return core.interactive(cmd + (["--boot", "uefi"] if a.uefi else []))


def lab_xml(n, subnet):
    """Réseau sans élément <forward> : les machines se voient entre elles, rien d'autre."""
    return (f"<network><name>{name(n)}</name><bridge stp='on' delay='0'/><ip address='10.66.{subnet}.1' netmask='255.255.255.0'>"
            f"<dhcp><range start='10.66.{subnet}.10' end='10.66.{subnet}.250'/></dhcp></ip></network>")


def cmd_lab(a):
    if a.op == "create":
        virsh("net-define", "/dev/stdin", stdin=lab_xml(a.name, a.subnet))
        virsh("net-start", a.name)
        virsh("net-autostart", a.name)
        print(f"Laboratoire {a.name} : 10.66.{a.subnet}.0/24, sans accès Internet ni au réseau local.\nmavos virt create VM --network {a.name} --iso …")
    else:
        virsh("net-destroy", name(a.name), check=False)
        virsh("net-undefine", name(a.name))


def cmd_power(a):
    n = name(a.name)
    if a.act == "destroy" and not core.confirm(f"Couper {n} sans arrêt propre ?", a.yes):
        return 1
    print(virsh(a.act, n).out.strip())


def cmd_console(a):
    return core.interactive(VIRSH + ["console", name(a.name)])


def cmd_snapshot(a):
    n = name(a.name)
    if a.op == "list":
        print(virsh("snapshot-list", n).out)
        return
    if not a.snap:
        raise core.MavosError("nom de snapshot requis")
    if a.op == "revert" and not core.confirm("L'état actuel de la machine sera perdu. Continuer ?", a.yes):
        return 1
    v = {"create": ("snapshot-create-as", n, name(a.snap)), "revert": ("snapshot-revert", n, name(a.snap)), "delete": ("snapshot-delete", n, name(a.snap))}[a.op]
    print(virsh(*v).out.strip())


def cmd_clone(a):
    return core.interactive(["virt-clone", "--connect", "qemu:///system", "--original", name(a.name), "--name", name(a.new), "--auto-clone"])


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("status", help="machines et conteneurs").set_defaults(func=cmd_status)
    x = s.add_parser("create", help="créer une machine")
    x.add_argument("name")
    x.add_argument("--iso")
    x.add_argument("--cpus", type=int, default=2)
    x.add_argument("--memory", type=int, default=2048, help="Mio")
    x.add_argument("--disk", type=int, default=20, help="Gio")
    x.add_argument("--network", default="default")
    x.add_argument("--uefi", action="store_true")
    x.set_defaults(func=cmd_create)
    x = s.add_parser("lab", help="réseau de laboratoire isolé")
    x.add_argument("op", choices=["create", "delete"])
    x.add_argument("name")
    x.add_argument("--subnet", type=int, default=1, choices=range(1, 255), metavar="N")
    x.set_defaults(func=cmd_lab)
    for n, act, h in (("start", "start", "démarrer"), ("stop", "shutdown", "arrêter"), ("reboot", "reboot", "redémarrer"), ("kill", "destroy", "couper")):
        x = s.add_parser(n, help=h)
        x.add_argument("name")
        x.add_argument("--yes", action="store_true")
        x.set_defaults(func=cmd_power, act=act)
    x = s.add_parser("console", help="console série")
    x.add_argument("name")
    x.set_defaults(func=cmd_console)
    x = s.add_parser("snapshot", help="snapshots")
    x.add_argument("op", choices=["list", "create", "revert", "delete"])
    x.add_argument("name")
    x.add_argument("snap", nargs="?")
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_snapshot)
    x = s.add_parser("clone", help="cloner")
    x.add_argument("name")
    x.add_argument("new")
    x.set_defaults(func=cmd_clone)
