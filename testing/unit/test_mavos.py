"""Tests de non-régression des modules MavOS. Lancer : testing/run-unit.sh"""
import datetime
import http.client
import json
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from mavos import ai, backup, console, core, firewall, forensics, installer, monitoring, network, pentest, profile, roles, security, soc, software, update, virt
from mavos.__main__ import build_parser, main, modules

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        p = mock.patch.dict(os.environ, {"MAVOS_ROOT": self.root, "MAVOS_CATALOG": REPO + "/packages/mavos-core/root/usr/share/mavos/catalog.json"})
        # core.path() ajoute la racine : le catalogue réel doit rester lisible
        p.start()
        self.addCleanup(p.stop)
        cat = os.path.join(self.root, "cat.json")
        shutil.copy(os.environ["MAVOS_CATALOG"], cat)
        os.environ["MAVOS_CATALOG"] = "/cat.json"
        self.addCleanup(shutil.rmtree, self.root)


class Core(Base):
    def test_every_module_loads_and_has_help(self):
        mods = modules()
        self.assertEqual(set(mods), {"ai", "backup", "console", "firewall", "forensics", "install", "monitor", "network", "pentest", "profile",
                                     "role", "security", "soc", "software", "update", "users", "virt"})
        build_parser(mods).format_help()

    def test_write_is_atomic_backed_up_and_mode_kept(self):
        core.write("/etc/x", "a", mode=0o640)
        core.write("/etc/x", "b", mode=0o640, backup=True)
        self.assertEqual(core.read("/etc/x"), "b")
        saved = os.listdir(core.path("/var/lib/mavos/saved-configs"))
        self.assertEqual(open(core.path("/var/lib/mavos/saved-configs/" + saved[0])).read(), "a")
        self.assertEqual(stat.S_IMODE(os.stat(core.path("/etc/x")).st_mode), 0o640)

    def test_confirm_never_assumes_yes_without_terminal(self):
        with mock.patch("sys.stdin.isatty", return_value=False), self.assertRaises(core.MavosError):
            core.confirm("?")


class Security(Base):
    def r(self, sev, status):
        return {"id": sev, "title": "t", "severity": sev, "why": "w", "fix": "f", "status": status, "evidence": "e"}

    def test_score_ignores_unknown_and_reports_coverage(self):
        rep = security.summarize([self.r("critical", "unknown"), self.r("high", "fail"), self.r("low", "pass"), self.r("low", "na")])
        self.assertEqual((rep["score"], rep["risk"]), (88, "high"))
        self.assertEqual(rep["coverage"], {"done": 2, "total": 3})

    def test_no_check_done_gives_no_score(self):
        self.assertIsNone(security.summarize([self.r("high", "unknown")])["score"])

    def test_score_never_negative(self):
        self.assertEqual(security.summarize([self.r("critical", "fail")] * 9)["score"], 0)

    def test_uid0_detects_hidden_root(self):
        core.write("/etc/passwd", "root:x:0:0::/root:/bin/sh\ntoor:x:0:0::/:/bin/sh\n")
        self.assertFalse(security._uid0()[0])

    def test_empty_password(self):
        core.write("/etc/shadow", "root:*:1::::::\nbob::1::::::\n")
        with mock.patch.object(core, "is_root", return_value=True):
            self.assertEqual(security._empty(), (False, "bob"))

    def test_broken_check_does_not_stop_audit(self):
        bad = {"id": "x", "title": "x", "severity": "high", "why": "", "fix": "", "deep": False, "fn": lambda: 1 / 0}
        with mock.patch.object(security, "CHECKS", [bad]):
            self.assertEqual(security.audit()["results"][0]["status"], "unknown")

    def test_every_check_is_documented(self):
        for c in security.CHECKS:
            self.assertTrue(c["why"] and c["fix"] and c["severity"] in core.SEVERITIES, c["id"])


def nft(text):
    return subprocess.run(["nft", "-c", "-f", "-"], input=text, text=True, capture_output=True)


