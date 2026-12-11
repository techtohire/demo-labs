#!/usr/bin/env python3
"""Generate synthetic, offline-only security telemetry for the ApexHunter demo lab.

Creates two flat CSV datasets suitable for ApexHunter's DuckDB DataLoader:
  - <out_dir>/incident/ : background benign noise + planted "Beacon to breach" attack chain
  - <out_dir>/clean/    : realistic benign baseline only (zero deterministic hunt hits)

Tables produced in each dataset directory:
  - zeek_conn.csv      -> DuckDB table `zeek_conn`
  - zeek_dns.csv       -> DuckDB table `zeek_dns`
  - sysmon_logs.csv    -> DuckDB table `sysmon_logs`
  - security_logs.csv  -> DuckDB table `security_logs`

All IP addresses strictly use RFC 5737 documentation ranges:
  - 192.0.2.0/24     : internal workstations
  - 198.51.100.0/24  : internal servers and domain controller
  - 203.0.113.0/24   : external services and synthetic C2
All domains use .example or .test TLDs.
"""

from __future__ import annotations

import argparse
import base64
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
from typing import Any


BASE_TIME = datetime(2026, 4, 15, 8, 0, 0, tzinfo=timezone.utc)
WINDOW_SECONDS = 9000  # 2.5 hours: 08:00:00Z .. 10:30:00Z

WORKSTATIONS = [
    {"host": "WS-FIN-04.corp.example", "ip": "192.0.2.44", "user": "j.carter"},
    {"host": "WS-FIN-01.corp.example", "ip": "192.0.2.11", "user": "m.patel"},
    {"host": "WS-HR-02.corp.example", "ip": "192.0.2.22", "user": "l.chen"},
    {"host": "WS-ENG-07.corp.example", "ip": "192.0.2.37", "user": "d.kim"},
    {"host": "WS-OPS-03.corp.example", "ip": "192.0.2.53", "user": "r.garcia"},
    {"host": "WS-SALES-05.corp.example", "ip": "192.0.2.65", "user": "a.brooks"},
]

SERVERS = [
    {"host": "DC-01.corp.example", "ip": "198.51.100.10", "role": "dc"},
    {"host": "FS-02.corp.example", "ip": "198.51.100.20", "role": "fileserver"},
    {"host": "APP-01.corp.example", "ip": "198.51.100.30", "role": "app"},
    {"host": "MAIL-01.corp.example", "ip": "198.51.100.40", "role": "mail"},
    {"host": "BACKUP-01.corp.example", "ip": "198.51.100.50", "role": "backup"},
]

BENIGN_EXTERNAL = [
    {"domain": "updates.vendor.example", "ip": "203.0.113.10", "port": 443, "service": "ssl"},
    {"domain": "cdn.docs.example", "ip": "203.0.113.12", "port": 443, "service": "ssl"},
    {"domain": "mail-relay.partner.example", "ip": "203.0.113.15", "port": 443, "service": "ssl"},
    {"domain": "ntp.time.example", "ip": "203.0.113.18", "port": 123, "service": "ntp"},
    {"domain": "packages.repo.example", "ip": "203.0.113.21", "port": 443, "service": "ssl"},
    {"domain": "analytics.metrics.example", "ip": "203.0.113.25", "port": 443, "service": "ssl"},
    {"domain": "storage.archive.example", "ip": "203.0.113.30", "port": 443, "service": "ssl"},
]

C2_IP = "203.0.113.77"
C2_DOMAIN = "cdn-telemetry.updates.test"
PATIENT_ZERO = WORKSTATIONS[0]  # WS-FIN-04.corp.example / 192.0.2.44 / j.carter
DC_HOST = SERVERS[0]            # DC-01.corp.example / 198.51.100.10
FS_HOST = SERVERS[1]            # FS-02.corp.example / 198.51.100.20
BACKUP_HOST = SERVERS[4]        # BACKUP-01.corp.example / 198.51.100.50

ZEEK_CONN_FIELDS = [
    "ts",
    "uid",
    "src_ip",
    "src_port",
    "dst_ip",
    "dst_port",
    "proto",
    "service",
    "duration",
    "orig_bytes",
    "resp_bytes",
    "conn_state",
    "src_host",
    "dst_host",
]

