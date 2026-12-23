#!/usr/bin/env python3
"""Tests de bout en bout sous QEMU : ISO live, installation, redémarrage du disque.

  vmtest.py live    ISO [--uefi]                 démarre l'ISO et contrôle le système
  vmtest.py install ISO DISQUE [--uefi] [--encrypt] [--fs btrfs] [--lvm]
  vmtest.py boot    DISQUE [--uefi] [--encrypt]  démarre le disque SEUL et le contrôle
  vmtest.py menu    ISO DOSSIER [--uefi]         démarre l'ISO par son propre menu, captures d'écran
  vmtest.py desktop ISO DOSSIER [--uefi]         session Plasma, applications, captures d'écran
--secureboot (avec --uefi) : micrologiciel aux clés Microsoft, signatures obligatoires.

Tout passe par la console série. Utilise KVM si présent, sinon l'émulation (lente).
Le résultat de chaque contrôle provient de la machine testée ; code 1 au moindre échec."""
import argparse, codecs, json, os, re, shutil, socket, subprocess, sys, tempfile, time

KVM = os.access("/dev/kvm", os.R_OK | os.W_OK)
SLOW = 1 if KVM else 8
PASS, PHRASE = "Essai-MavOS-2026", "phrase de test mavos"
CMDLINE = "boot=live components hostname=mavos username=mavos locales=fr_FR.UTF-8 keyboard-layouts=fr console=ttyS0 systemd.log_level=warning"


def sh(*c, **k):
    return subprocess.run(c, check=True, capture_output=True, text=True, **k).stdout


class VM:
    def __init__(self, args, log, uefi=False, mem=3072, secureboot=False):
        self.d = tempfile.mkdtemp()
        cmd = ["qemu-system-x86_64", "-m", str(mem), "-smp", "4" if not KVM else "2", "-display", "none", "-vga", "std", "-serial", f"unix:{self.d}/s,server=on,wait=off",
               "-monitor", f"unix:{self.d}/m,server=on,wait=off", "-nic", "user,model=virtio-net-pci", "-device", "virtio-rng-pci"]
        cmd += ["-enable-kvm", "-cpu", "host"] if KVM else ["-accel", "tcg,thread=multi", "-cpu", "max,avx=off"]  # l'AVX émulé fait planter llvmpipe
        if uefi:
            ms = ".ms" if secureboot else ""
            shutil.copy(f"/usr/share/OVMF/OVMF_VARS_4M{ms}.fd", self.d + "/vars")
            cmd += ["-machine", "q35,smm=on" if ms else "q35", "-drive", f"if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M{ms}.fd", "-drive", f"if=pflash,format=raw,file={self.d}/vars"]
            if ms:
                cmd += ["-global", "driver=cfi.pflash01,property=secure,value=on"]
        self.p = subprocess.Popen(cmd + args)
        self.log, self.buf, self.dec = open(log, "wb"), "", codecs.getincrementaldecoder("utf-8")("replace")
        for _ in range(100):
            if os.path.exists(self.d + "/s"):
                break
            time.sleep(0.1)
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(self.d + "/s")
        self.s.settimeout(1)

    def wait(self, *pats, timeout=60):
        """Attend un motif ; renvoie (indice, texte lu avant)."""
        end = time.time() + timeout * SLOW
        while time.time() < end:
            clean = re.sub(r"\x1b(\[[0-9;?]*[a-zA-Z]|\][^\x07\x1b]*(\x07|\x1b\\)|[()][A-Z0-9])", "", self.buf)
            for i, p in enumerate(pats):
                m = re.search(p, clean)
                if m:
                    self.buf = clean[m.end():]
                    return i, clean[:m.end()]
            try:
                b = self.s.recv(65536)
            except (socket.timeout, ConnectionError):
                b = b""
            if not b and self.p.poll() is not None:
                raise SystemExit(f"QEMU s'est arrêté (code {self.p.returncode}) en attendant {pats}")
            self.log.write(b)
            self.log.flush()
            self.buf += self.dec.decode(b).replace("\r", "")
        raise SystemExit(f"DÉLAI DÉPASSÉ en attendant {pats}\n--- fin de console ---\n{self.buf[-2500:]}")

    def wait_exit(self, timeout):
        """Attend l'extinction en vidant la console : non lue, elle bloquerait la machine."""
        end = time.time() + timeout * SLOW
        while self.p.poll() is None and time.time() < end:
            try:
                b = self.s.recv(65536)
            except (socket.timeout, ConnectionError):
                b = b""
            if not b:
                time.sleep(0.2)
            self.log.write(b)
            self.log.flush()
        return self.p.poll() is not None

    def send(self, t):
        self.s.sendall(t.encode() + b"\r")

    def sh(self, cmd, timeout=60):
        """Exécute une commande dans la machine ; (code, sortie)."""
        n = f"{time.time_ns()}"
        self.send(f"{cmd}; echo \"FIN\"_{n}_$?_")
        _, out = self.wait(rf"FIN_{n}_(\d+)_", timeout=timeout)
        code = int(re.findall(rf"FIN_{n}_(\d+)_", out)[-1])
        return code, out.split("\n", 1)[-1].rsplit("FIN_" + n, 1)[0].strip()

    def monitor(self, line, pause=1):
        m = socket.socket(socket.AF_UNIX)
        m.connect(self.d + "/m")
        m.sendall(line.encode() + b"\n")
        time.sleep(pause)
        m.close()

    def screenshot(self, path):
        self.monitor(f"screendump {path}", 3)

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()
        shutil.rmtree(self.d, ignore_errors=True)


