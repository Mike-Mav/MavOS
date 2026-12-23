"""Console web MavOS et API locale.

Séparation des droits : « collect » tourne en root et écrit des instantanés
JSON ; « serve » tourne sous le compte mavos-console, ne lit que ces
instantanés, n'exécute aucune commande et n'écoute que sur 127.0.0.1."""
import hashlib
import hmac
import http.cookies
import http.server
import importlib
import json
import os
import secrets
import shutil
import sys
import time

from mavos import core

NAME = "console"
SUMMARY = "Console web locale : tableau de bord, sécurité, SOC, réseau"
STATE = "/var/lib/mavos/state"
TOKEN = "/etc/mavos/console.token"
WEB = "/usr/share/mavos/console"
PORT = 8787
# nom d'instantané -> (module, fonction)
SOURCES = {"monitor": ("monitoring", "collect"), "network": ("network", "status"), "firewall": ("firewall", "status"),
           "soc": ("soc", "collect"), "virt": ("virt", "status"), "roles": ("roles", "status")}
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".json": "application/json"}


def collect():
    os.makedirs(core.path(STATE), exist_ok=True)
    done = {}
    for name, (mod, fn) in SOURCES.items():
        try:
            m = importlib.import_module("mavos." + mod)
        except ImportError:
            continue
        try:
            data = getattr(m, fn)()
            done[name] = "ok"
        except Exception as e:  # une source en panne ne bloque pas les autres
            data = {"error": f"{type(e).__name__}: {e}"}
            done[name] = data["error"]
        core.save_json(f"{STATE}/{name}.json", data, mode=0o640, group="mavos-admin")
    return done


def token():
    t = (core.read(TOKEN) or "").strip()
    if len(t) < 32:
        raise core.MavosError("jeton absent : sudo mavos console token --new")
    return t


def payload(name):
    """Données d'une route /api/v1/<name> ; None si la route n'existe pas."""
    if name == "history":
        return {"metrics": core.read_jsonl(f"{STATE}/metrics.jsonl"), "audits": core.read_jsonl("/var/lib/mavos/security/history.jsonl", 90)}
    if name == "catalog":
        return catalog_state()
    if name in SOURCES or name == "security":
        return core.load_json(f"{STATE}/{name}.json", {"missing": True})
    if name == "info":
        rel = dict(l.split("=", 1) for l in (core.read("/etc/os-release") or "").splitlines() if "=" in l)
        return {"host": os.uname().nodename, "os": rel.get("PRETTY_NAME", "").strip('"'), "edition": (core.read("/etc/mavos/edition") or "").strip(),
                "profile": core.load_json("/etc/mavos/profile.json", {}).get("profile")}
    return None


