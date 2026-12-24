"""Sauvegarde et restauration : archives vérifiées, chiffrement GPG, Btrfs."""
import glob
import hashlib
import json
import os
import subprocess
import tarfile

from mavos import core

NAME = "backup"
SUMMARY = "Sauvegardes : configuration, données, chiffrement, restauration, snapshots"
CONF = "/etc/mavos/backup.json"
DEFAULT = {"destination": "/var/backups/mavos", "paths": ["/etc", "/root", "/usr/local", "/var/lib/mavos"], "keep": 7,
           "passphrase_file": None, "remote": None}


def conf():
    return {**DEFAULT, **core.load_json(CONF, {})}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def gpg(args, pass_file):
    st = os.stat(pass_file)
    if st.st_mode & 0o077:
        raise core.MavosError(f"{pass_file} est lisible par d'autres : sudo chmod 600 {pass_file}")
    r = core.run(["gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase-file", pass_file, *args], timeout=7200)
    if not r.ok:
        raise core.MavosError("gpg : " + r.err.strip())


def create(paths, dest, pass_file=None, label="config"):
    os.makedirs(dest, mode=0o700, exist_ok=True)
    out = os.path.join(dest, f"mavos-{label}-{core.stamp()}.tar.gz")
    skip = os.path.realpath(dest)
    meta = {"time": core.now(), "host": os.uname().nodename, "paths": paths, "packages": core.installed_packages()}
    old = os.umask(0o077)
    try:
        mf = out + ".packages.json"
        with open(mf, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1)

        def flt(ti):
            return None if ("/" + ti.name).startswith(skip) else ti
        try:
            with tarfile.open(out, "w:gz", compresslevel=6) as t:
                t.add(mf, arcname="MAVOS-BACKUP.json")
                for p in paths:
                    if os.path.lexists(p):
                        t.add(p, filter=flt)
        except BaseException:
            if os.path.exists(out):
                os.unlink(out)
            raise
        finally:
            os.unlink(mf)
        if pass_file:
            gpg(["--symmetric", "--cipher-algo", "AES256", "-o", out + ".gpg", out], pass_file)
            os.unlink(out)
            out += ".gpg"
        with open(out + ".sha256", "w") as f:
            f.write(f"{sha256(out)}  {os.path.basename(out)}\n")
    finally:
        os.umask(old)
    return out


def verify(p):
    """Somme SHA-256, puis lecture complète de l'archive si elle est en clair."""
    try:
        want = open(p + ".sha256").read().split()[0]
    except (OSError, IndexError):
        raise core.MavosError(f"somme absente : {p}.sha256")
    if sha256(p) != want:
        raise core.MavosError("ARCHIVE ALTÉRÉE : la somme SHA-256 ne correspond pas")
    if p.endswith(".gpg"):
        return None
    with tarfile.open(p) as t:
        n = 0
        for m in t:
            if m.isfile():
                f = t.extractfile(m)
                while f.read(1 << 20):
                    pass
            n += 1
    return n


def rotate(dest, label, keep):
    files = sorted(f for f in glob.glob(f"{dest}/mavos-{label}-*.tar.gz*") if not f.endswith(".sha256"))
    for f in files[:-keep] if keep > 0 else []:
        os.unlink(f)
        if os.path.exists(f + ".sha256"):
            os.unlink(f + ".sha256")


def cmd_create(a):
    core.need_root()
    c = conf()
    paths = a.path or c["paths"]
    label = "data" if a.path else "config"
    dest = os.path.abspath(a.dest or c["destination"])
    pf = a.passphrase_file or c["passphrase_file"]
    out = create(paths, dest, pf, label)
    verify(out)
    rotate(dest, label, c["keep"])
    core.audit("backup", file=out, encrypted=bool(pf))
    print(f"{out}  ({core.human(os.path.getsize(out))}, vérifiée{', chiffrée' if pf else ''})")
    remote = a.remote or c["remote"]
    if remote:
        if remote.startswith("-"):
            raise core.MavosError("destination distante invalide")
        if not pf:
            raise core.MavosError("envoi distant refusé sans chiffrement : utilisez --passphrase-file")
        if subprocess.call(["rsync", "-a", "--", out, out + ".sha256", remote]):
            raise core.MavosError("envoi distant échoué ; la sauvegarde locale est conservée")
        print(f"Envoyée vers {remote}")


def cmd_list(a):
    core.need_root()
    return [{"file": f, "size": os.path.getsize(f)} for f in sorted(glob.glob(os.path.join(a.dest or conf()["destination"], "mavos-*.tar.gz*")))
            if not f.endswith(".sha256")]