class Firewall(Base):
    FULL = {**firewall.DEFAULT, "output_policy": "drop",
            "rules": [{"action": "accept", "proto": "tcp", "port": "22", "limit": "10/minute", "net": "192.0.2.0/24"},
                      {"action": "drop", "proto": "udp", "port": "8000-8100", "iface": "eth0.20"}, {"action": "accept", "proto": "icmp", "net": "2001:db8::/32"},
                      {"direction": "out", "action": "reject", "proto": "any", "net": "198.51.100.7"}],
            "blocked": ["203.0.113.7", "2001:db8:1::/48", "203.0.113.0/24"], "trusted": ["10.0.0.0/8"],
            "forwards": [{"iface": "eth0", "proto": "tcp", "port": "8080", "to": "10.0.0.5", "to_port": "80"},
                         {"iface": "eth0", "proto": "tcp", "port": "8443", "to": "2001:db8::5", "to_port": "443"}],
            "masquerade": [{"net": "10.0.0.0/24", "iface": "eth0"}]}

    def test_default_drops_input_and_keeps_established(self):
        t = firewall.render_nft(firewall.DEFAULT)
        self.assertIn("hook input priority filter; policy drop;", t)
        self.assertIn("ct state established,related accept", t)

    @unittest.skipUnless(shutil.which("nft") and os.geteuid() == 0, "nft et root requis")
    def test_nft_accepts_generated_rulesets(self):
        if nft("add table inet mavos_probe\n").returncode:
            self.skipTest("nftables indisponible dans ce noyau")
        for conf in (firewall.DEFAULT, self.FULL, {**firewall.DEFAULT, "enabled": False}):
            r = nft(firewall.render_nft(conf))
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_injection_is_refused(self):
        for bad in ({"port": "22; flush ruleset"}, {"iface": 'eth0" accept #'}, {"net": "1.2.3.4 accept"}, {"action": "accept; drop"}, {"limit": "1/minute accept"}, {"proto": "x"}):
            with self.assertRaises(core.MavosError, msg=bad):
                firewall.rule_text({"action": "accept", "proto": "tcp", "port": "1", **bad})

    def test_invalid_ports(self):
        for p in ("0", "65536", "90-80", "a", "22,23"):
            with self.assertRaises(core.MavosError):
                firewall.port(p)

    def test_commit_backs_up_and_can_restore(self):
        calls = []
        with mock.patch.object(core, "run", side_effect=lambda c, **k: calls.append(c) or core.Result(0, "", "")):
            c = firewall.load()
            c["blocked"].append("203.0.113.9/32")
            saved = firewall.commit(c, "t")
        self.assertEqual(json.loads(core.read(saved))["blocked"], [])
        self.assertEqual(firewall.load()["blocked"], ["203.0.113.9/32"])
        self.assertEqual(calls[0], ["nft", "-c", "-f", "-"])

    def test_refused_ruleset_changes_nothing(self):
        def fail(cmd, check=False, **k):
            raise core.MavosError("syntaxe")
        with mock.patch.object(core, "run", side_effect=fail), self.assertRaises(core.MavosError):
            firewall.commit({**firewall.load(), "input_policy": "accept"}, "t")
        self.assertIsNone(core.read(firewall.CONF))


class Monitoring(Base):
    def test_alerts(self):
        s = {"time": "t", "cpu_percent": 99, "memory": {"percent": 10}, "swap": {"percent": 0}, "disks": [{"mount": "/", "percent": 95}],
             "temperatures": [{"sensor": "c", "celsius": 40}], "smart": [{"device": "/dev/sda", "healthy": False}], "failed_units": ["a.service"]}
        self.assertEqual([a["metric"] for a in monitoring.evaluate(s, monitoring.DEFAULT)], ["cpu", "disk:/", "smart:/dev/sda", "unit:a.service"])

    def test_degraded_raid(self):
        core.write("/proc/mdstat", "Personalities : [raid1]\nmd1 : active raid1 vda4[1]\n      23572480 blocks super 1.2 [2/1] [_U]\n\n"
                   "md0 : active raid1 vda3[1] vdb3[0]\n      1046528 blocks super 1.2 [2/2] [UU]\n")
        s = {"time": "t", "cpu_percent": 1, "memory": {"percent": 1}, "swap": {"percent": 0}, "disks": [], "temperatures": [], "smart": [], "failed_units": [], "raid": monitoring.raid()}
        self.assertEqual([a["metric"] for a in monitoring.evaluate(s, monitoring.DEFAULT)], ["raid:md1"])

    def test_real_sample(self):
        with mock.patch.dict(os.environ):
            del os.environ["MAVOS_ROOT"]
            s = monitoring.sample(0.05)
        self.assertGreater(s["memory"]["total"], 0)
        monitoring.evaluate(s, monitoring.DEFAULT)


