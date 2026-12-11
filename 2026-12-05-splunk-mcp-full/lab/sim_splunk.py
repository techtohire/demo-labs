"""Isolated loopback HTTPS Splunk Enterprise 9.4 REST API simulator (127.0.0.1:18089).

Serves purely synthetic RFC 5737 SOC incident telemetry so splunk/splunk-mcp-server2
can be tested end-to-end without cloud accounts or production SIEMs.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi import FastAPI, Form, Request
from fastapi.responses import JSONResponse, PlainTextResponse

SYNTHETIC_EVENTS: list[dict[str, Any]] = [
    {
        "_time": "2026-12-05T14:02:11.000+00:00",
        "index": "netsec",
        "sourcetype": "pan:traffic",
        "host": "fw-edge-01.lab.internal",
        "src_ip": "198.51.100.77",
        "dest_ip": "192.0.2.25",
        "dest_port": "443",
        "action": "allowed",
        "bytes_out": "48210",
        "severity": "medium",
        "_raw": "2026-12-05 14:02:11 fw-edge-01.lab.internal TRAFFIC allow src=198.51.100.77 dst=192.0.2.25 dport=443 app=ssl",
    },
    {
        "_time": "2026-12-05T14:03:04.000+00:00",
        "index": "web_access",
        "sourcetype": "nginx:plus:kv",
        "host": "web-app-02.lab.internal",
        "src_ip": "198.51.100.77",
        "dest_ip": "192.0.2.25",
        "http_method": "POST",
        "uri_path": "/api/v1/upload?cmd=id",
        "status": "200",
        "severity": "high",
        "_raw": "2026-12-05 14:03:04 web-app-02.lab.internal POST /api/v1/upload?cmd=id 200 src=198.51.100.77 ua=curl/8.7.1",
    },
    {
        "_time": "2026-12-05T14:04:19.000+00:00",
        "index": "linux_secure",
        "sourcetype": "linux_secure",
        "host": "web-app-02.lab.internal",
        "src_ip": "192.0.2.25",
        "dest_ip": "192.0.2.40",
        "user": "svc-deploy",
        "action": "accepted",
        "severity": "critical",
        "_raw": "Dec  5 14:04:19 web-app-02.lab.internal sshd[4412]: Accepted publickey for svc-deploy from 192.0.2.25 to db-prod-01.lab.internal (192.0.2.40)",
    },
    {
        "_time": "2026-12-05T14:05:42.000+00:00",
        "index": "netsec",
        "sourcetype": "suricata:alert",
        "host": "ids-core-01.lab.internal",
        "src_ip": "192.0.2.40",
        "dest_ip": "203.0.113.99",
        "dest_port": "8443",
        "signature": "ET EXFIL Large Encrypted Archive Transfer to External Host",
        "bytes_out": "84210944",
        "severity": "critical",
        "_raw": "2026-12-05 14:05:42 ids-core-01.lab.internal ALERT ET EXFIL 84MB outbound 192.0.2.40 -> 203.0.113.99:8443 card=4532-0151-1283-0366 ssn=000-00-0000",
    },
]

INDEXES = [
    {"name": "netsec", "datatype": "event", "totalEventCount": "14820", "currentDBSizeMB": "42.5", "maxTotalDataSizeMB": "50000", "disabled": False},
    {"name": "web_access", "datatype": "event", "totalEventCount": "92410", "currentDBSizeMB": "118.2", "maxTotalDataSizeMB": "50000", "disabled": False},
    {"name": "linux_secure", "datatype": "event", "totalEventCount": "31205", "currentDBSizeMB": "64.0", "maxTotalDataSizeMB": "50000", "disabled": False},
]

SAVED_SEARCHES = [
    {
        "name": "SOC_Critical_Exfil_Triage",
        "search": "index=netsec severity=critical | stats count by src_ip, dest_ip, signature",
        "description": "High-confidence data exfiltration and lateral movement triage search",
        "is_scheduled": True,
        "cron_schedule": "*/5 * * * *",
        "next_scheduled_time": "2026-12-05T14:10:00+00:00",
        "actions": "notable",
    },
    {
        "name": "SOC_Web_Upload_Anomalies",
        "search": "index=web_access uri_path=\"*upload*\" status=200",
        "description": "Detects suspicious POST uploads to web tier",
        "is_scheduled": True,
        "cron_schedule": "*/10 * * * *",
        "next_scheduled_time": "2026-12-05T14:15:00+00:00",
        "actions": "notable",
    },
]


def ensure_self_signed_cert(cert_dir: Path) -> tuple[Path, Path]:
    cert_path = cert_dir / "splunk_sim.crt"
    key_path = cert_dir / "splunk_sim.key"
    if cert_path.exists() and key_path.exists():
        return cert_path, key_path
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1))
        .not_valid_after(dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


def _filter_events(spl: str) -> list[dict[str, Any]]:
    q = spl.lower()
    results = list(SYNTHETIC_EVENTS)
    for idx in ("netsec", "web_access", "linux_secure"):
        if f"index={idx}" in q:
            results = [e for e in results if e["index"] == idx]
            break
    if "severity=critical" in q:
        results = [e for e in results if e.get("severity") == "critical"]
    elif "severity=high" in q:
        results = [e for e in results if e.get("severity") in ("high", "critical")]
    if "198.51.100.77" in q:
        results = [e for e in results if "198.51.100.77" in json.dumps(e)]
    if "192.0.2.40" in q:
        results = [e for e in results if "192.0.2.40" in json.dumps(e)]
    return results


def build_app() -> FastAPI:
    app = FastAPI(title="Simulated Splunk 9.4 Management REST API")
    jobs: dict[str, list[dict[str, Any]]] = {}

    @app.get("/services/data/indexes")
    async def get_indexes() -> JSONResponse:
        return JSONResponse({"entry": [{"name": i["name"], "content": i} for i in INDEXES]})

    @app.get("/services/saved/searches")
    async def get_saved_searches() -> JSONResponse:
        return JSONResponse({"entry": [{"name": s["name"], "content": s} for s in SAVED_SEARCHES]})

    @app.post("/services/search/jobs/oneshot")
    async def search_oneshot(search: str = Form(...), count: int = Form(100)) -> JSONResponse:
        return JSONResponse({"results": _filter_events(search)[:count]})

    @app.post("/services/search/jobs/export")
    async def search_export(search: str = Form(...), count: int = Form(100)) -> PlainTextResponse:
        lines = [json.dumps({"result": e}) for e in _filter_events(search)[:count]]
        return PlainTextResponse("\n".join(lines), media_type="application/json")

    @app.post("/services/saved/searches/{search_name}/dispatch")
    async def dispatch_saved(search_name: str, request: Request) -> JSONResponse:
        sid = f"sim_{uuid.uuid4().hex[:10]}"
        match = next((s for s in SAVED_SEARCHES if s["name"] == search_name), None)
        spl = match["search"] if match else "index=netsec"
        jobs[sid] = _filter_events(spl)
        return JSONResponse({"sid": sid})

    @app.get("/services/search/jobs/{sid}")
    async def job_status(sid: str) -> JSONResponse:
        return JSONResponse({"entry": [{"name": sid, "content": {"dispatchState": "DONE", "isDone": True}}]})

    @app.get("/services/search/jobs/{sid}/results")
    async def job_results(sid: str) -> JSONResponse:
        return JSONResponse({"results": jobs.get(sid, [])})

    return app


def start_simulator(cert_dir: Path, port: int = 18089) -> uvicorn.Server:
    cert_path, key_path = ensure_self_signed_cert(cert_dir)
    cfg = uvicorn.Config(
        build_app(),
        host="127.0.0.1",
        port=port,
        ssl_certfile=str(cert_path),
        ssl_keyfile=str(key_path),
        log_level="warning",
    )
    srv = uvicorn.Server(cfg)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    time.sleep(1.0)
    print(f"[SIM] Splunk Enterprise 9.4 HTTPS REST listening on 127.0.0.1:{port}", flush=True)
    return srv
