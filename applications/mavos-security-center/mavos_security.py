#!/usr/bin/env python3
"""MavOS Security Center - local audit engine (real checks, real output).
Reads live system state only. If a tool is missing the check FAILs, never invented."""
import subprocess, os, sys, json, socket

def run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return r.returncode, (r.stdout or "").strip()
    except Exception as e:
        return None, str(e)

def pkg_installed(p):
    rc, out = run(["dpkg-query","-W","-f=${Status}",p])
    return "install ok installed" in out

def checks():
    def ssh_hardened():
        p="/etc/ssh/sshd_config"
        if not os.path.exists(p): return False
        return not any(l.strip().lower().startswith("passwordauthentication yes") for l in open(p).read().splitlines())
    def apparmor():
        p="/sys/kernel/security/apparmor/profiles"
        return os.path.exists(p) and bool(open(p).read().strip())
    return [
        ("nftables firewall loaded", lambda: run(["nft","list","ruleset"])[0]==0 and bool(run(["nft","list","ruleset"])[1]), "systemctl enable --now nftables && nft list ruleset"),
        ("AppArmor active", apparmor, "apt install apparmor && systemctl enable --now apparmor"),
        ("auditd installed", lambda: pkg_installed("auditd"), "apt install auditd && systemctl enable --now auditd"),
        ("fail2ban installed", lambda: pkg_installed("fail2ban"), "apt install fail2ban (or CrowdSec), enable sshd jail"),
        ("SSH password auth not openly enabled", ssh_hardened, "Set PasswordAuthentication no (key-only) or strong passwords + fail2ban"),
        ("Automatic security updates configured", lambda: os.path.exists("/etc/apt/apt.conf.d/20auto-upgrades"), "apt install unattended-upgrades"),
        ("Listening ports inventoried (ss)", lambda: run(["ss","-tuln"])[0]==0, "Review ss -tuln output; firewall anything unexpected"),
        ("LUKS/crypt volume present", lambda: "crypt" in run(["lsblk","-o","NAME,TYPE"])[1], "For new installs choose LUKS2 encryption in installer"),
    ]

def main():
    results=[]; score=0
    for name, fn, remedy in checks():
        try: ok=bool(fn())
        except Exception: ok=False
        score+=ok
        results.append({"check":name,"status":"PASS" if ok else "FAIL","remedy":None if ok else remedy})
    print(json.dumps({"host":socket.gethostname(),"score":f"{score}/{len(results)}","note":"Only checks run on THIS machine now.","results":results},indent=2))
    if "--strict" in sys.argv and any(r["status"]=="FAIL" for r in results): sys.exit(1)

if __name__=="__main__": main()
