#!/usr/bin/env python3
"""
Export live running configurations from real GNS3 routers over SSH into
normalized JSON files matching schema v1.0 for Conftest evaluation.

Targets:
  - vyos-r1  (10.20.0.1): VyOS 1.5 `show configuration json`
  - frr-core (10.12.0.2): FRR `sudo vtysh -c "show running-config"` + live host probes
                          (/etc/ssh/sshd_config*, /etc/rsyslog.d/, /etc/systemd/timesyncd.conf.d/)
  - vyos-r2  (10.23.0.2): VyOS 1.5 `show configuration json` (direct or ProxyJump via frr-core)

Default output: `<repo-root>/configs/live/{vyos-r1,frr-core,vyos-r2}.json`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from normalize import DEFAULT_DEVICE_META, normalize_frr_config, normalize_vyos_json
from ssh_util import run_vyos_op, ssh_key_run, vyos_jump_for


FRR_HOST_PROBE_PY = r"""
import glob
import json
import re
import subprocess

def run(cmd):
    return subprocess.run(cmd, text=True, capture_output=True)

# 1. SSH state & effective config
r_act = run(["systemctl", "is-active", "ssh"])
r_sock = run(["systemctl", "is-active", "ssh.socket"])
ssh_enabled = (r_act.returncode == 0) or (r_sock.returncode == 0)

port = 22
disable_pw = False
r_t = run(["sudo", "sshd", "-T"])
if r_t.returncode == 0:
    for line in r_t.stdout.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        k, v = parts[0].lower(), parts[1].strip().lower()
        if k == "port":
            try:
                port = int(v)
            except ValueError:
                pass
        elif k == "passwordauthentication":
            disable_pw = (v == "no")

listen_addrs = []
cfg_files = sorted(glob.glob("/etc/ssh/sshd_config.d/*.conf")) + ["/etc/ssh/sshd_config"]
for path in cfg_files:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for raw in fh:
                s = raw.strip()
                if not s or s.startswith("#"):
                    continue
                m = re.match(r"^ListenAddress\s+(\S+)", s, re.IGNORECASE)
                if m:
                    addr = m.group(1)
                    # Strip optional :port for IPv4
                    if addr.count(":") == 1 and not addr.startswith("["):
                        addr = addr.split(":", 1)[0]
                    listen_addrs.append(addr)
    except OSError:
        pass
if not listen_addrs:
    listen_addrs = ["0.0.0.0"]
else:
    listen_addrs = sorted(set(listen_addrs))

# 2. Insecure services probe (listening sockets on 23 / 80 / 8080)
r_ss = run(["ss", "-tlnH"])
telnet_enabled = False
http_mgmt_enabled = False
http_api_enabled = False
if r_ss.returncode == 0:
    for line in r_ss.stdout.splitlines():
        cols = line.split()
        if len(cols) >= 4:
            local = cols[3]
            if local.endswith(":23"):
                telnet_enabled = True
            if local.endswith(":80"):
                http_mgmt_enabled = True

# 3. Remote syslog targets in /etc/rsyslog.conf & /etc/rsyslog.d/*.conf
syslog_hosts = set()
rsys_files = ["/etc/rsyslog.conf"] + sorted(glob.glob("/etc/rsyslog.d/*.conf"))
for path in rsys_files:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for raw in fh:
                s = raw.strip()
                if not s or s.startswith("#"):
                    continue
                for m in re.finditer(r"@@?(\d{1,3}(?:\.\d{1,3}){3})(?::\d+)?", s):
                    syslog_hosts.add(m.group(1))
                for m in re.finditer(r'target="([^"]+)"', s):
                    syslog_hosts.add(m.group(1))
    except OSError:
        pass

# 4. NTP servers in /etc/systemd/timesyncd.conf & /etc/systemd/timesyncd.conf.d/*.conf
ntp_servers = set()
ntp_files = ["/etc/systemd/timesyncd.conf"] + sorted(glob.glob("/etc/systemd/timesyncd.conf.d/*.conf"))
for path in ntp_files:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for raw in fh:
                s = raw.strip()
                if not s or s.startswith("#"):
                    continue
                m = re.match(r"^NTP\s*=\s*(.+)$", s)
                if m:
                    for tok in m.group(1).split():
                        if tok.strip():
                            ntp_servers.add(tok.strip())
    except OSError:
        pass

out = {
    "device": "frr-core",
    "role": "core",
    "management_ip": "10.12.0.2",
    "wan_interface": None,
    "ssh": {
        "enabled": ssh_enabled,
        "port": port,
        "listen_addresses": listen_addrs,
        "disable_password_auth": disable_pw,
    },
    "insecure_services": {
        "telnet_enabled": telnet_enabled,
        "http_api_enabled": http_api_enabled,
        "http_mgmt_enabled": http_mgmt_enabled,
    },
    "logging": {
        "remote_syslog_hosts": sorted(syslog_hosts),
    },
    "ntp": {
        "servers": sorted(ntp_servers),
    },
}
print(json.dumps(out))
"""


def export_vyos(device: str, host: str) -> Dict[str, Any]:
    meta = DEFAULT_DEVICE_META[device]
    jump = vyos_jump_for(host)
    rc, out = run_vyos_op(host, "show configuration json", jump_host=jump, timeout=60)
    if rc != 0:
        raise RuntimeError(f"Failed `show configuration json` on {device} ({host}), rc={rc}: {out[:300]}")
    start = out.find("{")
    end = out.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise RuntimeError(f"No JSON object returned by {device} ({host}): {out[:300]}")
    raw_cfg = json.loads(out[start : end + 1])
    return normalize_vyos_json(
        device=device,
        vyos_cfg_dict=raw_cfg,
        role=meta["role"],
        mgmt_ip=meta["management_ip"],
        wan_iface=meta["wan_interface"],
    )


def export_frr(device: str = "frr-core", host: str = "10.12.0.2", user: str = "netops") -> Dict[str, Any]:
    r_cfg = ssh_key_run(host, user, "sudo vtysh -c 'show running-config'")
    frr_conf_text = r_cfg.stdout

    probe_cmd = f"python3 - <<'PYEOF'\n{FRR_HOST_PROBE_PY}\nPYEOF"
    r_host = ssh_key_run(host, user, probe_cmd)
    host_dict = json.loads(r_host.stdout.strip())
    return normalize_frr_config(device=device, frr_conf_text=frr_conf_text, host_dict=host_dict)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export live running configs from vyos-r1, frr-core, and vyos-r2 into normalized JSON."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "configs" / "live",
        help="Output directory for live normalized JSON files (default: configs/live).",
    )
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    exports = [
        ("vyos-r1", lambda: export_vyos("vyos-r1", "10.20.0.1")),
        ("frr-core", lambda: export_frr("frr-core", "10.12.0.2")),
        ("vyos-r2", lambda: export_vyos("vyos-r2", "10.23.0.2")),
    ]

    for name, fn in exports:
        print(f"Exporting live config from {name}...")
        data = fn()
        dst = args.out_dir / f"{name}.json"
        dst.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"  Wrote {dst}")

    print(f"Live export complete ({len(exports)} devices).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
