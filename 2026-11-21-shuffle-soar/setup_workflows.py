#!/usr/bin/env python3
"""Create and verify the 3 Shuffle SOAR demo workflows via Shuffle's REST API."""
import http.cookiejar
import json
import time
import urllib.request
import uuid

BASE = "http://127.0.0.1:5001"
LAB_API = "http://lab-host.example:8899"

TOOLS_ID = "e67208d8-0312-4935-a6a2-3319fd5eb185"
HTTP_ID = "b13f83fe-64a9-4b29-8b78-c758314c5dcd"


def make_opener():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    req = urllib.request.Request(
        f"{BASE}/api/v1/login",
        data=json.dumps({"username": "labadmin", "password": "<lab-password>"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    op.open(req).read()
    return op


def api_req(op, method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    raw = op.open(req).read()
    return json.loads(raw) if raw else {}


def build_wf1():
    a1_id = str(uuid.uuid4())
    a2_id = str(uuid.uuid4())
    return {
        "id": str(uuid.uuid4()),
        "name": "01-IOC-Extraction-Triage",
        "description": "Extract IPv4, domain, and SHA-256 IOCs from an unstructured firewall/IDS alert using Shuffle Tools.",
        "start": a1_id,
        "tags": ["triage", "ioc", "network-sec"],
        "actions": [
            {
                "id": a1_id,
                "name": "parse_ioc",
                "label": "parse_alert_iocs",
                "app_name": "Shuffle Tools",
                "app_version": "1.2.0",
                "app_id": TOOLS_ID,
                "environment": "Shuffle",
                "isStartNode": True,
                "position": {"x": 200, "y": 150},
                "parameters": [
                    {
                        "name": "input_string",
                        "value": "ALERT: edge-fw-01.lab.internal detected C2 beacon from 198.51.100.42 and secondary scan from 203.0.113.77 targeting malicious-c2.lab.internal (sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855)",
                    },
                    {"name": "input_type", "value": "all"},
                ],
            },
            {
                "id": a2_id,
                "name": "repeat_back_to_me",
                "label": "summarize_iocs",
                "app_name": "Shuffle Tools",
                "app_version": "1.2.0",
                "app_id": TOOLS_ID,
                "environment": "Shuffle",
                "isStartNode": False,
                "position": {"x": 540, "y": 150},
                "parameters": [
                    {"name": "call", "value": "Extracted IOCs: $parse_alert_iocs"},
                ],
            },
        ],
        "branches": [
            {"id": str(uuid.uuid4()), "source_id": a1_id, "destination_id": a2_id}
        ],
        "triggers": [],
    }


def build_wf2():
    t1_id = str(uuid.uuid4())
    a1_id = str(uuid.uuid4())
    a2_id = str(uuid.uuid4())
    hook_id = f"webhook_{uuid.uuid4()}"
    return {
        "id": str(uuid.uuid4()),
        "name": "02-Webhook-Auto-Block-NGFW",
        "description": "Receive a SIEM/IDS alert via Webhook and automatically block the offending IP on the local mock NGFW API.",
        "start": a1_id,
        "tags": ["webhook", "ngfw", "response"],
        "actions": [
            {
                "id": a1_id,
                "name": "POST",
                "label": "block_on_ngfw",
                "app_name": "http",
                "app_version": "1.4.0",
                "app_id": HTTP_ID,
                "environment": "Shuffle",
                "isStartNode": True,
                "position": {"x": 420, "y": 150},
                "parameters": [
                    {"name": "url", "value": f"{LAB_API}/api/v1/firewall/block"},
                    {
                        "name": "body",
                        "value": '{"ip": "$exec.src_ip", "reason": "$exec.alert_name", "device": "edge-fw-01.lab.internal"}',
                    },
                    {"name": "headers", "value": "Content-Type: application/json"},
                    {"name": "verify", "value": "false"},
                ],
            },
            {
                "id": a2_id,
                "name": "repeat_back_to_me",
                "label": "confirm_block_result",
                "app_name": "Shuffle Tools",
                "app_version": "1.2.0",
                "app_id": TOOLS_ID,
                "environment": "Shuffle",
                "isStartNode": False,
                "position": {"x": 740, "y": 150},
                "parameters": [
                    {"name": "call", "value": "NGFW Response: $block_on_ngfw.body"},
                ],
            },
        ],
        "branches": [
            {"id": str(uuid.uuid4()), "source_id": t1_id, "destination_id": a1_id},
            {"id": str(uuid.uuid4()), "source_id": a1_id, "destination_id": a2_id},
        ],
        "triggers": [
            {
                "id": t1_id,
                "name": "SIEM Alert Webhook",
                "label": "SIEM Alert Webhook",
                "trigger_type": "WEBHOOK",
                "status": "running",
                "environment": "Shuffle",
                "position": {"x": 120, "y": 150},
                "parameters": [
                    {"name": "url", "value": f"http://127.0.0.1:5001/api/v1/hooks/{hook_id}"},
                    {"name": "tmp", "value": hook_id},
                ],
            }
        ],
    }


def build_wf3():
    a1_id = str(uuid.uuid4())
    a2_id = str(uuid.uuid4())
    a3_id = str(uuid.uuid4())
    a4_id = str(uuid.uuid4())
    return {
        "id": str(uuid.uuid4()),
        "name": "03-TI-Enrichment-Conditional-Response",
        "description": "Enrich an IP against local Threat Intel API, then branch: malicious blocks on NGFW + creates critical ticket; benign logs low-priority ticket.",
        "start": a1_id,
        "tags": ["enrichment", "branching", "soar"],
        "actions": [
            {
                "id": a1_id,
                "name": "GET",
                "label": "lookup_threat_intel",
                "app_name": "http",
                "app_version": "1.4.0",
                "app_id": HTTP_ID,
                "environment": "Shuffle",
                "isStartNode": True,
                "position": {"x": 160, "y": 220},
                "parameters": [
                    {"name": "url", "value": f"{LAB_API}/api/v1/ti/ip/$exec.src_ip"},
                    {"name": "verify", "value": "false"},
                ],
            },
            {
                "id": a2_id,
                "name": "POST",
                "label": "block_malicious_ip",
                "app_name": "http",
                "app_version": "1.4.0",
                "app_id": HTTP_ID,
                "environment": "Shuffle",
                "isStartNode": False,
                "position": {"x": 520, "y": 100},
                "parameters": [
                    {"name": "url", "value": f"{LAB_API}/api/v1/firewall/block"},
                    {
                        "name": "body",
                        "value": '{"ip": "$exec.src_ip", "reason": "High TI risk score ($lookup_threat_intel.body.risk_score)", "device": "edge-fw-01.lab.internal"}',
                    },
                    {"name": "headers", "value": "Content-Type: application/json"},
                    {"name": "verify", "value": "false"},
                ],
            },
            {
                "id": a3_id,
                "name": "POST",
                "label": "escalate_critical_ticket",
                "app_name": "http",
                "app_version": "1.4.0",
                "app_id": HTTP_ID,
                "environment": "Shuffle",
                "isStartNode": False,
                "position": {"x": 840, "y": 100},
                "parameters": [
                    {"name": "url", "value": f"{LAB_API}/api/v1/tickets"},
                    {
                        "name": "body",
                        "value": '{"severity": "critical", "title": "Auto-blocked malicious IP $exec.src_ip ($lookup_threat_intel.body.category)", "source_ip": "$exec.src_ip"}',
                    },
                    {"name": "headers", "value": "Content-Type: application/json"},
                    {"name": "verify", "value": "false"},
                ],
            },
            {
                "id": a4_id,
                "name": "POST",
                "label": "log_benign_ticket",
                "app_name": "http",
                "app_version": "1.4.0",
                "app_id": HTTP_ID,
                "environment": "Shuffle",
                "isStartNode": False,
                "position": {"x": 520, "y": 340},
                "parameters": [
                    {"name": "url", "value": f"{LAB_API}/api/v1/tickets"},
                    {
                        "name": "body",
                        "value": '{"severity": "low", "title": "Benign IP $exec.src_ip ($lookup_threat_intel.body.verdict) - no block needed", "source_ip": "$exec.src_ip"}',
                    },
                    {"name": "headers", "value": "Content-Type: application/json"},
                    {"name": "verify", "value": "false"},
                ],
            },
        ],
        "branches": [
            {
                "id": str(uuid.uuid4()),
                "source_id": a1_id,
                "destination_id": a2_id,
                "conditions": [
                    {
                        "source": {"value": "$lookup_threat_intel.body.verdict"},
                        "condition": {"value": "equals"},
                        "destination": {"value": "malicious"},
                    }
                ],
            },
            {"id": str(uuid.uuid4()), "source_id": a2_id, "destination_id": a3_id},
            {
                "id": str(uuid.uuid4()),
                "source_id": a1_id,
                "destination_id": a4_id,
                "conditions": [
                    {
                        "source": {"value": "$lookup_threat_intel.body.verdict"},
                        "condition": {"value": "equals"},
                        "destination": {"value": "benign"},
                    }
                ],
            },
        ],
        "triggers": [],
    }


def main():
    op = make_opener()
    for w in api_req(op, "GET", "/api/v1/workflows"):
        if w.get("name", "").startswith(("01-", "02-", "03-")):
            api_req(op, "DELETE", f"/api/v1/workflows/{w['id']}")
            print(f"DELETED old {w['name']}")
    created = {}
    for builder in (build_wf1, build_wf2, build_wf3):
        wf = builder()
        res = api_req(op, "POST", "/api/v1/workflows", wf)
        wid = res.get("id") or wf["id"]
        created[wf["name"]] = wid
        if wf["triggers"]:
            created[wf["name"] + "_webhook"] = wf["triggers"][0]["parameters"][0]["value"]
        print(f"CREATED {wf['name']}: {wid}")
    with open("e:/fortinet/.video/workflows_meta.json", "w") as f:
        json.dump(created, f, indent=2)


if __name__ == "__main__":
    main()
