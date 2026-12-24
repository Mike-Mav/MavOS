"""Installateur MavOS : assistant texte, installation automatisée, finalisation.

Partitionnement (GPT, démarre en UEFI et en BIOS) :
  1 bios_grub 1 Mio | 2 EFI 512 Mio | 3 /boot 1 Gio ext4 | 4 reste
  reste = [RAID 1] > [LUKS2] > [LVM] > racine (ext4, btrfs ou xfs), /home, /var, swap
Avec raid_disk, les deux disques sont identiques et chacun peut démarrer seul.
L'installateur graphique Calamares appelle « finalize » sur sa propre cible.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request

from mavos import core

NAME = "install"
SUMMARY = "Installer MavOS sur un disque (assistant ou automatisé)"
TARGET = "/target"
MIN_DISK = 12 << 30
FS = ("ext4", "btrfs", "xfs")
DEFAULT = {"disk": None, "raid_disk": None, "filesystem": "ext4", "encrypt": False, "passphrase": None, "lvm": False, "separate_home": False, "separate_var": False,
           "swap_mib": 2048, "hostname": "mavos", "username": None, "fullname": "", "password": None, "password_hash": None,
           "locale": "fr_FR.UTF-8", "keymap": "fr", "timezone": "Europe/Paris", "profile": "standard", "ssh": False, "ssh_key": None,
           "roles": [], "extra_packages": [], "serial_console": False, "poweroff": False}
LIVE = ["live-boot", "live-boot-initramfs-tools", "live-boot-doc", "live-config-doc", "live-config", "live-config-systemd", "live-tools", "user-setup", "calamares", "mavos-installer"]


def say(msg):
    print(f"==> {msg}", flush=True)


def sh(*cmd, stdin=None, timeout=3600):
    return core.run(list(cmd), stdin=stdin, timeout=timeout, check=True).out


def chroot(target, *cmd, stdin=None, check=True):
    return core.run(["chroot", target, "/usr/bin/env", "DEBIAN_FRONTEND=noninteractive", "PATH=/usr/sbin:/usr/bin:/sbin:/bin", *cmd],
                    stdin=stdin, timeout=3600, check=check)


def part(disk, n):
    return f"{disk}p{n}" if disk[-1].isdigit() else f"{disk}{n}"


def list_disks():
    """Disques inscriptibles, sauf celui qui porte le système live."""
    live = core.run(["findmnt", "-no", "SOURCE", "/run/live/medium"]).out.strip()
    parent = core.run(["lsblk", "-no", "PKNAME", live]).out.strip() if live.startswith("/dev/") else ""
    out = []
    for d in (core.run_json(["lsblk", "-Jbdo", "PATH,SIZE,MODEL,TYPE,RO,TRAN"], {}) or {}).get("blockdevices", []):
        if d["type"] == "disk" and not d["ro"] and d["path"] not in (live, f"/dev/{parent}") and not re.match(r"/dev/(zram|ram|fd|loop)", d["path"]):
            out.append({"path": d["path"], "size": int(d["size"]), "model": (d.get("model") or "").strip() or d.get("tran") or "disque"})
    return out


def validate(c, disks=None, zoneinfo="/usr/share/zoneinfo"):
    """Refuse une configuration incomplète ou dangereuse AVANT toute écriture."""
    unknown = set(c) - set(DEFAULT)
    if unknown:
        raise core.MavosError("options inconnues : " + ", ".join(sorted(unknown)))
    c = {**DEFAULT, **c}
    err = []
    disks = list_disks() if disks is None else disks
    d = next((x for x in disks if x["path"] == c["disk"]), None)
    if not d:
        err.append(f"disque indisponible : {c['disk']} (possibles : {', '.join(x['path'] for x in disks) or 'aucun'})")
    elif d["size"] < MIN_DISK:
        err.append(f"disque trop petit : {core.human(d['size'])}, minimum {core.human(MIN_DISK)}")
    if c["raid_disk"]:
        m = next((x for x in disks if x["path"] == c["raid_disk"]), None)
        if not m or c["raid_disk"] == c["disk"]:
            err.append(f"second disque RAID indisponible : {c['raid_disk']}")
        elif m["size"] < MIN_DISK:
            err.append(f"second disque trop petit : {core.human(m['size'])}")
    if c["filesystem"] not in FS:
        err.append("système de fichiers : " + ", ".join(FS))
    if c["encrypt"] and len(c["passphrase"] or "") < 12:
        err.append("la phrase de chiffrement doit compter au moins 12 caractères")
    if (c["separate_home"] or c["separate_var"]) and not c["lvm"]:
        err.append("des volumes /home ou /var séparés demandent lvm")
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", c["username"] or "") or c["username"] == "root":
        err.append("nom de compte invalide")
    if c["password_hash"]:
        if not re.fullmatch(r"\$(y|6|5|2b|7)\$[^:\n]+", c["password_hash"]):
            err.append("password_hash invalide")
    elif len(c["password"] or "") < 8 or "\n" in c["password"]:
        err.append("mot de passe : 8 caractères au minimum")
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", c["hostname"] or ""):
        err.append("nom de machine invalide")
    if not re.fullmatch(r"[A-Za-z_]+\.UTF-8", c["locale"]):
        err.append("langue : format fr_FR.UTF-8")
    if not re.fullmatch(r"[a-z]{2,8}", c["keymap"]):
        err.append("clavier invalide")
    if ".." in c["timezone"] or not os.path.isfile(os.path.join(zoneinfo, c["timezone"])):
        err.append("fuseau horaire inconnu")
    if not isinstance(c["swap_mib"], int) or not 0 <= c["swap_mib"] <= 262144:
        err.append("swap_mib : entier de 0 à 262144")
    if re.search(r"[:,\n]", c["fullname"]):
        err.append("nom complet : les caractères « : » et « , » sont interdits")
    from mavos import profile
    if c["profile"] not in profile.PROFILES:
        err.append("mode de sécurité inconnu")
    if profile.PROFILES.get(c["profile"], {}).get("ssh", {}).get("PasswordAuthentication") == "no" and c["ssh"] and not c["ssh_key"]:
        err.append(f"le mode {c['profile']} n'accepte que les clés SSH : fournissez ssh_key")
    if c["ssh_key"] and not re.match(r"(ssh-|ecdsa-|sk-)\S+ [A-Za-z0-9+/=]+( [^\n]*)?$", c["ssh_key"]):
        err.append("ssh_key doit être une clé publique")
    for r in c["roles"]:
        if r not in core.catalog()["roles"]:
            err.append(f"rôle inconnu : {r}")
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", p) for p in c["extra_packages"]):
        err.append("nom de paquet invalide")
    if err:
        raise core.MavosError("configuration refusée :\n  - " + "\n  - ".join(err))
    return c


def uuid(dev):
    return sh("blkid", "-s", "UUID", "-o", "value", dev).strip()


def mkfs(fs, dev, label):
    sh(*{"ext4": ["mkfs.ext4", "-qF", "-L", label], "xfs": ["mkfs.xfs", "-qf", "-L", label], "btrfs": ["mkfs.btrfs", "-qf", "-L", label]}[fs], dev)


def partition(c):
    """Écrit la table et les systèmes de fichiers. Renvoie les montages pour fstab."""
    t = TARGET
    disks = [d for d in (c["disk"], c["raid_disk"]) if d]
    for disk in disks:
        say(f"Partitionnement de {disk}")
        sh("wipefs", "-aq", disk)
        sh("sfdisk", "--wipe", "always", "-q", disk, stdin="label: gpt\n"
           "size=1MiB, type=21686148-6449-6E6F-744E-656564454649\n"
           "size=512MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name=EFI\n"
           "size=1GiB, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name=boot\n"
           "type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name=mavos\n")
        core.run(["udevadm", "settle"])
        for _ in range(50):
            if os.path.exists(part(disk, 4)):
                break
            time.sleep(0.2)
    esp, boot, main = (part(c["disk"], n) for n in (2, 3, 4))
    if c["raid_disk"]:
        say("Miroir RAID 1")
        for md, n in (("/dev/md0", 3), ("/dev/md1", 4)):
            sh("mdadm", "--create", md, "--run", "--level=1", "--raid-devices=2", "--metadata=1.2", "--homehost=<none>", *(part(d, n) for d in disks))
        core.run(["udevadm", "settle"])
        boot, main = "/dev/md0", "/dev/md1"
        sh("mkfs.vfat", "-F32", "-n", "EFI2", part(c["raid_disk"], 2))
    sh("mkfs.vfat", "-F32", "-n", "EFI", esp)
    mkfs("ext4", boot, "boot")
    crypttab, base = "", main
    if c["encrypt"]:
        say("Chiffrement LUKS2")
        sh("cryptsetup", "luksFormat", "--type", "luks2", "-q", "--key-file", "-", main, stdin=c["passphrase"])
        sh("cryptsetup", "open", "--key-file", "-", main, "mavos_crypt", stdin=c["passphrase"])
        base = "/dev/mapper/mavos_crypt"
        crypttab = f"mavos_crypt UUID={uuid(main)} none luks,discard\n"
    vols, swapdev = {}, None
    if c["lvm"]:
        say("Volumes LVM")
        sh("pvcreate", "-ffy", base)
        sh("vgcreate", "mavos", base)
        if c["swap_mib"]:
            sh("lvcreate", "-Wy", "-yq", "-L", f"{c['swap_mib']}M", "-n", "swap", "mavos")
            swapdev = "/dev/mavos/swap"
            sh("mkswap", swapdev)
        extra = [n for n in ("home", "var") if c["separate_" + n]]
        pct = {0: 100, 1: 50, 2: 40}[len(extra)]
        sh("lvcreate", "-Wy", "-yq", "-l", f"{pct}%FREE", "-n", "root", "mavos")
        for i, n in enumerate(extra):
            sh("lvcreate", "-Wy", "-yq", "-l", "100%FREE" if i == len(extra) - 1 else "50%FREE", "-n", n, "mavos")
            vols["/" + n] = f"/dev/mavos/{n}"
        root = "/dev/mavos/root"
    else:
        root = base
    fs = c["filesystem"]
    mkfs(fs, root, "mavos")
    os.makedirs(t, exist_ok=True)
    tab = []
    if fs == "btrfs":
        sh("mount", root, t)
        subs = [("@", "/")] + ([] if "/home" in vols else [("@home", "/home")]) + ([] if "/var" in vols else [("@log", "/var/log")]) + [("@snapshots", "/.snapshots")]
        for s, _ in subs + ([("@swap", "/swap")] if c["swap_mib"] and not swapdev else []):
            sh("btrfs", "subvolume", "create", f"{t}/{s}")
        sh("umount", t)
        for s, m in subs + ([("@swap", "/swap")] if c["swap_mib"] and not swapdev else []):
            opts = f"subvol={s},noatime" + ("" if m == "/swap" else ",compress=zstd:1")
            os.makedirs(t + m, exist_ok=True)
            sh("mount", "-o", opts, root, t + m)
            tab.append((f"UUID={uuid(root)}", m, "btrfs", opts, "0 0"))
    else:
        sh("mount", root, t)
        tab.append((f"UUID={uuid(root)}", "/", fs, "errors=remount-ro" if fs == "ext4" else "defaults", "0 1"))
    for m, dev in sorted(vols.items()):
        mkfs(fs, dev, m[1:])
        os.makedirs(t + m, exist_ok=True)
        sh("mount", dev, t + m)
        tab.append((f"UUID={uuid(dev)}", m, fs, "nodev" + (",nosuid" if m == "/home" else ""), "0 2"))
    # En miroir, l'absence d'un disque ne doit pas bloquer le démarrage
    o = "umask=0077" + (",nofail,x-systemd.device-timeout=10s" if c["raid_disk"] else "")
    fixed = [(boot, "/boot", "ext4", "nodev,nosuid"), (esp, "/boot/efi", "vfat", o)]
    if c["raid_disk"]:
        fixed.append((part(c["raid_disk"], 2), "/boot/efi2", "vfat", o))
    for dev, m, f, o in fixed:
        os.makedirs(t + m, exist_ok=True)
        sh("mount", dev, t + m)
        tab.append((f"UUID={uuid(dev)}", m, f, o, "0 2"))
    if swapdev:
        tab.append((f"UUID={uuid(swapdev)}", "none", "swap", "sw", "0 0"))
    elif c["swap_mib"]:
        f = "/swap/swapfile" if fs == "btrfs" else "/swapfile"
        if fs == "btrfs":
            sh("btrfs", "filesystem", "mkswapfile", "--size", f"{c['swap_mib']}m", t + f)
        else:
            sh("dd", "if=/dev/zero", f"of={t}{f}", "bs=1M", f"count={c['swap_mib']}", "status=none")
            os.chmod(t + f, 0o600)
            sh("mkswap", t + f)
        tab.append((f, "none", "swap", "sw", "0 0"))
    tab.append(("tmpfs", "/tmp", "tmpfs", "nosuid,nodev,size=50%", "0 0"))
    return tab, crypttab


def find_squashfs():
    for p in ("/run/live/medium/live/filesystem.squashfs", "/lib/live/mount/medium/live/filesystem.squashfs"):
        if os.path.exists(p):
            return p
    raise core.MavosError("image système introuvable : lancez l'installation depuis le support MavOS live")


def bind(target, on=True):
    pts = ["/dev", "/dev/pts", "/proc", "/sys", "/run"]
    if on:
        for p in pts:
            os.makedirs(target + p, exist_ok=True)
            sh("mount", "--bind", p, target + p)
        if os.path.isdir("/sys/firmware/efi/efivars"):
            core.run(["mount", "-t", "efivarfs", "efivarfs", target + "/sys/firmware/efi/efivars"])
    else:
        core.run(["umount", "-l", target + "/sys/firmware/efi/efivars"])
        for p in reversed(pts):
            core.run(["umount", "-l", target + p])


def twrite(target, p, text, mode=0o644):
    dst = target + p
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.islink(dst):
        os.unlink(dst)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(dst, mode)


def configure(c, tab, crypttab):
    t = TARGET
    say("Configuration du système")
    twrite(t, "/etc/fstab", "# Généré par l'installateur MavOS\n" + "".join("\t".join(x) + "\n" for x in tab))
    if crypttab:
        twrite(t, "/etc/crypttab", crypttab, 0o600)
    if c["raid_disk"]:
        twrite(t, "/etc/mdadm/mdadm.conf", "HOMEHOST <ignore>\nMAILADDR root\n" + sh("mdadm", "--detail", "--scan"))
        twrite(t, "/etc/apt/apt.conf.d/90mavos-esp", "// Recopie la partition EFI sur le second disque du miroir\nDPkg::Post-Invoke { "
               "\"if mountpoint -q /boot/efi && mountpoint -q /boot/efi2; then rsync -rt --delete /boot/efi/ /boot/efi2/ || true; fi\"; };\n")
    h = c["hostname"]
    twrite(t, "/etc/hostname", h + "\n")
    twrite(t, "/etc/hosts", f"127.0.0.1\tlocalhost\n127.0.1.1\t{h}\n::1\tlocalhost ip6-localhost ip6-loopback\nff02::1\tip6-allnodes\nff02::2\tip6-allrouters\n")
    gen = open(t + "/etc/locale.gen").read() if os.path.exists(t + "/etc/locale.gen") else ""
    lines = [l for l in gen.splitlines() if l.startswith("#") and not l.startswith(f"# {c['locale']} ")]
    twrite(t, "/etc/locale.gen", "\n".join(lines + sorted({f"{c['locale']} UTF-8", "en_US.UTF-8 UTF-8"})) + "\n")
    chroot(t, "locale-gen")
    twrite(t, "/etc/default/locale", f"LANG={c['locale']}\n")
    twrite(t, "/etc/default/keyboard", f'XKBMODEL="pc105"\nXKBLAYOUT="{c["keymap"]}"\nXKBVARIANT=""\nXKBOPTIONS=""\nBACKSPACE="guess"\n')
    lt = t + "/etc/localtime"
    if os.path.lexists(lt):
        os.unlink(lt)
    os.symlink("/usr/share/zoneinfo/" + c["timezone"], lt)
    twrite(t, "/etc/timezone", c["timezone"] + "\n")
    if c["serial_console"]:
        twrite(t, "/etc/default/grub.d/serial.cfg", 'GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX console=tty0 console=ttyS0,115200"\n'
               'GRUB_TERMINAL="console serial"\nGRUB_SERIAL_COMMAND="serial --speed=115200"\n')
    say("Création du compte")
    u = c["username"]
    chroot(t, "useradd", "-m", "-s", "/bin/bash", "-c", c["fullname"], u)
    chroot(t, "chpasswd", *(["-e"] if c["password_hash"] else []), stdin=f"{u}:{c['password_hash'] or c['password']}\n")
    for g in ("sudo", "mavos-admin", "audio", "video", "plugdev", "netdev", "bluetooth", "lpadmin", "libvirt"):
        chroot(t, "usermod", "-aG", g, u, check=False)
    chroot(t, "passwd", "-l", "root")
    if c["ssh_key"]:
        twrite(t, f"/home/{u}/.ssh/authorized_keys", c["ssh_key"].strip() + "\n", 0o600)
        os.chmod(f"{t}/home/{u}/.ssh", 0o700)
        chroot(t, "chown", "-R", f"{u}:{u}", f"/home/{u}/.ssh")
    from mavos import profile
    p = c["profile"]
    twrite(t, profile.SYSCTL, profile.sysctl_text(p))
    twrite(t, profile.SSHD, profile.ssh_text(p))
    if profile.PROFILES[p].get("readonly_disks"):
        twrite(t, profile.UDEV, profile.UDEV_RULE)
    twrite(t, profile.STATE, json.dumps({"profile": p, "since": core.now()}) + "\n")
    if c["ssh"]:
        fw = t + "/etc/mavos/firewall.json"
        conf = json.load(open(fw)) if os.path.exists(fw) else {}
        conf.setdefault("rules", []).append({"direction": "in", "action": "accept", "proto": "tcp", "port": "22", "comment": "ssh (installateur)"})
        twrite(t, "/etc/mavos/firewall.json", json.dumps(conf, indent=2) + "\n", 0o640)
        if not os.path.exists(t + "/usr/sbin/sshd"):
            chroot(t, "apt-get", "install", "-y", "openssh-server")
        chroot(t, "systemctl", "enable", "ssh.service")


def finalize(t, efi=None, disk=None, mirror=None):
    """Transforme l'image live copiée en système autonome et installe GRUB.

    Suppose /dev, /proc, /sys et /run déjà montés dans la cible."""
    say("Retrait des composants live")
    pk = chroot(t, "dpkg-query", "-W", "-f=${Package} ${db:Status-Status}\n").out
    have = {l.split()[0] for l in pk.splitlines() if l.endswith(" installed")}
    gone = [p for p in LIVE if p in have] + sorted(p for p in have if p.startswith("live-task-"))
    # Conserve les dépendances : aucun « autoremove » implicite
    if gone:
        # L'initramfs est reconstruit une seule fois, plus bas
        conf = "/etc/initramfs-tools/update-initramfs.conf"
        old = open(t + conf).read()
        twrite(t, conf, "update_initramfs=no\n")
        try:
            chroot(t, "apt-get", "purge", "-y", "-o", "APT::Get::AutomaticRemove=false", *gone)
        finally:
            twrite(t, conf, old)
    for f in glob.glob(t + "/etc/ssh/ssh_host_*"):
        os.unlink(f)
    if os.path.exists(t + "/usr/bin/ssh-keygen") and "openssh-server" in have:
        chroot(t, "ssh-keygen", "-A")
    twrite(t, "/etc/machine-id", "")
    for f in ("/var/lib/dbus/machine-id", "/etc/mavos/console.token", "/etc/sudoers.d/live", "/etc/sddm.conf.d/live.conf"):
        if os.path.lexists(t + f):
            os.unlink(t + f)
    # Chaque machine reçoit son propre jeton de console
    if os.path.exists(f"{t}/usr/lib/python3/dist-packages/mavos/console.py"):
        chroot(t, "mavos", "console", "token", "--new")
    say("Noyau et chargeur de démarrage")
    if os.path.exists(t + "/etc/crypttab") and "UUID" in open(t + "/etc/crypttab").read() and not os.path.exists(t + "/usr/share/initramfs-tools/hooks/cryptroot"):
        raise core.MavosError("cryptsetup-initramfs absent de l'image : le disque chiffré ne pourrait pas démarrer")
    if not glob.glob(t + "/boot/vmlinuz-*"):
        raise core.MavosError("aucun noyau dans /boot de la cible")
    chroot(t, "update-initramfs", "-u", "-k", "all")
    efi = os.path.isdir("/sys/firmware/efi") if efi is None else efi
    disk = disk or parent_disk(t)
    # GRUB signé par Debian cherche sa configuration dans EFI/debian : ce nom est
    # imposé par Secure Boot. L'entrée du firmware, elle, s'appelle MavOS.
    if os.path.ismount(t + "/boot/efi"):
        chroot(t, "grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", "--bootloader-id=debian", "--no-nvram", "--force-extra-removable")
        if mirror:
            sh("rsync", "-rt", "--delete", t + "/boot/efi/", t + "/boot/efi2/")
        if efi:
            esp = core.run(["findmnt", "-no", "SOURCE", t + "/boot/efi"]).out.strip()
            m = re.search(r"(\d+)$", esp)
            loader = "shimx64.efi" if os.path.exists(t + "/boot/efi/EFI/debian/shimx64.efi") else "grubx64.efi"
            for d, label in ([(mirror, "MavOS (miroir)")] if mirror else []) + [(disk, "MavOS")]:
                core.run(["efibootmgr", "-q", "-c", "-d", d, "-p", m[1], "-L", label, "-l", f"\\EFI\\debian\\{loader}"])
    for d in filter(None, (disk, mirror)):
        if not efi or bios_part(d):
            r = chroot(t, "grub-install", "--target=i386-pc", "--recheck", d, check=not efi)
            if not r.ok:
                say(f"Démarrage BIOS non installé sur {d} (machine UEFI) : " + r.err.strip()[-200:])
    chroot(t, "update-grub")


def bios_part(disk):
    return "21686148-6449-6e6f-744e-656564454649" in core.run(["lsblk", "-nro", "PARTTYPE", disk]).out.lower()


def parent_disk(t):
    src = core.run(["findmnt", "-no", "SOURCE", t + "/boot"]).out.strip() or core.run(["findmnt", "-no", "SOURCE", t]).out.strip().split("[")[0]
    for l in core.run(["lsblk", "-snrpo", "NAME,TYPE", src]).out.splitlines():
        n, typ = l.split()
        if typ == "disk":
            return n
    raise core.MavosError("disque de démarrage introuvable")


def install(c):
    core.need_root()
    sq = find_squashfs()
    core.run(["umount", "-R", TARGET])
    try:
        tab, crypttab = partition(c)
        say("Copie du système (plusieurs minutes)")
        if subprocess.call(["unsquashfs", "-f", "-n", "-d", TARGET, sq], stdout=subprocess.DEVNULL):
            raise core.MavosError("copie du système échouée")
        bind(TARGET)
        configure(c, tab, crypttab)
        if c["extra_packages"] or c["roles"]:
            say("Composants supplémentaires (réseau requis)")
            pk = c["extra_packages"] + [p for r in c["roles"] for p in core.catalog()["roles"][r]["packages"]]
            shutil.copy("/etc/resolv.conf", TARGET + "/etc/resolv.conf") if not os.path.islink(TARGET + "/etc/resolv.conf") else None
            chroot(TARGET, "apt-get", "update")
            chroot(TARGET, "apt-get", "install", "-y", *pk)
            if c["roles"]:
                twrite(TARGET, "/etc/mavos/roles.json", json.dumps(sorted(c["roles"])) + "\n")
                fw = TARGET + "/etc/mavos/firewall.json"
                conf = json.load(open(fw)) if os.path.exists(fw) else {}
                conf.setdefault("rules", []).extend({"direction": "in", "action": "accept", **p, "comment": f"role:{r}"}
                                                    for r in c["roles"] for p in core.catalog()["roles"][r]["ports"])
                twrite(TARGET, "/etc/mavos/firewall.json", json.dumps(conf, indent=2) + "\n", 0o640)
        finalize(TARGET, disk=c["disk"], mirror=c["raid_disk"])
        core.run(["sync"])
    finally:
        bind(TARGET, on=False)
        core.run(["umount", "-R", TARGET])
        if c["lvm"]:
            core.run(["vgchange", "-an", "mavos"])
        if c["encrypt"]:
            core.run(["cryptsetup", "close", "mavos_crypt"])
        if c["raid_disk"]:
            core.run(["mdadm", "--stop", "/dev/md0", "/dev/md1"])
    say("INSTALLATION TERMINÉE")


# --- Assistant texte (whiptail) ------------------------------------------------
def dialog(kind, text, *items, default=None, title="Installation de MavOS"):
    cmd = ["whiptail", "--title", title, "--ok-button", "Suivant", "--cancel-button", "Annuler", "--yes-button", "Oui", "--no-button", "Non"]
    if kind == "menu":
        if default:
            cmd += ["--default-item", default]
        cmd += ["--menu", text, "20", "76", "10"] + [x for i in items for x in i]
    elif kind == "yesno":
        cmd += (["--defaultno"] if not default else []) + ["--yesno", text, "14", "76"]
    elif kind == "msg":
        cmd += ["--msgbox", text, "14", "76"]
    else:
        cmd += ["--" + kind, text, "11", "76"] + ([default or ""] if kind == "inputbox" else [])
    r = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)
    if kind == "yesno":
        if r.returncode == 255:
            raise core.MavosError("installation annulée, aucun disque modifié")
        return r.returncode == 0
    if r.returncode:
        raise core.MavosError("installation annulée, aucun disque modifié")
    return r.stderr.strip("\n")


def secret(text, minlen):
    while True:
        a = dialog("passwordbox", f"{text} ({minlen} caractères au minimum)")
        if len(a) < minlen:
            dialog("msg", "Trop court.")
        elif a != dialog("passwordbox", "Confirmez"):
            dialog("msg", "Les deux saisies diffèrent.")
        else:
            return a


def wizard():
    disks = [d for d in list_disks() if d["size"] >= MIN_DISK]
    if not disks:
        raise core.MavosError(f"aucun disque d'au moins {core.human(MIN_DISK)}")
    c = {"disk": dialog("menu", "Sur quel disque installer ? Tout son contenu sera effacé.", *[(d["path"], f"{core.human(d['size'])}  {d['model']}") for d in disks])}
    others = [d for d in disks if d["path"] != c["disk"]]
    if others and dialog("yesno", "Dupliquer le système sur un second disque (RAID 1) ?\n\nLa machine continue de fonctionner si l'un des deux tombe en panne. Le contenu du second disque sera aussi effacé.", default=False):
        c["raid_disk"] = dialog("menu", "Second disque du miroir (sera effacé)", *[(d["path"], f"{core.human(d['size'])}  {d['model']}") for d in others])
    c["locale"] = dialog("menu", "Langue", ("fr_FR.UTF-8", "Français (France)"), ("fr_BE.UTF-8", "Français (Belgique)"), ("fr_CA.UTF-8", "Français (Canada)"),
                         ("fr_CH.UTF-8", "Français (Suisse)"), ("en_US.UTF-8", "English (US)"), ("en_GB.UTF-8", "English (UK)"))
    c["keymap"] = dialog("menu", "Clavier", ("fr", "Français (AZERTY)"), ("be", "Belge"), ("ch", "Suisse"), ("ca", "Canadien"), ("us", "Américain (QWERTY)"), ("gb", "Britannique"))
    c["timezone"] = dialog("inputbox", "Fuseau horaire (ex. Europe/Paris, Africa/Kinshasa)", default="Europe/Paris")
    c["filesystem"] = dialog("menu", "Système de fichiers", ("ext4", "Éprouvé, recommandé"), ("btrfs", "Snapshots et retour arrière"), ("xfs", "Gros volumes de données"))
    c["encrypt"] = dialog("yesno", "Chiffrer le disque (LUKS2) ?\n\nRecommandé pour un portable. La phrase sera demandée à chaque démarrage ; perdue, les données sont irrécupérables.", default=True)
    if c["encrypt"]:
        c["passphrase"] = secret("Phrase de chiffrement", 12)
    c["lvm"] = dialog("yesno", "Utiliser LVM (volumes redimensionnables) ?", default=False)
    if c["lvm"]:
        c["separate_home"] = dialog("yesno", "Séparer /home ?", default=False)
        c["separate_var"] = dialog("yesno", "Séparer /var ? (conseillé sur un serveur)", default=False)
    c["hostname"] = dialog("inputbox", "Nom de la machine", default="mavos")
    c["fullname"] = dialog("inputbox", "Votre nom (facultatif)")
    c["username"] = dialog("inputbox", "Nom du compte administrateur (minuscules)")
    c["password"] = secret("Mot de passe du compte", 8)
    c["ssh"] = dialog("yesno", "Autoriser l'administration à distance par SSH ?", default=os.path.exists("/usr/sbin/sshd"))
    if c["ssh"]:
        c["ssh_key"] = dialog("inputbox", "Clé SSH publique (facultatif, vivement conseillé)") or None
    if not os.path.exists("/usr/bin/sddm"):
        c["serial_console"] = dialog("yesno", "Activer la console série (serveur dédié, IPMI, KVM à distance) ?", default=False)
    from mavos import profile
    c["profile"] = dialog("menu", "Mode de sécurité", *[(k, v["summary"]) for k, v in profile.PROFILES.items()], default="standard")
    c = validate(c)
    target = c["disk"] + (f" et {c['raid_disk']}" if c["raid_disk"] else "")
    recap = f"Disque : {target}{' (RAID 1)' if c['raid_disk'] else ''}\nFichiers : {c['filesystem']}{' + LVM' if c['lvm'] else ''}{' + LUKS2' if c['encrypt'] else ''}\nCompte : {c['username']}@{c['hostname']}\nMode : {c['profile']}"
    if dialog("inputbox", f"{recap}\n\nTapez EFFACER pour effacer {target} et installer.") != "EFFACER":
        raise core.MavosError("installation annulée, aucun disque modifié")
    return c


def cmd_run(a):
    core.need_root()
    if a.config:
        c = validate(json.load(open(a.config)))
        if not core.confirm(f"TOUT le contenu de {' et '.join(filter(None, (c['disk'], c['raid_disk'])))} sera effacé.", a.yes, word="EFFACER"):
            return 1
    else:
        c = wizard()
    install(c)
    if c["poweroff"]:
        core.run(["systemctl", "poweroff"])
    else:
        print("Retirez le support d'installation, puis redémarrez : sudo reboot")


def cmd_auto(a):
    """Lancé par systemd si « mavos.autoinstall » figure sur la ligne du noyau.
    mavos.autoinstall : answers.json sur un volume nommé MAVOS-CFG.
    mavos.autoinstall=https://… : fichier téléchargé."""
    core.need_root()
    m = re.search(r"\bmavos\.autoinstall(?:=(\S+))?", core.read("/proc/cmdline") or "")
    if not m:
        raise core.MavosError("mavos.autoinstall absent de la ligne du noyau")
    if m[1]:
        if not m[1].startswith("https://"):
            raise core.MavosError("seul https est accepté")
        with urllib.request.urlopen(m[1], timeout=60) as r:
            conf = json.load(r)
    else:
        os.makedirs("/run/mavos-cfg", exist_ok=True)
        sh("mount", "-o", "ro", "/dev/disk/by-label/MAVOS-CFG", "/run/mavos-cfg")
        conf = json.load(open("/run/mavos-cfg/answers.json"))
    c = validate(conf)
    install(c)
    # Personne n'est devant l'écran : éjecter le support sans attendre la touche Entrée
    os.makedirs("/etc/live", exist_ok=True)
    with open("/etc/live/tools.conf", "a") as f:
        f.write("LIVE_MEDIUM_EJECT_VERBOSE=false\n")
    core.run(["systemctl", "poweroff" if c["poweroff"] else "reboot"])


def cmd_finalize(a):
    core.need_root()
    if not os.path.isdir(a.target + "/usr") or os.path.realpath(a.target) == "/":
        raise core.MavosError("cible invalide")
    finalize(a.target.rstrip("/"))


def cmd_disks(a):
    return list_disks()


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    x = s.add_parser("run", help="installer (assistant, ou --config)")
    x.add_argument("--config", help="fichier de réponses JSON")
    x.add_argument("--yes", action="store_true", help="ne pas demander confirmation (efface le disque)")
    x.set_defaults(func=cmd_run)
    s.add_parser("auto", help="installation automatisée au démarrage").set_defaults(func=cmd_auto)
    s.add_parser("disks", help="disques utilisables").set_defaults(func=cmd_disks)
    x = s.add_parser("finalize", help="étape finale, appelée par Calamares")
    x.add_argument("target")
    x.set_defaults(func=cmd_finalize)
