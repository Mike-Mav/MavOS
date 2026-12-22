# MavOS Security Center
`python3 mavos_security.py` — prints a JSON audit from real local checks (nftables, AppArmor, auditd, fail2ban, SSH hardening, auto-updates, listening ports, LUKS). GUI (Phase 5) will present these same measured results — never placeholder data.
Exit code: 0 normally; `--strict` exits 1 if any check fails (CI-friendly).