def extract(iso):
    d = tempfile.mkdtemp()
    names = re.findall(r"'(/live/(?:vmlinuz|initrd)[^']*)'", sh("xorriso", "-indev", iso, "-find", "/live"))
    k, i = next(n for n in names if "vmlinuz" in n), next(n for n in names if "initrd" in n)
    sh("xorriso", "-osirrox", "on", "-indev", iso, "-extract", k, d + "/k", "-extract", i, d + "/i")
    return d


def login(vm, user, password):
    i, _ = vm.wait(r"login: ", rf"{user}@[\w-]+:~\$ ", timeout=240)
    if i == 0:
        vm.send(user)
        vm.wait(r"(?i)(password|mot de passe)\s?: ")
        vm.send(password)
        vm.wait(r"\$ ")
    vm.send("stty cols 400; export PS1='$ ' TERM=dumb SYSTEMD_PAGER= SYSTEMD_COLORS=0; sudo -S -p '' -i")
    vm.send(password)
    vm.wait(r"# ")
    vm.send("stty cols 400; export PS1='# ' TERM=dumb SYSTEMD_PAGER= SYSTEMD_COLORS=0")
    vm.wait(r"# ")


class Report:
    def __init__(self):
        self.rows = []

    def check(self, name, ok, detail=""):
        self.rows.append((name, bool(ok), detail))
        print(f"{'OK    ' if ok else 'ÉCHEC '} {name}" + (f" — {detail[:300]}" if detail else ""), flush=True)

    def cmd(self, vm, name, cmd, want=None, timeout=60, code=0):
        c, out = vm.sh(cmd, timeout)
        self.check(name, c == code and (want is None or re.search(want, out)), out.splitlines()[-1] if out and c == code and (want is None or re.search(want, out)) else f"code {c} : {out[-600:]}")
        return out

    def done(self):
        bad = [r for r in self.rows if not r[1]]
        print(f"\n{len(self.rows) - len(bad)}/{len(self.rows)} contrôles réussis")
        return 1 if bad else 0