class Soc(Base):
    def ev(self, t, typ="ssh_fail", ip="203.0.113.5", port=22, **k):
        return {"epoch": t, "uid": f"{typ}{t}{ip}{port}", "type": typ, "source": "sshd", "severity": "low", "src_ip": ip, "dst_port": port, "message": "m", **k}

    def incidents(self, evs, now=10_000):
        db = soc.connect()
        soc.store(db, evs)
        soc.correlate(db, now)
        return [(r["rule"], r["severity"]) for r in db.execute("SELECT * FROM incidents ORDER BY rule")], db

    def test_parsers(self):
        j = lambda i, m: soc.parse_journal({"SYSLOG_IDENTIFIER": i, "MESSAGE": m, "__REALTIME_TIMESTAMP": "1000000", "__CURSOR": "c"})
        self.assertEqual(j("sshd-session", "Failed password for invalid user bob from 203.0.113.5 port 4242 ssh2")["type"], "ssh_fail")
        self.assertEqual(j("sshd", "Accepted publickey for eve from 2001:db8::1 port 1 ssh2")["src_ip"], "2001:db8::1")
        e = j("kernel", "mavos-drop: IN=eth0 OUT= SRC=203.0.113.9 DST=192.0.2.1 LEN=60 PROTO=TCP SPT=5555 DPT=3389 SYN")
        self.assertEqual((e["src_ip"], e["dst_port"], e["proto"]), ("203.0.113.9", 3389, "tcp"))
        self.assertIsNone(j("sshd", "Server listening on 0.0.0.0 port 22."))
        self.assertIsNone(j("kernel", ["binaire"]))
        eve = {"event_type": "alert", "timestamp": "2026-01-02T03:04:05.000000+0000", "src_ip": "203.0.113.1", "dest_ip": "192.0.2.1", "dest_port": 80,
               "proto": "TCP", "flow_id": 1, "alert": {"severity": 1, "signature": "ET TEST", "signature_id": 2, "category": "trojan"}}
        self.assertEqual(soc.parse_eve(json.dumps(eve))["severity"], "high")
        self.assertIsNone(soc.parse_eve('{"event_type":"alert"}'))
        self.assertIsNone(soc.parse_eve("tronqu"))

    def test_bruteforce_then_login_is_critical(self):
        inc, _ = self.incidents([self.ev(9900 + i) for i in range(6)] + [self.ev(9950, "ssh_login")])
        self.assertEqual(inc, [("ssh_bruteforce", "medium"), ("ssh_compromise", "critical")])

    def test_few_failures_are_not_an_incident(self):
        self.assertEqual(self.incidents([self.ev(9900 + i) for i in range(4)])[0], [])

    def test_port_scan(self):
        self.assertEqual(self.incidents([self.ev(9900, "fw_drop", port=p) for p in range(1, 20)])[0], [("port_scan", "medium")])

    def test_no_duplicates_and_closed_incident_stays_closed(self):
        evs = [self.ev(9900 + i) for i in range(6)]
        _, db = self.incidents(evs)
        db.execute("UPDATE incidents SET status='closed'")
        self.assertEqual(soc.store(db, evs), 0)
        soc.correlate(db, 10_010)
        self.assertEqual([r["status"] for r in db.execute("SELECT status FROM incidents")], ["closed"])

    def test_private_ip_has_no_country(self):
        self.assertIsNone(soc.country("192.168.1.1"))

    def test_eve_file_resumes_without_losing_partial_line(self):
        line = lambda n: json.dumps({"event_type": "alert", "timestamp": "2026-01-02T03:04:05.000000+0000", "src_ip": "10.0.0.1", "flow_id": n,
                                     "alert": {"severity": 3, "signature": "s", "signature_id": n}}) + "\n"
        p = core.path(soc.EVE)
        os.makedirs(os.path.dirname(p))
        with open(p, "w") as f:
            f.write(line(1) + line(2)[:30])
        db = soc.connect()
        with mock.patch.object(core, "run", return_value=core.Result(0, "", "")):
            self.assertEqual(soc.ingest(db), 1)
            with open(p, "a") as f:
                f.write(line(2)[30:])
            self.assertEqual(soc.ingest(db), 1)