ZEEK_DNS_FIELDS = [
    "ts",
    "uid",
    "src_ip",
    "src_host",
    "dst_ip",
    "dst_port",
    "query",
    "qtype_name",
    "rcode_name",
    "answers",
]

SYSMON_FIELDS = [
    "ts",
    "event_id",
    "host",
    "host_ip",
    "user",
    "process_name",
    "image",
    "command_line",
    "parent_process",
    "parent_image",
    "target_image",
    "granted_access",
    "target_filename",
    "dst_ip",
    "dst_port",
]

SECURITY_FIELDS = [
    "ts",
    "event_id",
    "host",
    "host_ip",
    "target_user",
    "target_domain",
    "logon_type",
    "auth_package",
    "key_length",
    "src_ip",
    "src_host",
    "logon_process",
    "status",
    "details",
]


def fmt_ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def make_uid(prefix: str, idx: int) -> str:
    return f"{prefix}{idx:06d}"


def build_benign_logs(seed: int) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    conn_rows: list[dict[str, Any]] = []
    dns_rows: list[dict[str, Any]] = []
    sysmon_rows: list[dict[str, Any]] = []
    sec_rows: list[dict[str, Any]] = []

    conn_id = 1
    dns_id = 1

    # 1. Benign Zeek conn + DNS traffic across all workstations and servers
    internal_services = [
        (DC_HOST, 88, "tcp", "kerberos"),
        (DC_HOST, 389, "tcp", "ldap"),
        (FS_HOST, 445, "tcp", "smb"),
        (SERVERS[2], 443, "tcp", "ssl"),
        (SERVERS[3], 587, "tcp", "smtp"),
    ]

    for ws in WORKSTATIONS:
        # Internal traffic: 45-55 connections per workstation
        for _ in range(rng.randint(45, 55)):
            t = BASE_TIME + timedelta(seconds=rng.randint(0, WINDOW_SECONDS - 1))
            srv, port, proto, service = rng.choice(internal_services)
            conn_rows.append({
                "ts": fmt_ts(t),
                "uid": make_uid("C", conn_id),
                "src_ip": ws["ip"],
                "src_port": rng.randint(49152, 65000),
                "dst_ip": srv["ip"],
                "dst_port": port,
                "proto": proto,
                "service": service,
                "duration": round(rng.uniform(0.02, 4.5), 3),
                "orig_bytes": rng.randint(350, 48000),
                "resp_bytes": rng.randint(600, 180000),
                "conn_state": "SF",
                "src_host": ws["host"],
                "dst_host": srv["host"],
            })
            conn_id += 1

        # Benign external traffic: irregular intervals, varied byte sizes, max ~28 total per ws
        ext_offsets = sorted(rng.sample(range(60, WINDOW_SECONDS - 60, 17), k=26))
        for offset in ext_offsets:
            t = BASE_TIME + timedelta(seconds=offset + rng.randint(0, 15))
            ext = rng.choice(BENIGN_EXTERNAL)
            # Accompanying DNS query roughly half the time
            if rng.random() < 0.65:
                dns_rows.append({
                    "ts": fmt_ts(t - timedelta(seconds=1)),
                    "uid": make_uid("D", dns_id),
                    "src_ip": ws["ip"],
                    "src_host": ws["host"],
                    "dst_ip": DC_HOST["ip"],
                    "dst_port": 53,
                    "query": ext["domain"],
                    "qtype_name": "A",
                    "rcode_name": "NOERROR",
                    "answers": ext["ip"],
                })
                dns_id += 1

            proto = "udp" if ext["port"] == 123 else "tcp"
            conn_rows.append({
                "ts": fmt_ts(t),
                "uid": make_uid("C", conn_id),
                "src_ip": ws["ip"],
                "src_port": rng.randint(49152, 65000),
                "dst_ip": ext["ip"],
                "dst_port": ext["port"],
                "proto": proto,
                "service": ext["service"],
                "duration": round(rng.uniform(0.08, 12.4), 3),
                "orig_bytes": rng.randint(420, 95000),
                "resp_bytes": rng.randint(1200, 650000),
                "conn_state": "SF",
                "src_host": ws["host"],
                "dst_host": ext["domain"],
            })
            conn_id += 1

        # Internal DNS lookups
        for _ in range(18):
            t = BASE_TIME + timedelta(seconds=rng.randint(0, WINDOW_SECONDS - 1))
            srv = rng.choice(SERVERS)
            dns_rows.append({
                "ts": fmt_ts(t),
                "uid": make_uid("D", dns_id),
                "src_ip": ws["ip"],
                "src_host": ws["host"],
                "dst_ip": DC_HOST["ip"],
                "dst_port": 53,
                "query": srv["host"],
                "qtype_name": "A",
                "rcode_name": "NOERROR",
                "answers": srv["ip"],
            })
            dns_id += 1

    # Legitimate backup server traffic (Kerberos/SMB to FS-02 and DC-01)
    for offset in [900, 2700, 4500, 6300, 8100]:
        t = BASE_TIME + timedelta(seconds=offset)
        for target in (FS_HOST, DC_HOST):
            conn_rows.append({
                "ts": fmt_ts(t),
                "uid": make_uid("C", conn_id),
                "src_ip": BACKUP_HOST["ip"],
                "src_port": rng.randint(49152, 65000),
                "dst_ip": target["ip"],
                "dst_port": 445,
                "proto": "tcp",
                "service": "smb",
                "duration": round(rng.uniform(1.5, 8.2), 3),
                "orig_bytes": rng.randint(12000, 85000),
                "resp_bytes": rng.randint(250000, 1200000),
                "conn_state": "SF",
                "src_host": BACKUP_HOST["host"],
                "dst_host": target["host"],
            })
            conn_id += 1

    # 2. Benign Sysmon events
    benign_procs = [
        (
            "WINWORD.EXE",
            "%ProgramFiles%\\Microsoft Office\\root\\Office16\\WINWORD.EXE",
            "WINWORD.EXE /n quarterly_notes.docx",
            "explorer.exe",
            "%SystemRoot%\\explorer.exe",
        ),
        (
            "EXCEL.EXE",
            "%ProgramFiles%\\Microsoft Office\\root\\Office16\\EXCEL.EXE",
            "EXCEL.EXE budget_2026.xlsx",
            "explorer.exe",
            "%SystemRoot%\\explorer.exe",
        ),
        (
            "msedge.exe",
            "%ProgramFiles%\\Microsoft\\Edge\\Application\\msedge.exe",
            "msedge.exe --profile-directory=Default",
            "explorer.exe",
            "%SystemRoot%\\explorer.exe",
        ),
        (
            "svchost.exe",
            "%SystemRoot%\\System32\\svchost.exe",
            "svchost.exe -k netsvcs -p",
            "services.exe",
            "%SystemRoot%\\System32\\services.exe",
        ),
        (
            "rundll32.exe",
            "%SystemRoot%\\System32\\rundll32.exe",
            "rundll32.exe shell32.dll,Control_RunDLL desk.cpl",
            "explorer.exe",
            "%SystemRoot%\\explorer.exe",
        ),
        (
            "powershell.exe",
            "%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
            "powershell.exe -NoProfile -Command Get-Date",
            "explorer.exe",
            "%SystemRoot%\\explorer.exe",
        ),
        (
            "conhost.exe",
            "%SystemRoot%\\System32\\conhost.exe",
            "conhost.exe 0xffffffff -ForceV1",
            "cmd.exe",
            "%SystemRoot%\\System32\\cmd.exe",
        ),
    ]

    for ws in WORKSTATIONS:
        for _ in range(28):
            t = BASE_TIME + timedelta(seconds=rng.randint(0, WINDOW_SECONDS - 1))
            proc, img, cmd, pproc, pimg = rng.choice(benign_procs)
            user = "NT AUTHORITY\\SYSTEM" if proc == "svchost.exe" else f"CORP\\{ws['user']}"
            sysmon_rows.append({
                "ts": fmt_ts(t),
                "event_id": 1,
                "host": ws["host"],
                "host_ip": ws["ip"],
                "user": user,
                "process_name": proc,
                "image": img,
                "command_line": cmd,
                "parent_process": pproc,
                "parent_image": pimg,
                "target_image": "",
                "granted_access": "",
                "target_filename": "",
                "dst_ip": "",
                "dst_port": "",
            })

        # Benign Sysmon EventID 3 (NetworkConnect) for msedge
        for _ in range(6):
            t = BASE_TIME + timedelta(seconds=rng.randint(0, WINDOW_SECONDS - 1))
            ext = rng.choice([e for e in BENIGN_EXTERNAL if e["port"] == 443])
            sysmon_rows.append({
                "ts": fmt_ts(t),
                "event_id": 3,
                "host": ws["host"],
                "host_ip": ws["ip"],
                "user": f"CORP\\{ws['user']}",
                "process_name": "msedge.exe",
                "image": "%ProgramFiles%\\Microsoft\\Edge\\Application\\msedge.exe",
                "command_line": "",
                "parent_process": "",
                "parent_image": "",
                "target_image": "",
                "granted_access": "",
                "target_filename": "",
                "dst_ip": ext["ip"],
                "dst_port": ext["port"],
            })

        # Benign Sysmon EventID 10 (ProcessAccess) - non-LSASS benign handle open
        for _ in range(2):
            t = BASE_TIME + timedelta(seconds=rng.randint(0, WINDOW_SECONDS - 1))
            sysmon_rows.append({
                "ts": fmt_ts(t),
                "event_id": 10,
                "host": ws["host"],
                "host_ip": ws["ip"],
                "user": f"CORP\\{ws['user']}",
                "process_name": "explorer.exe",
                "image": "%SystemRoot%\\explorer.exe",
                "command_line": "",
                "parent_process": "",
                "parent_image": "",
                "target_image": "%SystemRoot%\\System32\\conhost.exe",
                "granted_access": "0x1400",
                "target_filename": "",
                "dst_ip": "",
                "dst_port": "",
            })

        # Benign Sysmon EventID 11 (FileCreate)
        for idx in range(4):
            t = BASE_TIME + timedelta(seconds=rng.randint(0, WINDOW_SECONDS - 1))
            sysmon_rows.append({
                "ts": fmt_ts(t),
                "event_id": 11,
                "host": ws["host"],
                "host_ip": ws["ip"],
                "user": f"CORP\\{ws['user']}",
                "process_name": "WINWORD.EXE",
                "image": "%ProgramFiles%\\Microsoft Office\\root\\Office16\\WINWORD.EXE",
                "command_line": "",
                "parent_process": "",
                "parent_image": "",
                "target_image": "",
                "granted_access": "",
                "target_filename": f"%USERPROFILE%\\Documents\\report_draft_{idx + 1}.docx",
                "dst_ip": "",
                "dst_port": "",
            })

    # Benign server Sysmon events
    for srv in SERVERS:
        for _ in range(6):
            t = BASE_TIME + timedelta(seconds=rng.randint(0, WINDOW_SECONDS - 1))
            sysmon_rows.append({
                "ts": fmt_ts(t),
                "event_id": 1,
                "host": srv["host"],
                "host_ip": srv["ip"],
                "user": "NT AUTHORITY\\SYSTEM",
                "process_name": "svchost.exe",
                "image": "%SystemRoot%\\System32\\svchost.exe",
                "command_line": "svchost.exe -k LocalServiceNetworkRestricted",
                "parent_process": "services.exe",
                "parent_image": "%SystemRoot%\\System32\\services.exe",
                "target_image": "",
                "granted_access": "",
                "target_filename": "",
                "dst_ip": "",
                "dst_port": "",
            })

    # 3. Benign Windows Security events
    for ws in WORKSTATIONS:
        # Morning interactive logon (LogonType 2, Kerberos)
        login_t = BASE_TIME + timedelta(seconds=rng.randint(60, 1200))
        sec_rows.append({
            "ts": fmt_ts(login_t),
            "event_id": 4624,
            "host": ws["host"],
            "host_ip": ws["ip"],
            "target_user": ws["user"],
            "target_domain": "CORP",
            "logon_type": 2,
            "auth_package": "Kerberos",
            "key_length": 128,
            "src_ip": ws["ip"],
            "src_host": ws["host"],
            "logon_process": "User32",
            "status": "0x0",
            "details": "Interactive workstation logon",
        })
        # Normal Kerberos network logons to servers (DC-01, FS-02, APP-01, MAIL-01)
        for _ in range(28):
            t = BASE_TIME + timedelta(seconds=rng.randint(0, WINDOW_SECONDS - 1))
            srv = rng.choice(SERVERS[:4])
            sec_rows.append({
                "ts": fmt_ts(t),
                "event_id": 4624,
                "host": srv["host"],
                "host_ip": srv["ip"],
                "target_user": ws["user"],
                "target_domain": "CORP",
                "logon_type": 3,
                "auth_package": "Kerberos",
                "key_length": 128,
                "src_ip": ws["ip"],
                "src_host": ws["host"],
                "logon_process": "Kerberos",
                "status": "0x0",
                "details": "Standard Kerberos network logon",
            })

    # Legitimate svc_backup Kerberos logons ONLY from BACKUP-01.corp.example
    for offset in [900, 2700, 4500, 6300, 8100]:
        t = BASE_TIME + timedelta(seconds=offset)
        for target in (FS_HOST, DC_HOST):
            sec_rows.append({
                "ts": fmt_ts(t),
                "event_id": 4624,
                "host": target["host"],
                "host_ip": target["ip"],
                "target_user": "svc_backup",
                "target_domain": "CORP",
                "logon_type": 3,
                "auth_package": "Kerberos",
                "key_length": 128,
                "src_ip": BACKUP_HOST["ip"],
                "src_host": BACKUP_HOST["host"],
                "logon_process": "Kerberos",
                "status": "0x0",
                "details": "Scheduled backup agent Kerberos logon",
            })

    # A few benign failed logons (user typos)
    for ws in WORKSTATIONS[1:4]:
        t = BASE_TIME + timedelta(seconds=rng.randint(300, 4000))
        sec_rows.append({
            "ts": fmt_ts(t),
            "event_id": 4625,
            "host": DC_HOST["host"],
            "host_ip": DC_HOST["ip"],
            "target_user": ws["user"],
            "target_domain": "CORP",
            "logon_type": 3,
            "auth_package": "Kerberos",
            "key_length": 0,
            "src_ip": ws["ip"],
            "src_host": ws["host"],
            "logon_process": "Kerberos",
            "status": "0xC000006A",
            "details": "Bad password typo",
        })

    return {
        "zeek_conn": conn_rows,
        "zeek_dns": dns_rows,
        "sysmon_logs": sysmon_rows,
        "security_logs": sec_rows,
    }


