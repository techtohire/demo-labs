"""Isolated loopback Wazuh Manager 4.14.11 (HTTPS :55001) + Indexer (HTTP :19200) simulator.

Uses 100% synthetic RFC 5737 security telemetry for authorized local SOC triage testing:
  - Agent 001: edge-fw-01.lab.internal (192.0.2.10) — active, SSH brute force + /etc/sudoers FIM + CVE-2024-6387
  - Agent 002: web-dmz-02.lab.internal (192.0.2.20) — active, firewall drop spike + CVE-2025-1001
  - Agent 003: db-core-03.lab.internal (192.0.2.30) — disconnected (stale heartbeat)
"""
from __future__ import annotations

import datetime
import json
import ssl
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import uvicorn

NOW = datetime.datetime.now(datetime.timezone.utc)


def iso_ago(minutes: int) -> str:
    return (NOW - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.000+0000")


AGENTS = [
    {
        "id": "001",
        "name": "edge-fw-01.lab.internal",
        "ip": "192.0.2.10",
        "status": "active",
        "os": {"name": "Ubuntu", "version": "24.04.1 LTS", "platform": "ubuntu"},
        "version": "Wazuh v4.14.11",
        "group": ["perimeter", "default"],
        "lastKeepAlive": iso_ago(1),
        "node_name": "wazuh-master",
    },
    {
        "id": "002",
        "name": "web-dmz-02.lab.internal",
        "ip": "192.0.2.20",
        "status": "active",
        "os": {"name": "Ubuntu", "version": "24.04.1 LTS", "platform": "ubuntu"},
        "version": "Wazuh v4.14.11",
        "group": ["dmz", "default"],
        "lastKeepAlive": iso_ago(1),
        "node_name": "wazuh-master",
    },
    {
        "id": "003",
        "name": "db-core-03.lab.internal",
        "ip": "192.0.2.30",
        "status": "disconnected",
        "os": {"name": "Rocky Linux", "version": "9.4", "platform": "rocky"},
        "version": "Wazuh v4.14.11",
        "group": ["database"],
        "lastKeepAlive": iso_ago(180),
        "node_name": "wazuh-master",
    },
]

ALERTS = [
    {
        "_id": "alert-001",
        "_source": {
            "timestamp": iso_ago(4),
            "id": "1733400001.1001",
            "agent": {"id": "001", "name": "edge-fw-01.lab.internal", "ip": "192.0.2.10"},
            "rule": {
                "id": "5763",
                "level": 12,
                "description": "sshd: brute force trying to get access to the system (18 failures followed by login)",
                "groups": ["syslog", "sshd", "authentication_failures", "attack"],
                "mitre": {"id": ["T1110.001", "T1078"], "tactic": ["Credential Access", "Initial Access"], "technique": ["Password Guessing", "Valid Accounts"]},
            },
            "data": {"srcip": "198.51.100.44", "dstuser": "root", "srcport": "51422"},
            "full_log": "Dec  5 13:40:01 edge-fw-01 sshd[9102]: Accepted password for root from 198.51.100.44 port 51422 ssh2",
        },
    },
    {
        "_id": "alert-002",
        "_source": {
            "timestamp": iso_ago(2),
            "id": "1733400002.1002",
            "agent": {"id": "001", "name": "edge-fw-01.lab.internal", "ip": "192.0.2.10"},
            "rule": {
                "id": "550",
                "level": 10,
                "description": "Integrity checksum changed: /etc/sudoers modified immediately after SSH login",
                "groups": ["ossec", "syscheck", "syscheck_entry_modified"],
                "mitre": {"id": ["T1548.003"], "tactic": ["Privilege Escalation"], "technique": ["Sudo and Sudo Caching"]},
            },
            "syscheck": {"path": "/etc/sudoers", "event": "modified", "uid_after": "0"},
            "data": {"srcip": "198.51.100.44"},
            "full_log": "File '/etc/sudoers' checksum changed. Size changed from 1669 to 1712.",
        },
    },
    {
        "_id": "alert-003",
        "_source": {
            "timestamp": iso_ago(8),
            "id": "1733400003.1003",
            "agent": {"id": "002", "name": "web-dmz-02.lab.internal", "ip": "192.0.2.20"},
            "rule": {
                "id": "4101",
                "level": 7,
                "description": "Firewall drop event burst from external scanner",
                "groups": ["firewall", "firewall_drop"],
                "mitre": {"id": ["T1595"], "tactic": ["Reconnaissance"], "technique": ["Active Scanning"]},
            },
            "data": {"srcip": "203.0.113.88", "dstport": "443"},
            "full_log": "Dec  5 13:36:12 web-dmz-02 kernel: [UFW BLOCK] SRC=203.0.113.88 DST=192.0.2.20 DPT=443",
        },
    },
]

VULNS = [
    {
        "_id": "vuln-001",
        "_source": {
            "agent": {"id": "001", "name": "edge-fw-01.lab.internal"},
            "package": {"name": "openssh-server", "version": "1:9.6p1-3ubuntu13"},
            "vulnerability": {
                "id": "CVE-2024-6387",
                "severity": "Critical",
                "score": {"base": 9.8},
                "title": "OpenSSH regreSSHion signal handler race condition (RCE)",
                "description": "Unauthenticated remote code execution in OpenSSH server.",
            },
        },
    },
    {
        "_id": "vuln-002",
        "_source": {
            "agent": {"id": "002", "name": "web-dmz-02.lab.internal"},
            "package": {"name": "nginx", "version": "1.24.0-2ubuntu7"},
            "vulnerability": {
                "id": "CVE-2025-1001",
                "severity": "High",
                "score": {"base": 7.5},
                "title": "Synthetic lab HTTP/2 header parsing DoS",
                "description": "Synthetic high-severity finding for lab testing.",
            },
        },
    },
]

# ---------------- Wazuh Manager API (HTTPS :55001) ----------------
mgr_app = FastAPI()


@mgr_app.post("/security/user/authenticate")
@mgr_app.get("/security/user/authenticate")
async def auth() -> dict[str, Any]:
    return {"data": {"token": "lab-wazuh-mgr-jwt-token"}, "error": 0}


@mgr_app.get("/")
async def mgr_root() -> dict[str, Any]:
    return {"data": {"title": "Wazuh API REST", "api_version": "4.14.11", "revision": 41411, "hostname": "wazuh-master"}, "error": 0}


@mgr_app.get("/agents")
async def get_agents(status: str | None = None, limit: int = 100) -> dict[str, Any]:
    items = [a for a in AGENTS if (not status or a["status"] == status)]
    return {"data": {"affected_items": items[:limit], "total_affected_items": len(items), "total_failed_items": 0}, "error": 0}


@mgr_app.get("/agents/summary/status")
async def agents_summary() -> dict[str, Any]:
    return {"data": {"connection": {"active": 2, "disconnected": 1, "never_connected": 0, "pending": 0, "total": 3}}, "error": 0}


@mgr_app.get("/cluster/status")
async def cluster_status() -> dict[str, Any]:
    return {"data": {"enabled": "yes", "running": "yes"}, "error": 0}


@mgr_app.get("/cluster/healthcheck")
async def cluster_health() -> dict[str, Any]:
    return {"data": {"n_connected_nodes": 1, "nodes": {"wazuh-master": {"info": {"name": "wazuh-master", "type": "master", "version": "4.14.11"}}}}, "error": 0}


@mgr_app.get("/manager/status")
async def mgr_status() -> dict[str, Any]:
    return {"data": {"affected_items": [{"wazuh-analysisd": "running", "wazuh-remoted": "running", "wazuh-apid": "running"}], "total_affected_items": 1}, "error": 0}


@mgr_app.get("/manager/stats")
async def mgr_stats() -> dict[str, Any]:
    return {"data": {"affected_items": [{"events": 4820, "alerts": 3, "firewall": 124}], "total_affected_items": 1}, "error": 0}


@mgr_app.get("/rules")
async def mgr_rules() -> dict[str, Any]:
    return {"data": {"affected_items": [{"id": 5763, "level": 12, "description": "sshd brute force"}, {"id": 550, "level": 10, "description": "FIM modified"}], "total_affected_items": 2}, "error": 0}


@mgr_app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def mgr_fallback(full_path: str) -> dict[str, Any]:
    return {"data": {"affected_items": [], "total_affected_items": 0, "total_failed_items": 0}, "error": 0}


# ---------------- Wazuh Indexer API (HTTP :19200) ----------------
idx_app = FastAPI()


@idx_app.get("/")
async def idx_root() -> dict[str, Any]:
    return {"name": "wazuh-indexer-lab", "cluster_name": "wazuh-cluster", "version": {"number": "2.16.0"}}


@idx_app.get("/_cluster/health")
async def idx_health() -> dict[str, Any]:
    return {"cluster_name": "wazuh-cluster", "status": "green", "number_of_nodes": 1}


@idx_app.api_route("/{index_name}/_search", methods=["GET", "POST"])
async def idx_search(index_name: str, request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:
        body = {}
    body_s = json.dumps(body)
    if "vulnerabilit" in index_name:
        hits = list(VULNS)
        if "Critical" in body_s:
            hits = [h for h in hits if h["_source"]["vulnerability"]["severity"] == "Critical"]
    else:
        hits = list(ALERTS)
        # Honor simple level gte filter if present
        if '"gte": 10' in body_s or '"gte":10' in body_s:
            hits = [h for h in hits if h["_source"]["rule"]["level"] >= 10]
        if '"gte": 12' in body_s or '"gte":12' in body_s:
            hits = [h for h in hits if h["_source"]["rule"]["level"] >= 12]

    aggs = {
        "by_level": {"buckets": [{"key": 12, "doc_count": 1}, {"key": 10, "doc_count": 1}, {"key": 7, "doc_count": 1}]},
        "by_agent": {"buckets": [{"key": "edge-fw-01.lab.internal", "doc_count": 2}, {"key": "web-dmz-02.lab.internal", "doc_count": 1}]},
        "by_rule": {"buckets": [{"key": "5763", "doc_count": 1}, {"key": "550", "doc_count": 1}, {"key": "4101", "doc_count": 1}]},
        "severity_counts": {"buckets": [{"key": "Critical", "doc_count": 1}, {"key": "High", "doc_count": 1}]},
    }
    return JSONResponse(
        {
            "took": 3,
            "timed_out": False,
            "hits": {"total": {"value": len(hits), "relation": "eq"}, "hits": hits},
            "aggregations": aggs,
        }
    )


def make_self_signed_cert(cert_dir: Path) -> tuple[str, str]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    import ipaddress

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(NOW - datetime.timedelta(days=1))
        .not_valid_after(NOW + datetime.timedelta(days=30))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path = cert_dir / "mgr.crt"
    key_path = cert_dir / "mgr.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
    return str(cert_path), str(key_path)


def start_simulators(cert_dir: Path) -> tuple[uvicorn.Server, uvicorn.Server]:
    cert_file, key_file = make_self_signed_cert(cert_dir)
    mgr_cfg = uvicorn.Config(mgr_app, host="127.0.0.1", port=55001, ssl_certfile=cert_file, ssl_keyfile=key_file, log_level="error")
    idx_cfg = uvicorn.Config(idx_app, host="127.0.0.1", port=19200, log_level="error")
    mgr_srv = uvicorn.Server(mgr_cfg)
    idx_srv = uvicorn.Server(idx_cfg)
    threading.Thread(target=mgr_srv.run, daemon=True).start()
    threading.Thread(target=idx_srv.run, daemon=True).start()
    time.sleep(1.0)
    print("[SIM] Wazuh Manager 4.14.11 HTTPS listening on 127.0.0.1:55001", flush=True)
    print("[SIM] Wazuh Indexer OpenSearch HTTP listening on 127.0.0.1:19200", flush=True)
    return mgr_srv, idx_srv