def cmd_verify(a):
    core.need_root()
    n = verify(a.file)
    print("Archive intacte" + (f" ({n} éléments)" if n is not None else " (chiffrée : somme vérifiée)"))


def cmd_restore(a):
    core.need_root()
    verify(a.file)
    src, tmp = a.file, None
    target = "/" if a.in_place else os.path.abspath(a.to or f"/var/tmp/mavos-restore-{core.stamp()}")
    if a.in_place and not core.confirm("Les fichiers actuels seront ÉCRASÉS par ceux de la sauvegarde.", a.yes, word="RESTAURER"):
        return 1
    if a.in_place:
        with tarfile.open(src) if not src.endswith(".gpg") else _null() as t:
            now_paths = json.load(t.extractfile("MAVOS-BACKUP.json"))["paths"] if t else conf()["paths"]
        print("État actuel sauvegardé :", create(now_paths, conf()["destination"], label="avant-restauration"))
    try:
        if src.endswith(".gpg"):
            pf = a.passphrase_file or conf()["passphrase_file"]
            if not pf:
                raise core.MavosError("archive chiffrée : --passphrase-file requis")
            tmp = src + ".clear"
            old = os.umask(0o077)
            gpg(["-d", "-o", tmp, src], pf)
            os.umask(old)
            src = tmp
        os.makedirs(target, mode=0o700, exist_ok=True)
        with tarfile.open(src) as t:
            members = [m for m in t if m.name != "MAVOS-BACKUP.json" and
                       (not a.only or m.name == a.only.strip("/") or m.name.startswith(a.only.strip("/") + "/"))]
            if not members:
                raise core.MavosError("aucun fichier ne correspond")
            # « tar » bloque les chemins hors cible ; propriétaires et liens système sont conservés
            t.extractall(target, members=members, numeric_owner=True, filter="tar")
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
    core.audit("restore", file=a.file, target=target)
    print(f"{len(members)} éléments restaurés dans {target}")


class _null:
    def __enter__(self):
        return None

    def __exit__(self, *a):
        return False


def cmd_schedule(a):
    core.need_root()
    if a.when == "off":
        core.run(["systemctl", "disable", "--now", "mavos-backup.timer"], check=True)
    else:
        core.write("/etc/systemd/system/mavos-backup.timer.d/schedule.conf", f"[Timer]\nOnCalendar=\nOnCalendar={a.when}\n")
        core.run(["systemctl", "daemon-reload"], check=True)
        core.run(["systemctl", "enable", "--now", "mavos-backup.timer"], check=True)
    print("Planification :", a.when)


def cmd_snapshot(a):
    core.need_root()
    if core.run(["findmnt", "-no", "FSTYPE", "/"]).out.strip() != "btrfs":
        raise core.MavosError("les snapshots exigent une racine Btrfs (choix de l'installateur)")
    d = "/.snapshots"
    if a.op == "create":
        os.makedirs(d, mode=0o700, exist_ok=True)
        core.run(["btrfs", "subvolume", "snapshot", "-r", "/", f"{d}/{core.stamp()}"], check=True)
    elif a.op == "delete":
        if not a.name or "/" in a.name:
            raise core.MavosError("nom de snapshot requis")
        core.run(["btrfs", "subvolume", "delete", f"{d}/{a.name}"], check=True)
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        print(n)


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    x = s.add_parser("create", help="créer une sauvegarde vérifiée")
    x.add_argument("--path", action="append", help="données à sauvegarder (par défaut : configuration système)")
    x.add_argument("--dest")
    x.add_argument("--passphrase-file", help="chiffre en AES-256")
    x.add_argument("--remote", help="destination rsync : user@hote:/chemin")
    x.set_defaults(func=cmd_create)
    x = s.add_parser("list", help="lister")
    x.add_argument("--dest")
    x.set_defaults(func=cmd_list)
    x = s.add_parser("verify", help="vérifier l'intégrité")
    x.add_argument("file")
    x.set_defaults(func=cmd_verify)
    x = s.add_parser("restore", help="restaurer (dans un dossier à part par défaut)")
    x.add_argument("file")
    x.add_argument("--to")
    x.add_argument("--only", help="ne restaurer que ce chemin")
    x.add_argument("--in-place", action="store_true", help="écraser le système actuel")
    x.add_argument("--passphrase-file")
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_restore)
    x = s.add_parser("schedule", help="planifier (daily, weekly, « *-*-* 03:00 », off)")
    x.add_argument("when")
    x.set_defaults(func=cmd_schedule)
    x = s.add_parser("snapshot", help="snapshots Btrfs")
    x.add_argument("op", choices=["create", "list", "delete"])
    x.add_argument("name", nargs="?")
    x.set_defaults(func=cmd_snapshot)
