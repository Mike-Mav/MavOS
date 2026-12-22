"""Investigation numérique : dossiers, scellés SHA-256 et chaîne de possession.

Chaque ligne du registre contient l'empreinte de la précédente : modifier ou
supprimer une ligne casse la chaîne et se voit à la vérification."""
import hashlib
import json
import os
import re
import stat

from mavos import core

NAME = "forensics"
SUMMARY = "Forensique : dossiers, acquisition, scellés, chronologie"
BASE = "/var/lib/mavos/cases"
CHUNK = 4 << 20


def case_dir(cid):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", cid):
        raise core.MavosError("identifiant de dossier invalide (lettres, chiffres, _ . -)")
    return core.path(f"{BASE}/{cid}")


def need_case(cid):
    d = case_dir(cid)
    if not os.path.isdir(d):
        raise core.MavosError(f"dossier inconnu : {cid}")
    return d


def digest(entry):
    return hashlib.sha256(json.dumps(entry, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def log(d, action, **details):
    p = os.path.join(d, "custody.jsonl")
    lines = open(p, encoding="utf-8").read().splitlines() if os.path.exists(p) else []
    prev = json.loads(lines[-1])["hash"] if lines else "0" * 64
    e = {"seq": len(lines) + 1, "time": core.now(), "operator": os.environ.get("SUDO_USER") or os.environ.get("USER") or str(os.getuid()),
         "action": action, "details": details, "prev": prev}
    e["hash"] = digest(e)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return e


def check_chain(d):
    prev, errors, n = "0" * 64, [], 0
    for n, line in enumerate(open(os.path.join(d, "custody.jsonl"), encoding="utf-8"), 1):
        try:
            e = json.loads(line)
            h = e.pop("hash")
        except (ValueError, KeyError):
            errors.append(f"ligne {n} illisible")
            continue
        if e["prev"] != prev or digest(e) != h or e["seq"] != n:
            errors.append(f"ligne {n} : chaîne rompue")
        prev = h
    return n, errors


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(CHUNK):
            h.update(b)
    return h.hexdigest()


def cmd_new(a):
    core.need_root()
    d = case_dir(a.id)
    if os.path.exists(d):
        raise core.MavosError("ce dossier existe déjà")
    os.makedirs(d + "/evidence", mode=0o700)
    os.chmod(d, 0o700)
    log(d, "create", title=a.title)
    print(f"Dossier créé : {d}")


def cmd_acquire(a):
    """Copie une source (fichier, image ou disque) en lecture seule et la scelle."""
    core.need_root()
    d = need_case(a.id)
    st = os.stat(a.source)
    if not (stat.S_ISREG(st.st_mode) or stat.S_ISBLK(st.st_mode)):
        raise core.MavosError("la source doit être un fichier ou un périphérique bloc")
    if stat.S_ISBLK(st.st_mode) and core.run(["lsblk", "-nro", "MOUNTPOINTS", a.source]).out.strip():
        raise core.MavosError(f"{a.source} est monté : démontez-le, sinon l'image changerait pendant la copie")
    name = f"{core.stamp()}-{os.path.basename(a.source)}" + (".img" if stat.S_ISBLK(st.st_mode) else "")
    dst = f"{d}/evidence/{name}"
    h, size = hashlib.sha256(), 0
    with open(a.source, "rb") as i, open(dst, "xb") as o:
        while b := i.read(CHUNK):
            h.update(b)
            o.write(b)
            size += len(b)
        o.flush()
        os.fsync(o.fileno())
    if sha256(dst) != h.hexdigest():
        raise core.MavosError("la copie relue diffère de la source")
    os.chmod(dst, 0o400)
    log(d, "acquire", source=os.path.abspath(a.source), file=name, bytes=size, sha256=h.hexdigest(), mtime=st.st_mtime)
    print(f"{name}  {core.human(size)}\nSHA-256 {h.hexdigest()}")


def entries(d):
    return [json.loads(l) for l in open(os.path.join(d, "custody.jsonl"), encoding="utf-8")]


def verify(d):
    n, errors = check_chain(d)
    items = []
    if not errors:
        for e in entries(d):
            if e["action"] == "acquire":
                p = f"{d}/evidence/{e['details']['file']}"
                ok = os.path.exists(p) and sha256(p) == e["details"]["sha256"]
                items.append({"file": e["details"]["file"], "sha256": e["details"]["sha256"], "intact": ok})
                if not ok:
                    errors.append(f"{e['details']['file']} : absent ou modifié")
    return {"entries": n, "evidence": items, "errors": errors}


def cmd_verify(a):
    core.need_root()
    d = need_case(a.id)
    r = verify(d)
    log(d, "verify", ok=not r["errors"]) if not r["errors"] else None
    print(json.dumps(r, indent=2, ensure_ascii=False) if a.as_json else "\n".join(
        [f"Registre : {r['entries']} entrées"] + [f"{'✔' if i['intact'] else '✘'} {i['file']}" for i in r["evidence"]] +
        ([f"ERREUR {e}" for e in r["errors"]] or ["Intégrité confirmée."])))
    return 2 if r["errors"] else 0


TOOLS = {"timeline": lambda p: ["fls", "-r", "-m", "/", p], "partitions": lambda p: ["mmls", p], "metadata": lambda p: ["exiftool", p],
         "embedded": lambda p: ["binwalk", p], "malware": lambda p: ["clamscan", "--no-summary", p], "strings": lambda p: ["strings", "-n", "8", p]}


def cmd_analyze(a):
    """Lance un outil sur un scellé et archive son résultat dans le dossier."""
    core.need_root()
    d = need_case(a.id)
    p = os.path.join(d, "evidence", os.path.basename(a.file))
    if not os.path.exists(p):
        raise core.MavosError("scellé inconnu : voir mavos forensics show")
    cmd = ["yara", "-r", a.rules, p] if a.tool == "yara" and a.rules else TOOLS[a.tool](p) if a.tool in TOOLS else None
    if not cmd:
        raise core.MavosError("--rules est requis avec yara")
    if a.offset and a.tool == "timeline":
        cmd[1:1] = ["-o", str(a.offset)]
    r = core.run(cmd, timeout=3600)
    if r.code == 127:
        raise core.MavosError(r.err + " (sudo apt install mavos-forensics)")
    os.makedirs(d + "/results", exist_ok=True)
    out = f"{d}/results/{core.stamp()}-{a.tool}.txt"
    with open(out, "x", encoding="utf-8") as f:
        f.write(r.out + (("\n--- erreurs ---\n" + r.err) if r.err else ""))
    if a.tool == "timeline" and r.ok:
        t = core.run(["mactime", "-d", "-b", out], timeout=3600)
        if t.ok:
            out = out.replace(".txt", ".csv")
            with open(out, "x", encoding="utf-8") as f:
                f.write(t.out)
    log(d, "analyze", tool=a.tool, command=cmd, exit=r.code, result=os.path.basename(out), sha256=sha256(out))
    print(f"Résultat (code {r.code}) : {out}")


def cmd_show(a):
    core.need_root()
    if not a.id:
        b = core.path(BASE)
        return sorted(os.listdir(b)) if os.path.isdir(b) else []
    a.render = lambda es: core.table([[e["seq"], e["time"], e["operator"], e["action"], json.dumps(e["details"], ensure_ascii=False)[:110]] for e in es],
                                     ["#", "Date (UTC)", "Opérateur", "Action", "Détails"])
    return entries(need_case(a.id))


def cmd_note(a):
    core.need_root()
    log(need_case(a.id), "note", text=a.text)


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    x = s.add_parser("new", help="ouvrir un dossier")
    x.add_argument("id")
    x.add_argument("title")
    x.set_defaults(func=cmd_new)
    x = s.add_parser("acquire", help="copier et sceller une preuve")
    x.add_argument("id")
    x.add_argument("source")
    x.set_defaults(func=cmd_acquire)
    x = s.add_parser("analyze", help="analyser un scellé")
    x.add_argument("id")
    x.add_argument("tool", choices=sorted(TOOLS) + ["yara"])
    x.add_argument("file")
    x.add_argument("--rules")
    x.add_argument("--offset", type=int, help="secteur de début de partition (timeline)")
    x.set_defaults(func=cmd_analyze)
    x = s.add_parser("verify", help="vérifier registre et scellés")
    x.add_argument("id")
    x.set_defaults(func=cmd_verify)
    x = s.add_parser("note", help="ajouter une note au registre")
    x.add_argument("id")
    x.add_argument("text")
    x.set_defaults(func=cmd_note)
    x = s.add_parser("show", help="lister les dossiers ou afficher un registre")
    x.add_argument("id", nargs="?")
    x.set_defaults(func=cmd_show)
