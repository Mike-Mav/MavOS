"""Modes de sécurité : réglages noyau, SSH et montage automatique."""
import os

from mavos import core

NAME = "profile"
SUMMARY = "Mode de sécurité : standard, hardened, server, lab, admin, forensic"
STATE = "/etc/mavos/profile.json"
SYSCTL = "/etc/sysctl.d/60-mavos-profile.conf"
SSHD = "/etc/ssh/sshd_config.d/50-mavos.conf"
UDEV = "/etc/udev/rules.d/01-mavos-forensic.rules"
BASE = {"kernel.kptr_restrict": 2, "kernel.dmesg_restrict": 1, "kernel.yama.ptrace_scope": 1, "kernel.unprivileged_bpf_disabled": 1,
        "net.core.bpf_jit_harden": 2, "fs.protected_symlinks": 1, "fs.protected_hardlinks": 1, "fs.protected_fifos": 2, "fs.protected_regular": 2,
        "fs.suid_dumpable": 0, "net.ipv4.tcp_syncookies": 1, "net.ipv4.conf.all.rp_filter": 2, "net.ipv4.conf.all.accept_redirects": 0,
        "net.ipv4.conf.default.accept_redirects": 0, "net.ipv6.conf.all.accept_redirects": 0, "net.ipv6.conf.default.accept_redirects": 0,
        "net.ipv4.conf.all.accept_source_route": 0, "net.ipv4.conf.all.send_redirects": 0, "net.ipv4.icmp_echo_ignore_broadcasts": 1}
STRICT = {"kernel.yama.ptrace_scope": 2, "kernel.kexec_load_disabled": 1, "kernel.sysrq": 0, "kernel.perf_event_paranoid": 3,
          "net.ipv4.conf.all.log_martians": 1, "vm.mmap_rnd_bits": 32}
PROFILES = {
    "standard": {"summary": "Poste quotidien : protections actives, aucun usage bloqué", "sysctl": {}, "ssh": {"PasswordAuthentication": None}},
    "hardened": {"summary": "Renforcé : SSH par clé uniquement, débogage limité à root", "sysctl": STRICT, "ssh": {"PasswordAuthentication": "no"}},
    "server": {"summary": "Serveur : renforcé, essais SSH réduits", "sysctl": {**STRICT, "net.ipv4.tcp_max_syn_backlog": 4096},
               "ssh": {"PasswordAuthentication": "no", "MaxAuthTries": "3", "AllowTcpForwarding": "no"}},
    "lab": {"summary": "Laboratoire : débogueurs permis pour l'analyse (gdb, pwndbg)", "sysctl": {"kernel.yama.ptrace_scope": 0, "kernel.kptr_restrict": 1}, "ssh": {}},
    "admin": {"summary": "Administration : standard, tunnels SSH permis", "sysctl": {}, "ssh": {"AllowTcpForwarding": "yes"}},
    "forensic": {"summary": "Investigation : nouveaux disques en lecture seule, aucun montage automatique", "sysctl": {}, "ssh": {}, "readonly_disks": True},
}
SSH_BASE = {"PermitRootLogin": "no", "PermitEmptyPasswords": "no", "X11Forwarding": "no", "LoginGraceTime": "30", "MaxAuthTries": "4"}
UDEV_RULE = ('# Mode forensic MavOS : tout disque branché passe en lecture seule au niveau du noyau\n'
             'ACTION=="add", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", KERNEL!="loop*|dm-*|zram*|ram*|sr*", RUN+="/usr/sbin/blockdev --setro /dev/%k"\n'
             'ACTION=="add", SUBSYSTEM=="block", ENV{DEVTYPE}=="partition", RUN+="/usr/sbin/blockdev --setro /dev/%k"\n'
             'SUBSYSTEM=="block", ENV{UDISKS_AUTO}="0"\n')


def sysctl_text(n):
    v = {**BASE, **PROFILES[n]["sysctl"]}
    # « - » : ignore une clé absente du noyau au lieu d'échouer au démarrage
    return f"# Profil MavOS « {n} » — géré par mavos profile\n" + "".join(f"-{k} = {x}\n" for k, x in sorted(v.items()))


def ssh_text(n):
    v = {**SSH_BASE, **PROFILES[n]["ssh"]}
    return f"# Profil MavOS « {n} » — géré par mavos profile\n" + "".join(f"{k} {x}\n" for k, x in sorted(v.items()) if x is not None)


def has_key():
    """Au moins un compte possède une clé SSH : évite de s'enfermer dehors."""
    for l in (core.read("/etc/passwd") or "").splitlines():
        f = l.split(":")
        if len(f) > 5 and (core.read(f[5] + "/.ssh/authorized_keys") or "").strip():
            return True
    return False


def cmd_set(a):
    core.need_root()
    p = PROFILES[a.name]
    if p["ssh"].get("PasswordAuthentication") == "no" and core.unit_state("ssh.service")["active"] and not has_key() and not a.force:
        raise core.MavosError("aucune clé SSH installée : ce mode vous fermerait l'accès distant.\n"
                              "Ajoutez une clé (mavos users key-add), ou confirmez avec --force")
    if a.name == "forensic" and not core.confirm("Tout disque branché ensuite sera en lecture seule. Continuer ?", a.yes):
        return 1
    core.write(SYSCTL, sysctl_text(a.name), backup=True)
    old = core.read(SSHD)
    core.write(SSHD, ssh_text(a.name), backup=True)
    if core.have("sshd"):
        os.makedirs("/run/sshd", exist_ok=True)
        r = core.run(["sshd", "-t"])
        if not r.ok:
            core.write(SSHD, old or "")
            raise core.MavosError("configuration SSH refusée, ancienne version rétablie : " + r.err.strip())
        core.run(["systemctl", "try-reload-or-restart", "ssh.service"])
    if p.get("readonly_disks"):
        core.write(UDEV, UDEV_RULE)
    elif os.path.exists(core.path(UDEV)):
        os.unlink(core.path(UDEV))
    core.run(["udevadm", "control", "--reload"])
    r = core.run(["sysctl", "-p", core.path(SYSCTL)])
    core.save_json(STATE, {"profile": a.name, "since": core.now()})
    core.audit("profile", name=a.name)
    print(f"Mode « {a.name} » actif : {p['summary']}.")
    if not r.ok:
        print("Réglages refusés par ce noyau :", r.err.strip())


def cmd_list(a):
    cur = core.load_json(STATE, {}).get("profile")
    a.render = lambda x: core.table([["●" if i["active"] else "", i["name"], i["summary"]] for i in x], ["", "Mode", "Effet"])
    return [{"name": k, "active": k == cur, "summary": v["summary"]} for k, v in PROFILES.items()]


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("list", help="modes disponibles").set_defaults(func=cmd_list)
    x = s.add_parser("set", help="changer de mode")
    x.add_argument("name", choices=sorted(PROFILES))
    x.add_argument("--force", action="store_true")
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_set)