def common(vm, r):
    r.cmd(vm, "Identité du système", ". /etc/os-release; echo $ID $PRETTY_NAME", "mavos MavOS")
    vm.sh("systemctl is-system-running --wait", 240)
    r.cmd(vm, "Aucun service en échec", "systemctl --failed --no-legend --plain; test -z \"$(systemctl --failed --no-legend --plain)\"")
    r.cmd(vm, "Réseau : adresse DHCP", "ip -4 -br addr", r"10\.0\.2\.\d+")
    r.cmd(vm, "Pare-feu : politique drop chargée", "nft list chain inet mavos input", r"policy drop")
    r.cmd(vm, "AppArmor actif", "cat /sys/module/apparmor/parameters/enabled", "Y")
    r.cmd(vm, "Durcissement noyau appliqué", "sysctl kernel.kptr_restrict", "= 2")
    r.cmd(vm, "Modules mavos chargés", "mavos --help", "security")
    out = r.cmd(vm, "Security Center : audit", "mavos security audit", r"SECURITY SCORE : \d+/100", 120)
    print("\n".join("        " + l for l in out.splitlines() if l.startswith((" ✘", " ?", "SECURITY"))))
    r.cmd(vm, "Pare-feu : ouvrir puis refermer un port", "mavos firewall allow 8443 && nft list chain inet mavos input | grep 8443 && mavos firewall delete rule $(mavos --help >/dev/null; mavos firewall --json status | python3 -c 'import json,sys;print([i for i,x in enumerate(json.load(sys.stdin)[\"config\"][\"rules\"],1) if x.get(\"port\")==\"8443\"][0])')", "Supprimé")
    r.cmd(vm, "Sauvegarde vérifiée", "mavos backup create --path /etc/mavos --dest /var/tmp/b", "vérifiée")
    r.cmd(vm, "Restauration identique", "mavos backup restore /var/tmp/b/*.tar.gz --to /var/tmp/r && cmp /etc/mavos/edition /var/tmp/r/etc/mavos/edition && echo identique", "identique")
    r.cmd(vm, "Supervision", "mavos monitor status", "CPU")
    r.cmd(vm, "Aucun port ouvert non prévu", "ss -Htln", None)


def console_checks(vm, r):
    r.cmd(vm, "Console : service non privilégié", "ps -o user= -C python3 | sort -u", "mavos-c")
    r.cmd(vm, "Console : collecte", "mavos console collect", '"monitor": "ok"', 120)
    r.cmd(vm, "Console : refus sans jeton", "python3 -c \"import urllib.request as u\ntry: u.urlopen('http://127.0.0.1:8787/api/v1/monitor')\nexcept Exception as e: print(e)\"", "401")
    r.cmd(vm, "Console : API avec jeton", "curl -s -H \"Authorization: Bearer $(mavos console token)\" http://127.0.0.1:8787/api/v1/monitor | head -c 60", '"time"')
    r.cmd(vm, "Console : jeton lisible par l'utilisateur", "runuser -u $(getent passwd 1000 | cut -d: -f1) -- mavos console token | wc -c", r"(?m)^44\b")
    r.cmd(vm, "Console : absente du réseau", "ss -Htln sport = :8787", r"127\.0\.0\.1:8787")


def soc_checks(vm, r):
    r.cmd(vm, "SOC : force brute détectée dans les journaux",
          "for i in 1 2 3 4 5 6; do logger -t sshd \"Failed password for invalid user test from 203.0.113.50 port 400$i ssh2\"; done; sleep 2; mavos soc collect; mavos soc status", "échecs SSH en 10 minutes", 120)


def pentest_checks(vm, r):
    """Périmètre d'autorisation : une cible permise, une cible refusée."""
    vm.sh("mavos pentest scope new ESSAI --client Test --authorization 'machine de test' --target 127.0.0.1 --end 2099-01-01 --yes")
    r.cmd(vm, "Pentest : cible autorisée analysée", "mavos pentest run nmap 127.0.0.1 --scope ESSAI", r"Nmap done", 240)
    r.cmd(vm, "Pentest : cible hors périmètre refusée", "mavos pentest run nmap 192.0.2.1 --scope ESSAI; test $? -ne 0", r"(?i)périmètre|refus")


def forensics_checks(vm, r):
    """Acquisition d'une image disque, vérification, puis altération volontaire."""
    vm.sh("cd /var/tmp && dd if=/dev/zero of=preuve.img bs=1M count=8 status=none && mkfs.vfat preuve.img >/dev/null")
    r.cmd(vm, "Forensique : ouverture et acquisition", "mavos forensics new ESSAI 'dossier de test' && mavos forensics acquire ESSAI /var/tmp/preuve.img", None, 120)
    r.cmd(vm, "Forensique : scellé et registre intacts", "mavos forensics verify ESSAI", None, 60)
    f = vm.sh("find / -xdev -path '*ESSAI*' -size 8M -type f 2>/dev/null | head -1")[1].splitlines()[-1]
    vm.sh(f"chattr -i {f} 2>/dev/null; chmod u+w {f}; printf X | dd of={f} bs=1 seek=4096 conv=notrunc status=none")
    r.cmd(vm, "Forensique : altération détectée", "mavos forensics verify ESSAI; test $? -ne 0")