def inject_incident_chain(tables: dict[str, list[dict[str, Any]]], seed: int) -> None:
    rng = random.Random(seed + 999)
    conn_rows = tables["zeek_conn"]
    dns_rows = tables["zeek_dns"]
    sysmon_rows = tables["sysmon_logs"]
    sec_rows = tables["security_logs"]

    conn_id = len(conn_rows) + 1
    dns_id = len(dns_rows) + 1

    # Stage 1: Initial Access (09:04:12Z) - EXCEL.EXE spawns obfuscated powershell.exe
    stage1_ps = (
        "Write-Output 'synthetic-beacon-init https://cdn-telemetry.updates.test/api/v1/sync'"
    )
    stage1_b64 = base64.b64encode(stage1_ps.encode("utf-16le")).decode("ascii")
    t_initial = datetime(2026, 4, 15, 9, 4, 12, tzinfo=timezone.utc)
    sysmon_rows.append({
        "ts": fmt_ts(t_initial),
        "event_id": 1,
        "host": PATIENT_ZERO["host"],
        "host_ip": PATIENT_ZERO["ip"],
        "user": f"CORP\\{PATIENT_ZERO['user']}",
        "process_name": "powershell.exe",
        "image": "%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
        "command_line": f"powershell.exe -NoP -W Hidden -EncodedCommand {stage1_b64}",
        "parent_process": "EXCEL.EXE",
        "parent_image": "%ProgramFiles%\\Microsoft Office\\root\\Office16\\EXCEL.EXE",
        "target_image": "",
        "granted_access": "",
        "target_filename": "",
        "dst_ip": "",
        "dst_port": "",
    })

    # Stage 2: C2 DNS + Periodic Beaconing (09:04:28Z .. 10:03:30Z, 60 beacons every ~60s)
    t_beacon_start = datetime(2026, 4, 15, 9, 4, 30, tzinfo=timezone.utc)
    for idx in range(60):
        jitter = rng.randint(-2, 2)
        t_beacon = t_beacon_start + timedelta(seconds=idx * 60 + jitter)
        if idx % 10 == 0:
            dns_rows.append({
                "ts": fmt_ts(t_beacon - timedelta(seconds=2)),
                "uid": make_uid("D", dns_id),
                "src_ip": PATIENT_ZERO["ip"],
                "src_host": PATIENT_ZERO["host"],
                "dst_ip": DC_HOST["ip"],
                "dst_port": 53,
                "query": C2_DOMAIN,
                "qtype_name": "A",
                "rcode_name": "NOERROR",
                "answers": C2_IP,
            })
            dns_id += 1

        conn_rows.append({
            "ts": fmt_ts(t_beacon),
            "uid": make_uid("C", conn_id),
            "src_ip": PATIENT_ZERO["ip"],
            "src_port": rng.randint(52000, 61000),
            "dst_ip": C2_IP,
            "dst_port": 443,
            "proto": "tcp",
            "service": "ssl",
            "duration": round(rng.uniform(0.12, 0.18), 3),
            "orig_bytes": rng.randint(240, 260),
            "resp_bytes": rng.randint(180, 210),
            "conn_state": "SF",
            "src_host": PATIENT_ZERO["host"],
            "dst_host": C2_DOMAIN,
        })
        conn_id += 1

        if idx in (0, 15, 30, 45):
            sysmon_rows.append({
                "ts": fmt_ts(t_beacon),
                "event_id": 3,
                "host": PATIENT_ZERO["host"],
                "host_ip": PATIENT_ZERO["ip"],
                "user": f"CORP\\{PATIENT_ZERO['user']}",
                "process_name": "powershell.exe",
                "image": "%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
                "command_line": "",
                "parent_process": "",
                "parent_image": "",
                "target_image": "",
                "granted_access": "",
                "target_filename": "",
                "dst_ip": C2_IP,
                "dst_port": 443,
            })

    # Stage 3: Credential Access (09:22:15Z) - rundll32 comsvcs.dll MiniDump -> lsass.exe
    t_cred = datetime(2026, 4, 15, 9, 22, 15, tzinfo=timezone.utc)
    sysmon_rows.append({
        "ts": fmt_ts(t_cred),
        "event_id": 1,
        "host": PATIENT_ZERO["host"],
        "host_ip": PATIENT_ZERO["ip"],
        "user": f"CORP\\{PATIENT_ZERO['user']}",
        "process_name": "rundll32.exe",
        "image": "%SystemRoot%\\System32\\rundll32.exe",
        "command_line": (
            "rundll32.exe %SystemRoot%\\System32\\comsvcs.dll, MiniDump "
            "612 %SystemRoot%\\Temp\\lsass_dmp.bin full"
        ),
        "parent_process": "powershell.exe",
        "parent_image": "%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
        "target_image": "",
        "granted_access": "",
        "target_filename": "",
        "dst_ip": "",
        "dst_port": "",
    })
    sysmon_rows.append({
        "ts": fmt_ts(t_cred + timedelta(seconds=1)),
        "event_id": 10,
        "host": PATIENT_ZERO["host"],
        "host_ip": PATIENT_ZERO["ip"],
        "user": f"CORP\\{PATIENT_ZERO['user']}",
        "process_name": "rundll32.exe",
        "image": "%SystemRoot%\\System32\\rundll32.exe",
        "command_line": "",
        "parent_process": "",
        "parent_image": "",
        "target_image": "%SystemRoot%\\System32\\lsass.exe",
        "granted_access": "0x1010",
        "target_filename": "",
        "dst_ip": "",
        "dst_port": "",
    })
    sysmon_rows.append({
        "ts": fmt_ts(t_cred + timedelta(seconds=2)),
        "event_id": 11,
        "host": PATIENT_ZERO["host"],
        "host_ip": PATIENT_ZERO["ip"],
        "user": f"CORP\\{PATIENT_ZERO['user']}",
        "process_name": "rundll32.exe",
        "image": "%SystemRoot%\\System32\\rundll32.exe",
        "command_line": "",
        "parent_process": "",
        "parent_image": "",
        "target_image": "",
        "granted_access": "",
        "target_filename": "%SystemRoot%\\Temp\\lsass_dmp.bin",
        "dst_ip": "",
        "dst_port": "",
    })

    # Stage 4: Lateral Movement - Pass-the-Hash (09:31:05Z .. 09:34:18Z)
    pth_events = [
        (datetime(2026, 4, 15, 9, 31, 5, tzinfo=timezone.utc), DC_HOST),
        (datetime(2026, 4, 15, 9, 31, 42, tzinfo=timezone.utc), DC_HOST),
        (datetime(2026, 4, 15, 9, 33, 10, tzinfo=timezone.utc), FS_HOST),
        (datetime(2026, 4, 15, 9, 34, 18, tzinfo=timezone.utc), FS_HOST),
    ]
    for t_pth, target in pth_events:
        sec_rows.append({
            "ts": fmt_ts(t_pth),
            "event_id": 4624,
            "host": target["host"],
            "host_ip": target["ip"],
            "target_user": "svc_backup",
            "target_domain": "CORP",
            "logon_type": 3,
            "auth_package": "NTLM",
            "key_length": 0,
            "src_ip": PATIENT_ZERO["ip"],
            "src_host": PATIENT_ZERO["host"],
            "logon_process": "NtLmSsp",
            "status": "0x0",
            "details": "NTLM network logon with KeyLength=0 (Pass-the-Hash indicator)",
        })
        sec_rows.append({
            "ts": fmt_ts(t_pth + timedelta(seconds=1)),
            "event_id": 4672,
            "host": target["host"],
            "host_ip": target["ip"],
            "target_user": "svc_backup",
            "target_domain": "CORP",
            "logon_type": "",
            "auth_package": "",
            "key_length": "",
            "src_ip": PATIENT_ZERO["ip"],
            "src_host": PATIENT_ZERO["host"],
            "logon_process": "",
            "status": "0x0",
            "details": "Special privileges assigned to new logon (SeDebugPrivilege, SeBackupPrivilege)",
        })
        conn_rows.append({
            "ts": fmt_ts(t_pth),
            "uid": make_uid("C", conn_id),
            "src_ip": PATIENT_ZERO["ip"],
            "src_port": rng.randint(54000, 62000),
            "dst_ip": target["ip"],
            "dst_port": 445,
            "proto": "tcp",
            "service": "smb",
            "duration": round(rng.uniform(0.4, 2.1), 3),
            "orig_bytes": rng.randint(2400, 6800),
            "resp_bytes": rng.randint(3100, 9200),
            "conn_state": "SF",
            "src_host": PATIENT_ZERO["host"],
            "dst_host": target["host"],
        })
        conn_id += 1

    # Stage 5 (Bonus for agentic LLM correlation): Persistence + Staging + Exfiltration
    t_persist = datetime(2026, 4, 15, 9, 36, 15, tzinfo=timezone.utc)
    sec_rows.append({
        "ts": fmt_ts(t_persist),
        "event_id": 4698,
        "host": FS_HOST["host"],
        "host_ip": FS_HOST["ip"],
        "target_user": "svc_backup",
        "target_domain": "CORP",
        "logon_type": "",
        "auth_package": "",
        "key_length": "",
        "src_ip": PATIENT_ZERO["ip"],
        "src_host": PATIENT_ZERO["host"],
        "logon_process": "",
        "status": "0x0",
        "details": "Scheduled task created: \\CorpSync\\NightlyAuditSync",
    })
    sysmon_rows.append({
        "ts": fmt_ts(t_persist),
        "event_id": 1,
        "host": FS_HOST["host"],
        "host_ip": FS_HOST["ip"],
        "user": "CORP\\svc_backup",
        "process_name": "schtasks.exe",
        "image": "%SystemRoot%\\System32\\schtasks.exe",
        "command_line": (
            "schtasks.exe /Create /TN \\CorpSync\\NightlyAuditSync "
            "/TR \"powershell.exe -NoP -W Hidden -File %ProgramData%\\CorpSync\\sync.ps1\" "
            "/SC DAILY /ST 02:00 /RU SYSTEM"
        ),
        "parent_process": "svchost.exe",
        "parent_image": "%SystemRoot%\\System32\\svchost.exe",
        "target_image": "",
        "granted_access": "",
        "target_filename": "",
        "dst_ip": "",
        "dst_port": "",
    })

    # Staging finance archive on FS-02 and exfiltrating via WS-FIN-04 -> C2
    t_stage = datetime(2026, 4, 15, 9, 39, 10, tzinfo=timezone.utc)
    sysmon_rows.append({
        "ts": fmt_ts(t_stage),
        "event_id": 11,
        "host": FS_HOST["host"],
        "host_ip": FS_HOST["ip"],
        "user": "CORP\\svc_backup",
        "process_name": "powershell.exe",
        "image": "%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
        "command_line": "",
        "parent_process": "",
        "parent_image": "",
        "target_image": "",
        "granted_access": "",
        "target_filename": "%ProgramData%\\CorpSync\\fin_q1_archive.zip",
        "dst_ip": "",
        "dst_port": "",
    })

    t_pull = datetime(2026, 4, 15, 9, 40, 5, tzinfo=timezone.utc)
    conn_rows.append({
        "ts": fmt_ts(t_pull),
        "uid": make_uid("C", conn_id),
        "src_ip": PATIENT_ZERO["ip"],
        "src_port": 55412,
        "dst_ip": FS_HOST["ip"],
        "dst_port": 445,
        "proto": "tcp",
        "service": "smb",
        "duration": 18.4,
        "orig_bytes": 14800,
        "resp_bytes": 48215040,
        "conn_state": "SF",
        "src_host": PATIENT_ZERO["host"],
        "dst_host": FS_HOST["host"],
    })
    conn_id += 1

    t_exfil = datetime(2026, 4, 15, 9, 42, 10, tzinfo=timezone.utc)
    conn_rows.append({
        "ts": fmt_ts(t_exfil),
        "uid": make_uid("C", conn_id),
        "src_ip": PATIENT_ZERO["ip"],
        "src_port": 55890,
        "dst_ip": C2_IP,
        "dst_port": 443,
        "proto": "tcp",
        "service": "ssl",
        "duration": 42.8,
        "orig_bytes": 48620410,
        "resp_bytes": 512,
        "conn_state": "SF",
        "src_host": PATIENT_ZERO["host"],
        "dst_host": C2_DOMAIN,
    })