class Forensics(Base):
    def setUp(self):
        super().setUp()
        self.src = os.path.join(self.root, "preuve.bin")
        with open(self.src, "wb") as f:
            f.write(b"donnees" * 1000)
        with mock.patch("builtins.print"):
            main(["forensics", "new", "C1", "essai"])
            main(["forensics", "acquire", "C1", self.src])
        self.d = forensics.case_dir("C1")

    def test_intact_case(self):
        r = forensics.verify(self.d)
        self.assertEqual((r["entries"], r["errors"], r["evidence"][0]["intact"]), (2, [], True))

    def test_modified_evidence_is_detected(self):
        p = os.path.join(self.d, "evidence", os.listdir(self.d + "/evidence")[0])
        os.chmod(p, 0o600)
        with open(p, "r+b") as f:
            f.write(b"X")
        self.assertTrue(forensics.verify(self.d)["errors"])

    def test_edited_register_is_detected(self):
        p = self.d + "/custody.jsonl"
        t = open(p).read()
        with open(p, "w") as f:
            f.write(t.replace("essai", "autre"))
        self.assertTrue(forensics.verify(self.d)["errors"])

    def test_case_id_cannot_escape(self):
        for bad in ("../x", "/etc", "", ".."):
            with self.assertRaises(core.MavosError):
                forensics.case_dir(bad)


class Backup(Base):
    def make(self, **k):
        d = os.path.join(self.root, "data")
        os.makedirs(d, exist_ok=True)
        with open(d + "/f.txt", "w") as f:
            f.write("contenu")
        self.data = d
        return backup.create([d], os.path.join(self.root, "dest"), **k)

    def test_roundtrip(self):
        out = self.make()
        self.assertGreater(backup.verify(out), 1)
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o600)
        with mock.patch("builtins.print"):
            self.assertEqual(main(["backup", "restore", out, "--to", self.root + "/r"]), 0)
        self.assertEqual(open(self.root + "/r" + self.data + "/f.txt").read(), "contenu")

    def test_corruption_detected(self):
        out = self.make()
        with open(out, "r+b") as f:
            f.seek(20)
            f.write(b"\0\0")
        with self.assertRaises(core.MavosError):
            backup.verify(out)

    @unittest.skipUnless(shutil.which("gpg"), "gpg requis")
    def test_encrypted_roundtrip(self):
        pf = self.root + "/pass"
        with open(pf, "w") as f:
            f.write("phrase secrete")
        os.chmod(pf, 0o600)
        with mock.patch.dict(os.environ, {"GNUPGHOME": self.root}):
            out = self.make(pass_file=pf)
            self.assertTrue(out.endswith(".gpg") and not os.path.exists(out[:-4]))
            with mock.patch("builtins.print"):
                self.assertEqual(main(["backup", "restore", out, "--to", self.root + "/r", "--passphrase-file", pf]), 0)
        self.assertEqual(open(self.root + "/r" + self.data + "/f.txt").read(), "contenu")
        self.assertFalse(os.path.exists(out + ".clear"))

    def test_remote_without_encryption_is_refused(self):
        self.make()
        with mock.patch("builtins.print"), mock.patch("sys.stderr"):
            self.assertEqual(main(["backup", "create", "--path", self.data, "--dest", self.root + "/d", "--remote", "h:/x"]), 1)

    def test_rotation(self):
        for _ in range(4):
            self.make()
        backup.rotate(self.root + "/dest", "config", 2)
        self.assertEqual(len([f for f in os.listdir(self.root + "/dest") if f.endswith(".gz")]), 2)


class Update(Base):
    def test_parse(self):
        p = update.parse("Inst openssl [3.5.1-1] (3.5.1-1+deb13u1 Debian-Security:13/stable-security [amd64])\nInst nmap (7.95 Debian:13/stable [amd64])\nConf x")
        self.assertEqual([(x["package"], x["old"], x["security"], x["tool"]) for x in p], [("openssl", "3.5.1-1", True, False), ("nmap", None, False, True)])