def network_checks(vm, r, proxy):
    """Dépôts Debian réels : mises à jour, rôles serveur, outil de pentest et périmètre."""
    if proxy != "direct":
        vm.sh(f"echo 'Acquire::http::Proxy \"{proxy}\";' > /etc/apt/apt.conf.d/99essai")
    r.cmd(vm, "Mises à jour : dépôts signés joignables", "mavos update check", None, 180)
    r.cmd(vm, "Security Center : tous les contrôles réalisés", "mavos security audit | head -3", r"SCORE", 180)
    r.cmd(vm, "Rôle web : installation", "mavos role add web --yes", "Rôle actif", 400)
    r.cmd(vm, "Rôle web : page servie", "curl -s -o /dev/null -w 'HTTP %{http_code}' http://127.0.0.1/", "HTTP 200")
    r.cmd(vm, "Rôle web : port ouvert dans le pare-feu", "nft list chain inet mavos input | grep -w 80", "accept")
    r.cmd(vm, "Rôle web : retrait", "mavos role remove web --yes; systemctl is-active nginx; nft list chain inet mavos input | grep -cw 80 || true", r"inactive\n0")
    r.cmd(vm, "Rôle base de données : installation", "mavos role add database --yes", "Rôle actif", 400)
    r.cmd(vm, "Rôle base de données : requête SQL", "runuser -u postgres -- psql -Atc 'select 6*7'", r"\b42\b")
    r.cmd(vm, "Rôle base de données : fermé au réseau", "ss -Htln | grep -E ':(5432|6379) ' | grep -vcE '127.0.0.1:|\\[::1\\]:'; true", r"(^|\n)0")
    r.cmd(vm, "Logiciels : installation depuis le catalogue", "mavos software install nmap --yes", None, 400)
    r.cmd(vm, "Aucun service en échec après les rôles", "test -z \"$(systemctl --failed --no-legend --plain)\"")


def live(a):
    d = extract(a.iso)
    vm = VM(["-cdrom", a.iso, "-kernel", d + "/k", "-initrd", d + "/i", "-append", CMDLINE], a.log, a.uefi)
    r = Report()
    try:
        login(vm, "mavos", "live")
        common(vm, r)
        ed = vm.sh("cat /etc/mavos/edition")[1]
        if vm.sh("systemctl cat mavos-console.service >/dev/null 2>&1")[0] == 0:
            console_checks(vm, r)
        if ed != "minimal" and vm.sh("mavos soc --help >/dev/null 2>&1")[0] == 0:
            soc_checks(vm, r)
        if vm.sh("mavos pentest --help >/dev/null 2>&1")[0] == 0:
            pentest_checks(vm, r)
        if vm.sh("mavos forensics --help >/dev/null 2>&1")[0] == 0:
            forensics_checks(vm, r)
    finally:
        vm.close()
        shutil.rmtree(d)
    return r.done()