def catalog_state():
    """Lit la base dpkg directement : le serveur ne lance aucun processus."""
    pk, name = {}, None
    status = False
    for l in (core.read("/var/lib/dpkg/status") or "").splitlines():
        if l.startswith("Package: "):
            name, status = l[9:], False
        elif l == "Status: install ok installed":
            status = True
        elif l.startswith("Version: ") and status:
            pk[name] = l[9:]
    out = []
    for t in core.catalog()["tools"]:
        n = t.get("packages", [])
        ok = all(p in pk for p in n) if n else any(core.have(c) for c in t.get("commands", []))
        out.append({**t, "installed": ok, "version": pk.get(n[0]) if n and ok else None})
    return out


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "MavOS"
    sys_version = ""
    sessions = {}
    failures = []

    def setup(self):
        self.timeout = 15
        super().setup()

    def log_message(self, fmt, *args):
        pass

    def reply(self, code, body=b"", ctype="application/json", extra=()):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", ctype + "; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                     ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
                      "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"), *extra):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def host_ok(self):
        """Refuse un Host étranger : bloque le « DNS rebinding » depuis un site web."""
        host = self.headers.get("Host", "").rsplit(":", 1)[0]
        return host in ("127.0.0.1", "localhost", "[::1]")

    def authed(self):
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return hmac.compare_digest(auth[7:].encode(), token().encode())
        try:
            c = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        except http.cookies.CookieError:
            return False
        s = c.get("mavos_session")
        return bool(s) and self.sessions.get(hashlib.sha256(s.value.encode()).hexdigest(), 0) > time.time()

    def do_GET(self):
        if not self.host_ok():
            return self.reply(421, {"error": "hôte refusé"})
        p = self.path.split("?")[0]
        if p.startswith("/api/v1/"):
            try:
                if not self.authed():
                    return self.reply(401, {"error": "authentification requise"})
                data = payload(p[8:])
            except (core.MavosError, OSError) as e:
                return self.reply(503, {"error": str(e)})
            return self.reply(200, data) if data is not None else self.reply(404, {"error": "route inconnue"})
        name = "index.html" if p == "/" else p[1:]
        if name not in self.server.files:
            return self.reply(404, {"error": "introuvable"})
        with open(self.server.files[name], "rb") as f:
            self.reply(200, f.read(), TYPES[os.path.splitext(name)[1]])

    do_HEAD = do_GET

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.host_ok() or (origin and origin.split("://")[-1] != self.headers.get("Host")):
            return self.reply(403, {"error": "origine refusée"})
        if self.path != "/api/v1/login":
            return self.reply(404, {"error": "route inconnue"})
        now = time.time()
        Handler.failures = [t for t in self.failures if now - t < 60]
        if len(self.failures) >= 10:
            return self.reply(429, {"error": "trop d'essais, patientez une minute"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            given = json.loads(self.rfile.read(n) if 0 < n < 4096 else b"{}").get("token", "")
            ok = isinstance(given, str) and hmac.compare_digest(given.strip().encode(), token().encode())
        except (ValueError, AttributeError):
            ok = False
        except (core.MavosError, OSError) as e:
            return self.reply(503, {"error": str(e)})
        if not ok:
            self.failures.append(now)
            return self.reply(401, {"error": "jeton refusé"})
        sid = secrets.token_urlsafe(32)
        for k in [k for k, v in self.sessions.items() if v < now]:
            del self.sessions[k]
        self.sessions[hashlib.sha256(sid.encode()).hexdigest()] = now + 8 * 3600
        self.reply(200, {"ok": True}, extra=[("Set-Cookie", f"mavos_session={sid}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800")])


def make_server(port=PORT, web=WEB):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    srv.files = {f: os.path.join(web, f) for f in os.listdir(web) if os.path.splitext(f)[1] in TYPES}
    return srv


def cmd_serve(a):
    token()
    make_server(a.port).serve_forever()


def cmd_collect(a):
    core.need_root()
    return collect()


def cmd_token(a):
    if a.ensure and os.path.exists(core.path(TOKEN)) and os.path.getsize(core.path(TOKEN)):
        return
    if a.new or a.ensure:
        core.need_root()
        core.write(TOKEN, secrets.token_urlsafe(32) + "\n", mode=0o640, group="mavos-admin")
        if a.ensure:  # appelé par le service lui-même : ni redémarrage ni jeton dans le journal
            return
        core.run(["systemctl", "try-restart", "mavos-console.service"])
    print(token())


def cmd_open(a):
    """Le jeton passe dans le fragment (#) : il n'est jamais envoyé ni journalisé."""
    f = core.path(TOKEN)
    try:
        if os.path.exists(f) and not os.access(f, os.R_OK):
            raise core.MavosError("réservé au groupe mavos-admin : sudo mavos users admin NOM on, puis rouvrez la session")
        t = token()
    except core.MavosError as e:
        # Lancé depuis une icône, le terminal n'existe pas : l'erreur doit se voir quand même
        if not sys.stderr.isatty() and shutil.which("kdialog"):
            core.interactive(["kdialog", "--title", "MavOS Center", "--error", str(e)])
        raise
    return core.interactive(["xdg-open", f"http://127.0.0.1:{PORT}/#token={t}"])


def register(p):
    s = p.add_subparsers(required=True, metavar="ACTION")
    s.add_parser("open", help="ouvrir dans le navigateur").set_defaults(func=cmd_open)
    s.add_parser("collect", help="actualiser les données").set_defaults(func=cmd_collect)
    x = s.add_parser("serve", help="lancer le serveur (géré par systemd)")
    x.add_argument("--port", type=int, default=PORT)
    x.set_defaults(func=cmd_serve)
    x = s.add_parser("token", help="afficher le jeton d'accès")
    x.add_argument("--new", action="store_true", help="le remplacer")
    x.add_argument("--ensure", action="store_true", help="le créer s'il manque, sans l'afficher")
    x.set_defaults(func=cmd_token)