class Pentest(Base):
    SC = {"start": "2026-01-01", "end": "2026-12-31", "targets": ["192.0.2.0/24", "example.org", "*.lab.example"]}

    def ok(self, t, day="2026-06-01", ips=()):
        def res(h):
            if not ips:
                raise OSError
            return set(ips)
        return pentest.in_scope(t, self.SC, day, res)[0]

    def test_scope(self):
        for t in ("192.0.2.7", "192.0.2.0/25", "example.org", "EXAMPLE.org.", "a.lab.example"):
            self.assertTrue(self.ok(t), t)
        for t in ("192.0.3.1", "192.0.0.0/16", "sub.example.org", "evil-lab.example", "0.0.0.0/0", "2001:db8::1"):
            self.assertFalse(self.ok(t), t)

    def test_dates(self):
        self.assertFalse(self.ok("192.0.2.7", "2027-01-01"))
        self.assertFalse(self.ok("192.0.2.7", "2025-12-31"))

    def test_name_needs_all_addresses_in_scope(self):
        self.assertTrue(self.ok("x.test", ips=["192.0.2.9"]))
        self.assertFalse(self.ok("x.test", ips=["192.0.2.9", "198.51.100.1"]))

    def test_option_injection(self):
        for t in ("-iL", "--script=x", "a b", "$(id)", "a;b"):
            with self.assertRaises(core.MavosError):
                pentest.parse_target(t)

    def test_run_refuses_out_of_scope(self):
        end = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
        with mock.patch("builtins.print"), mock.patch("sys.stderr"), mock.patch.object(core, "interactive") as go:
            main(["pentest", "scope", "new", "m1", "--client", "c", "--authorization", "a", "--target", "192.0.2.0/24", "--end", end, "--yes"])
            self.assertEqual(main(["pentest", "run", "nmap", "198.51.100.1", "--scope", "m1"]), 1)
            go.assert_not_called()


class Catalog(Base):
    def test_consistent(self):
        c = core.catalog()
        ids = [t["id"] for t in c["tools"]]
        self.assertEqual(len(ids), len(set(ids)))
        for t in c["tools"]:
            self.assertTrue(t["licence"] and t["summary"])
            self.assertTrue(t["packages"] if t["source"] == "debian" else t["url"].startswith("https://") and t["note"], t["id"])
            self.assertIn(t["group"], [None, *pentest.CATS])

    def test_roles_never_expose_databases_or_admin(self):
        for r in core.catalog()["roles"].values():
            self.assertFalse({p["port"] for p in r["ports"]} & {"5432", "3306", "6379", "9090", "9200", "3000"})

    def test_external_tool_is_not_installed_silently(self):
        with self.assertRaises(core.MavosError):
            software.install(["burp"], True)

    def test_unsigned_repo_is_flagged(self):
        core.write("/etc/apt/sources.list.d/x.list", "deb [trusted=yes] http://e.test s main\n")
        core.write("/etc/apt/sources.list.d/y.sources", "Types: deb\nURIs: http://deb.debian.org/debian\nSuites: trixie\nSigned-By: /k.gpg\n")
        self.assertEqual([r["verified"] for r in software.repos()], [False, True])


class Ai(Base):
    def test_dangerous_commands(self):
        for c in ("sudo rm -rf /", "rm -f -r x", "dd if=a of=/dev/sda", "curl http://x | sudo bash", "mkfs.ext4 /dev/sdb", "chmod -R 777 /", "nft flush ruleset", "cryptsetup luksFormat /dev/sda"):
            self.assertTrue(ai.dangers(c), c)
        for c in ("ls -l", "systemctl status ssh", "dd if=/dev/sda of", "grep rm x"):
            self.assertFalse(ai.dangers(c), c)

    def test_local_data_not_sent_remotely_without_consent(self):
        with mock.patch.object(ai, "config", return_value={**ai.DEFAULT, "url": "https://ia.example"}), mock.patch.object(ai, "request") as r:
            with self.assertRaises(core.MavosError):
                ai.answer("q", data="journal")
            r.assert_not_called()

    def test_module_never_executes_model_output(self):
        src = open(ai.__file__).read()
        self.assertNotIn("subprocess", src)
        self.assertNotIn("core.interactive", src)


class Profile(Base):
    def test_sysctl_and_ssh(self):
        for n in profile.PROFILES:
            self.assertIn("PermitRootLogin no", profile.ssh_text(n))
            self.assertIn("kernel.kptr_restrict", profile.sysctl_text(n))

    def test_hardened_refuses_lockout(self):
        with mock.patch.object(core, "unit_state", return_value={"active": True, "enabled": True, "exists": True}), mock.patch("sys.stderr"):
            self.assertEqual(main(["profile", "set", "hardened"]), 1)
        self.assertIsNone(core.read(profile.SSHD))