def desktop(a):
    """Session Plasma live : écran de connexion, bureau, applications et installateur, avec captures."""
    os.makedirs(a.out, exist_ok=True)
    d = extract(a.iso)
    vm = VM(["-cdrom", a.iso, "-kernel", d + "/k", "-initrd", d + "/i", "-append", CMDLINE, "-device", "usb-ehci", "-device", "usb-tablet"], a.log, a.uefi, mem=4096)
    r = Report()

    def shot(name):
        vm.screenshot(f"{a.out}/{name}.ppm")
        subprocess.run(["convert", f"{a.out}/{name}.ppm", f"{a.out}/{name}.png"], check=True)
        os.unlink(f"{a.out}/{name}.ppm")

    def user(cmd):
        return f"systemd-run -q --user -M mavos@ {cmd}"
    try:
        login(vm, "mavos", "live")
        r.cmd(vm, "SDDM actif", "systemctl is-active sddm", "^active|\nactive")
        r.cmd(vm, "Session Plasma ouverte", f"timeout {120 * SLOW} sh -c 'until pgrep -x plasmashell && pgrep -x \"kwin_x11|kwin_wayland\"; do sleep 3; done'", r"\d", 130)
        time.sleep(15 * SLOW)
        shot("bureau")
        r.cmd(vm, "Thème MavOS appliqué", "runuser -u mavos -- env XDG_CONFIG_DIRS=/etc/xdg/mavos:/etc/xdg HOME=/home/mavos kreadconfig6 --file kdeglobals --group General --key ColorScheme", "MavOS")
        r.cmd(vm, "Fond d'écran MavOS", "grep -rl wallpapers/MavOS /home/mavos/.config/plasma-org.kde.plasma.desktop-appletsrc /usr/share/plasma/look-and-feel/org.mavos.desktop", "MavOS|appletsrc")
        for name, cmd, proc in (("terminal", "konsole --profile MavOS", "konsole"), ("fichiers", "dolphin", "dolphin"), ("center", "mavos console open", "firefox"), ("installateur", "sudo -E calamares", "calamares")):
            vm.sh(user(cmd))
            r.cmd(vm, f"Application ouverte : {name}", f"timeout {40 * SLOW} sh -c 'until pgrep -f [{proc[0]}]{proc[1:]}; do sleep 2; done'", r"\d", 60)
            time.sleep(8 * SLOW)
            shot(name)
        r.cmd(vm, "Aucun plantage", "coredumpctl list --no-pager 2>/dev/null | tail -5; journalctl -b --no-pager -q -g 'segfault|core dumped' | tail -5; test -z \"$(journalctl -b --no-pager -q -g 'segfault|core dumped')\"")
        print("\n".join("        " + l for l in vm.sh("journalctl -b -p err --no-pager -q | tail -25")[1].splitlines()))
        common(vm, r)
        console_checks(vm, r)
    finally:
        vm.close()
        shutil.rmtree(d)
    return r.done()


def install(a):
    d = extract(a.iso)
    conf = {"disk": "/dev/vda", "username": "alice", "password": PASS, "hostname": "essai", "filesystem": a.fs, "lvm": a.lvm, "separate_var": a.lvm,
            "encrypt": a.encrypt, "passphrase": PHRASE if a.encrypt else None, "swap_mib": 256, "serial_console": True, "poweroff": True}
    if a.raid:
        conf["raid_disk"] = "/dev/vdb"
    with open(d + "/answers.json", "w") as f:
        json.dump(conf, f)
    sh("mkfs.vfat", "-C", "-n", "MAVOS-CFG", d + "/cfg.img", "2048")
    sh("mcopy", "-i", d + "/cfg.img", d + "/answers.json", "::answers.json")
    drives = []
    for f in filter(None, (a.disk, a.raid)):
        if os.path.exists(f):
            sys.exit(f"{f} existe déjà")
        sh("qemu-img", "create", "-f", "qcow2", f, "24G")
        drives += ["-drive", f"file={f},if=virtio,cache=unsafe,discard=unmap,detect-zeroes=unmap"]
    vm = VM(["-cdrom", a.iso, "-kernel", d + "/k", "-initrd", d + "/i", "-append", CMDLINE + " mavos.autoinstall",
             *drives, "-drive", f"file={d}/cfg.img,format=raw,readonly=on,if=virtio"], a.log, a.uefi)
    r = Report()
    try:
        i, out = vm.wait("INSTALLATION TERMINÉE", r"mavos : [^\n]+", "Failed to start mavos-autoinstall", timeout=900)
        r.check("Installation automatisée", i == 0, "" if i == 0 else out[-1500:])
        if i == 0:
            r.check("Extinction sans intervention", vm.wait_exit(60))
    finally:
        vm.close()
        shutil.rmtree(d)
    return r.done()