def write_dataset(out_dir: Path, tables: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        ("zeek_conn.csv", "zeek_conn", ZEEK_CONN_FIELDS),
        ("zeek_dns.csv", "zeek_dns", ZEEK_DNS_FIELDS),
        ("sysmon_logs.csv", "sysmon_logs", SYSMON_FIELDS),
        ("security_logs.csv", "security_logs", SECURITY_FIELDS),
    ]
    counts: dict[str, int] = {}
    for filename, key, fields in specs:
        rows = sorted(tables[key], key=lambda r: r["ts"])
        with (out_dir / filename).open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        counts[filename] = len(rows)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate synthetic incident and clean-baseline CSV logs for ApexHunter."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("data"),
        help="Output directory receiving incident/ and clean/ subdirectories (default: data).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=20260415,
        help="Deterministic PRNG seed (default: 20260415).",
    )
    args = parser.parse_args()

    clean_tables = build_benign_logs(args.seed)
    clean_counts = write_dataset(args.out_dir / "clean", clean_tables)

    incident_tables = build_benign_logs(args.seed)
    inject_incident_chain(incident_tables, args.seed)
    incident_counts = write_dataset(args.out_dir / "incident", incident_tables)

    print(f"Generated datasets under: {args.out_dir}")
    print("clean/   :", clean_counts)
    print("incident/:", incident_counts)


if __name__ == "__main__":
    main()
