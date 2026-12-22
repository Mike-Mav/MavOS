"""Comptes locaux, groupes, sudo et clés SSH."""
import grp
import os
import pwd
import re

from mavos import core

NAME = "users"
SUMMARY = "Comptes : utilisateurs, sudo, clés SSH, sessions"
LOGIN = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


def user(n):
    try:
        return pwd.getpwnam(n)
    except KeyError:
        raise core.MavosError(f"compte inconnu : {n}")


def status():
    admins = set()
    for g in ("sudo", "mavos-admin"):
        try:
            admins |= set(grp.getgrnam(g).gr_mem)
        except KeyError:
            pass
    out = []
    for u in pwd.getpwall():
        if u.pw_uid == 0 or 1000 <= u.pw_uid < 65000:
            keys = None
            try:
                keys = sum(1 for l in open(os.path.join(u.pw_dir, ".ssh/authorized_keys")) if l.strip() and not l.startswith("#"))
            except FileNotFoundError:
                keys = 0
            except OSError:
                pass
            out.append({"name": u.pw_name, "uid": u.pw_uid, "shell": u.pw_shell, "admin": u.pw_uid == 0 or u.pw_name in admins, "ssh_keys": keys,
                        "groups": [g.gr_name for g in grp.getgrall() if u.pw_name in g.gr_mem]})
    return out


def cmd_list(a):
    a.render = lambda x: core.table([[u["name"], u["uid"], "oui" if u["admin"] else "", "?" if u["ssh_keys"] is None else u["ssh_keys"], u["shell"], " ".join(u["groups"])] for u in x],
                                    ["Compte", "UID", "Admin", "Clés SSH", "Shell", "Groupes"])
    return status()


def cmd_add(a):
    core.need_root()
    if not LOGIN.match(a.name):
        raise core.MavosError("nom invalide : minuscules, chiffres, - et _")
    code = core.interactive(["adduser", "--gecos", a.fullname or "", a.name])
    if code:
        return code
    if a.admin:
        for g in ("sudo", "mavos-admin"):
            core.run(["usermod", "-aG", g, a.name], check=True)
    core.audit("user-add", name=a.name, admin=a.admin)


def cmd_admin(a):
    core.need_root()
    u = user(a.name)
    others = [x for x in grp.getgrnam("sudo").gr_mem if x != u.pw_name]
    if a.state == "off" and not others:
        raise core.MavosError("dernier administrateur : opération refusée")
    for g in ("sudo", "mavos-admin"):
        core.run(["gpasswd", "-a" if a.state == "on" else "-d", u.pw_name, g])
    core.audit("user-admin", name=a.name, state=a.state)


def cmd_lock(a):
    core.need_root()
    u = user(a.name)
    if u.pw_uid == 0:
        raise core.MavosError("root est refusé ici")
    if a.lock:
        # expire le compte : bloque aussi les clés SSH, contrairement à passwd -l seul
        core.run(["usermod", "-L", "-e", "1", u.pw_name], check=True)
    else:
        core.run(["usermod", "-U", "-e", "", u.pw_name], check=True)
    core.audit("user-lock" if a.lock else "user-unlock", name=a.name)


def cmd_key(a):
    u = user(a.name)
    if os.geteuid() not in (0, u.pw_uid):
        raise core.MavosError("sudo requis pour un autre compte")
    key = open(a.file).read().strip() if os.path.exists(a.file) else a.file.strip()
    r = core.run(["ssh-keygen", "-lf", "/dev/stdin"], stdin=key + "\n")
    if "\n" in key or not r.ok or "PRIVATE" in key:
        raise core.MavosError("une seule clé PUBLIQUE valide est attendue (fichier .pub)")
    d = os.path.join(u.pw_dir, ".ssh")
    # Agit avec les droits du compte : un lien symbolique posé par lui ne peut viser /etc
    pid = os.fork()
    if pid == 0:
        try:
            if os.geteuid() == 0:
                os.setgroups([])
                os.setgid(u.pw_gid)
                os.setuid(u.pw_uid)
            os.makedirs(d, mode=0o700, exist_ok=True)
            fd = os.open(d + "/authorized_keys", os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "r+") as f:
                old = f.read()
                if key not in old.splitlines():
                    f.write(("" if not old or old.endswith("\n") else "\n") + key + "\n")
            os._exit(0)
        except OSError:
            os._exit(1)
    if os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]):
        raise core.MavosError("écriture de authorized_keys impossible")
    print("Clé ajoutée :", r.out.strip())


def cmd_sessions(a):
    print(core.run(["loginctl", "list-sessions", "--no-pager"]).out + core.run(["last", "-n", "15"]).out)


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("list", help="comptes").set_defaults(func=cmd_list)
    x = s.add_parser("add", help="créer un compte")
    x.add_argument("name")
    x.add_argument("--fullname")
    x.add_argument("--admin", action="store_true")
    x.set_defaults(func=cmd_add)
    x = s.add_parser("admin", help="donner ou retirer les droits administrateur")
    x.add_argument("name")
    x.add_argument("state", choices=["on", "off"])
    x.set_defaults(func=cmd_admin)
    for n, l in (("lock", True), ("unlock", False)):
        x = s.add_parser(n, help="bloquer un compte" if l else "débloquer un compte")
        x.add_argument("name")
        x.set_defaults(func=cmd_lock, lock=l)
    x = s.add_parser("key-add", help="ajouter une clé SSH publique")
    x.add_argument("name")
    x.add_argument("file")
    x.set_defaults(func=cmd_key)
    s.add_parser("sessions", help="sessions et connexions récentes").set_defaults(func=cmd_sessions)