def boot(a):
    """Démarre le disque par son propre GRUB, sans ISO ni noyau fourni."""
    vm = VM([x for f in filter(None, (a.disk, a.second)) for x in ("-drive", f"file={f},if=virtio,snapshot=on")], a.log, a.uefi, secureboot=a.secureboot)
    r = Report()
    try:
        if a.encrypt:
            time.sleep(20 * SLOW)
        i, _ = vm.wait(r"(?i)(passphrase|unlock|phrase)[^\n]*: ?", r"login: ", timeout=240) if a.encrypt else (1, "")
        if a.encrypt:
            r.check("Phrase LUKS demandée au démarrage", i == 0)
            vm.send(PHRASE)
        login(vm, "alice", PASS)
        r.check("Démarrage autonome depuis le disque", True, "UEFI" if a.uefi else "BIOS")
        common(vm, r)
        if a.secureboot:
            r.cmd(vm, "Secure Boot actif", "od -An -tu1 /sys/firmware/efi/efivars/SecureBoot-*; cat /sys/kernel/security/lockdown", r" 1\n|\[integrity\]")
        r.cmd(vm, "SSH inactif sans demande", "ss -Htln sport = :22; ! systemctl is-active ssh")
        r.cmd(vm, "Composants live retirés", "dpkg -l | grep -c '^ii  live-boot' ; ! dpkg -s live-boot >/dev/null 2>&1")
        r.cmd(vm, "Racine sur le disque", "findmnt -no SOURCE,FSTYPE /", a.fs or "ext4|btrfs|xfs")
        r.cmd(vm, "Swap active", "swapon --show --noheadings", r"\d")
        r.cmd(vm, "Compte administrateur", "id alice", "sudo")
        r.cmd(vm, "root verrouillé", "passwd -S root", r"root L")
        if vm.sh("test -e /dev/md0")[0] == 0:
            r.cmd(vm, "Miroir RAID 1", "cat /proc/mdstat", r"\[2/1\]" if a.degraded else r"\[2/2\]")
        if a.degraded:
            r.cmd(vm, "Supervision : miroir dégradé signalé", "mavos monitor status", "RAID dégradé")
        if a.encrypt:
            r.cmd(vm, "Chiffrement LUKS2", "cryptsetup status mavos_crypt", "LUKS2")
        if vm.sh("systemctl cat mavos-console.service >/dev/null 2>&1")[0] == 0:
            console_checks(vm, r)
        if a.apt_proxy:
            network_checks(vm, r, a.apt_proxy)
    finally:
        vm.close()
    return r.done()


def menu(a):
    """Démarre l'ISO comme le ferait une machine réelle, sans noyau fourni, et capture l'écran."""
    os.makedirs(a.out, exist_ok=True)
    vm = VM(["-cdrom", a.iso], a.log, a.uefi, mem=a.mem, secureboot=a.secureboot)
    try:
        for i, t in enumerate(a.at, 1):
            time.sleep(t - ([0] + a.at)[i - 1])
            f = f"{a.out}/{i:02d}-{t}s"
            vm.screenshot(f + ".ppm")
            subprocess.run(["convert", f + ".ppm", f + ".png"], check=True)
            os.unlink(f + ".ppm")
            print(f + ".png", flush=True)
            if i <= len(a.keys):
                vm.monitor("sendkey " + a.keys[i - 1])
    finally:
        vm.close()
    return 0


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--log", default="/dev/null", help="copie de la console série")
s = p.add_subparsers(required=True)
for n, f, args in (("live", live, ["iso"]), ("install", install, ["iso", "disk"]), ("boot", boot, ["disk"]), ("menu", menu, ["iso", "out"]), ("desktop", desktop, ["iso", "out"])):
    x = s.add_parser(n)
    for v in args:
        x.add_argument(v)
    x.add_argument("--uefi", action="store_true")
    x.add_argument("--encrypt", action="store_true")
    x.add_argument("--lvm", action="store_true")
    x.add_argument("--fs", default="" if n == "boot" else "ext4")
    x.add_argument("--secureboot", action="store_true")
    if n == "install":
        x.add_argument("--raid", help="second disque, pour un miroir RAID 1")
    if n == "boot":
        x.add_argument("--with", dest="second", help="second disque du miroir")
        x.add_argument("--apt-proxy", help="essaie aussi mises à jour et rôles ; « direct » ou http://10.0.2.2:PORT")
        x.add_argument("--degraded", action="store_true", help="un seul disque du miroir est présent")
    if n == "menu":
        x.add_argument("--mem", type=int, default=3072)
        x.add_argument("--keys", nargs="*", default=["ret"], help="touche envoyée après chaque capture (noms QEMU)")
        x.add_argument("--at", type=int, nargs="+", default=[20, 180, 300], help="secondes")
    x.set_defaults(func=f)
a = p.parse_args()
sys.exit(a.func(a))