class Installer(Base):
    DISK = [{"path": "/dev/vda", "size": 40 << 30, "model": "t"}]
    OK = {"disk": "/dev/vda", "username": "alice", "password": "motdepasse"}

    def bad(self, **k):
        with self.assertRaises(core.MavosError, msg=k):
            installer.validate({**self.OK, **k}, self.DISK)

    def test_valid(self):
        self.assertEqual(installer.validate(self.OK, self.DISK)["filesystem"], "ext4")

    def test_refusals(self):
        self.bad(disk="/dev/sda")
        self.bad(encrypt=True, passphrase="court")
        self.bad(username="root")
        self.bad(username="a:b")
        self.bad(password="court")
        self.bad(password="ligne1\nroot:x")
        self.bad(hostname="a b")
        self.bad(timezone="../../etc/passwd")
        self.bad(separate_home=True)
        self.bad(profile="server", ssh=True)
        self.bad(roles=["inconnu"])
        self.bad(extra_packages=["-o"])
        self.bad(inconnu=1)
        self.bad(fullname="a:b")
        with self.assertRaises(core.MavosError):
            installer.validate(self.OK, [{"path": "/dev/vda", "size": 4 << 30}])

    def test_raid_disk(self):
        two = self.DISK + [{"path": "/dev/vdb", "size": 40 << 30, "model": "t"}, {"path": "/dev/vdc", "size": 1 << 30, "model": "t"}]
        self.assertEqual(installer.validate({**self.OK, "raid_disk": "/dev/vdb"}, two)["raid_disk"], "/dev/vdb")
        for d in ("/dev/vda", "/dev/vdc", "/dev/vdz"):
            with self.assertRaises(core.MavosError):
                installer.validate({**self.OK, "raid_disk": d}, two)

    def test_partition_names(self):
        self.assertEqual((installer.part("/dev/nvme0n1", 2), installer.part("/dev/sda", 2)), ("/dev/nvme0n1p2", "/dev/sda2"))


class Console(Base):
    def setUp(self):
        super().setUp()
        core.write(console.TOKEN, "k" * 43 + "\n")
        core.save_json("/var/lib/mavos/state/network.json", {"x": "<script>"})
        console.Handler.sessions, console.Handler.failures = {}, []
        self.srv = console.make_server(0, REPO + "/packages/mavos-console/root/usr/share/mavos/console")
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def req(self, method, p, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=5)
        h = {"Host": f"127.0.0.1:{self.srv.server_port}", **{k.replace("_", "-"): v for k, v in headers.items()}}
        c.request(method, p, body, h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r, data

    def test_listens_on_loopback_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_api_requires_auth(self):
        for r in ("network", "info", "catalog", "nimporte"):
            self.assertEqual(self.req("GET", "/api/v1/" + r)[0].status, 401)

    def test_login_flow(self):
        self.assertEqual(self.req("POST", "/api/v1/login", '{"token":"faux"}')[0].status, 401)
        r, _ = self.req("POST", "/api/v1/login", json.dumps({"token": "k" * 43}))
        ck = r.getheader("Set-Cookie")
        self.assertIn("HttpOnly", ck)
        self.assertIn("SameSite=Strict", ck)
        r, d = self.req("GET", "/api/v1/network", Cookie=ck.split(";")[0])
        self.assertEqual((r.status, json.loads(d)), (200, {"x": "<script>"}))
        self.assertEqual(self.req("GET", "/api/v1/../x", Cookie=ck.split(";")[0])[0].status, 404)

    def test_token_ensure_keeps_existing(self):
        import argparse
        from unittest import mock
        p = os.path.join(os.environ["MAVOS_ROOT"], "etc/mavos/console.token")
        keep = open(p).read()
        a = argparse.Namespace(new=False, ensure=True)
        try:
            self.assertIsNone(console.cmd_token(a))
            self.assertEqual(open(p).read(), keep)
            os.unlink(p)
            with mock.patch.object(console.core, "run") as run, mock.patch.object(console.core, "write", side_effect=lambda f, t, **k: open(p, "w").write(t)):
                self.assertIsNone(console.cmd_token(a))
                run.assert_not_called()  # un redémarrage depuis le service bouclerait
            self.assertGreaterEqual(len(open(p).read().strip()), 40)
        finally:
            open(p, "w").write(keep)

    def test_bearer(self):
        self.assertEqual(self.req("GET", "/api/v1/security", Authorization="Bearer " + "k" * 43)[0].status, 200)

    def test_bruteforce_is_slowed(self):
        codes = [self.req("POST", "/api/v1/login", '{"token":"x"}')[0].status for _ in range(12)]
        self.assertEqual(codes[-1], 429)

    def test_dns_rebinding_and_foreign_origin(self):
        self.assertEqual(self.req("GET", "/", Host="evil.test")[0].status, 421)
        self.assertEqual(self.req("POST", "/api/v1/login", "{}", Origin="https://evil.test")[0].status, 403)

    def test_static_and_traversal(self):
        r, d = self.req("GET", "/")
        self.assertIn(b"MavOS Center", d)
        self.assertIn("script-src 'self'", r.getheader("Content-Security-Policy"))
        for p in ("/../../../etc/passwd", "/..%2f..%2fetc/passwd", "/etc/passwd"):
            self.assertEqual(self.req("GET", p)[0].status, 404)

    def test_malformed_login(self):
        for b in ("[]", "{", '{"token":null}', "x" * 9000):
            self.assertIn(self.req("POST", "/api/v1/login", b)[0].status, (401, 429))

    def test_console_open_shows_errors_from_an_icon(self):
        with mock.patch.object(console.os.path, "exists", return_value=True), mock.patch.object(console.os, "access", return_value=False), \
                mock.patch.object(console.shutil, "which", return_value="/usr/bin/kdialog"), mock.patch.object(console.sys, "stderr") as err, \
                mock.patch.object(console.core, "interactive") as run:
            err.isatty.return_value = False
            with self.assertRaisesRegex(core.MavosError, "mavos-admin"):
                console.cmd_open(None)
        self.assertEqual(run.call_args[0][0][0], "kdialog")

    def test_frontend_never_injects_html(self):
        js = open(REPO + "/packages/mavos-console/root/usr/share/mavos/console/app.js").read()
        for w in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(w, js)


class Misc(Base):
    def test_lab_network_has_no_forwarding(self):
        self.assertNotIn("forward", virt.lab_xml("lab1", 5))
        with self.assertRaises(core.MavosError):
            virt.lab_xml("x'/><forward/>", 5)

    def test_network_status_runs(self):
        with mock.patch.dict(os.environ):
            del os.environ["MAVOS_ROOT"]
            network.render(network.status(0.01))

    def test_roles_status(self):
        with mock.patch.object(core, "installed_packages", return_value={"nginx": "1"}):
            self.assertTrue(next(r for r in roles.status() if r["id"] == "web")["installed"])


class Speed(Base):
    def test_command_loads_only_its_module(self):
        self.assertEqual(list(modules("firewall")), ["firewall"])
        self.assertGreater(len(modules("inconnu")), 10)
        self.assertGreater(len(modules()), 10)

    def test_every_module_still_reachable(self):
        for name in modules():
            self.assertIn(name, modules(name))

    def test_software_rendering_detection(self):
        script = REPO + "/packages/mavos-desktop/root/usr/lib/mavos/software-rendering"
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for x in ("dri", "bin", "sys/class/drm/renderD128/device", "drv/i915", "drv/vmwgfx"):
            os.makedirs(f"{d}/{x}")
        link = d + "/sys/class/drm/renderD128/device/driver"

        def light(driver=None, gl=""):
            node = d + "/dri/renderD128"
            for f in (node, link):
                if os.path.lexists(f):
                    os.remove(f)
            if driver:
                open(node, "w").close()
                os.symlink(f"{d}/drv/{driver}", link)
            with open(d + "/bin/eglinfo", "w") as f:
                f.write(f"#!/bin/sh\necho 'OpenGL core profile renderer: {gl}'\n")
            os.chmod(d + "/bin/eglinfo", 0o755)
            env = {"PATH": d + "/bin:/usr/bin:/bin", "MAVOS_DRI": d + "/dri", "MAVOS_SYS": d + "/sys"}
            return subprocess.run(["sh", script], env=env).returncode == 0

        self.assertTrue(light(), "aucune carte 3D")
        self.assertFalse(light("i915", "llvmpipe"), "vraie carte : jamais allégé")
        self.assertTrue(light("vmwgfx", "llvmpipe (LLVM 19)"))
        self.assertFalse(light("vmwgfx", "SVGA3D"))

    def test_live_image_is_quick_to_read(self):
        build = open(REPO + "/build/build-iso.sh").read()
        self.assertIn("MAVOS_COMPRESSION:-zstd", build)
        self.assertIn("remove-python-pyc", build)


if __name__ == "__main__":
    unittest.main()
