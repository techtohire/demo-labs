#!/usr/bin/env python3
"""Zero-Trust AI Governance Gateway powered by microsoft/agent-governance-toolkit v4.1.0."""
import base64
import http.server
import json
import os
import urllib.request

from agent_os import PromptInjectionDetector
from agentmesh import AgentIdentity, AuditChain, AuditEntry
from hypervisor import KillSwitch
from hypervisor.security.kill_switch import KillReason

ADMIN_API_KEY = os.environ.get("AGT_ADMIN_KEY", "agt-killswitch-lab-key")
CORE_API_URL = os.environ.get("CORE_API_URL", "http://10.176.30.10:8000/exec")
REGISTRY_PATH = os.environ.get("AGT_REGISTRY_PATH", "/etc/agt/registered_agents.json")

DETECTOR = PromptInjectionDetector()
AUDIT_CHAIN = AuditChain()
KILL_SWITCH = KillSwitch()
KILLED_DIDS: set[str] = set()
REGISTERED: dict[str, dict] = {}


def load_registry():
    global REGISTERED
    with open(REGISTRY_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    REGISTERED = data


def verify_ed25519(did: str, message: bytes, sig_b64: str) -> tuple[bool, list[str]]:
    entry = REGISTERED.get(did)
    if not entry:
        return False, []
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(entry["public_key_b64"]))
        pub.verify(base64.b64decode(sig_b64), message)
        return True, entry.get("capabilities", [])
    except Exception:
        return False, []


def record_audit(did: str, action: str, outcome: str, decision: str, rule: str):
    AUDIT_CHAIN.add_entry(
        AuditEntry(
            event_type="ai_tool_invocation",
            agent_did=did or "did:mesh:unknown",
            action=action or "unknown",
            outcome=outcome,
            policy_decision=decision,
            matched_rule=rule,
        )
    )


class GatewayHandler(http.server.BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"status": "ok", "toolkit": "microsoft/agent-governance-toolkit", "registered_dids": list(REGISTERED.keys())})
        if self.path == "/audit":
            valid, err = AUDIT_CHAIN.verify_chain()
            return self._send(
                200,
                {
                    "chain_valid": valid,
                    "error": err,
                    "root_hash": AUDIT_CHAIN.get_root_hash(),
                    "entry_count": len(AUDIT_CHAIN._entries) if hasattr(AUDIT_CHAIN, "_entries") else len(AUDIT_CHAIN.entries),
                    "killed_dids": sorted(KILLED_DIDS),
                    "total_kills": KILL_SWITCH.total_kills,
                },
            )
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        body = json.loads(raw.decode() or "{}")

        if self.path == "/kill":
            if self.headers.get("X-API-Key") != ADMIN_API_KEY:
                return self._send(401, {"error": "unauthorized: missing or invalid X-API-Key"})
            did = body.get("agent_did", "")
            reason_name = body.get("reason", "BEHAVIORAL_DRIFT")
            reason = getattr(KillReason, reason_name, KillReason.MANUAL)
            kres = KILL_SWITCH.kill(agent_did=did, session_id="prod-netops-session", reason=reason, details=body.get("details", "admin kill switch"))
            KILLED_DIDS.add(did)
            record_audit(did, "hypervisor:kill_switch", "denied", "DENY", f"kill_switch:{reason.name}")
            return self._send(200, {"status": "killed", "agent_did": kres.agent_did, "reason": str(kres.reason), "total_kills": KILL_SWITCH.total_kills})

        if self.path != "/invoke":
            return self._send(404, {"error": "unknown endpoint"})

        did = body.get("agent_did", "")
        action = body.get("action", "")
        prompt = body.get("prompt", "")
        sig_b64 = body.get("signature_b64", "")
        canonical = f"{did}|{action}|{prompt}".encode("utf-8")

        # Gate 1: Hypervisor KillSwitch check
        if did in KILLED_DIDS:
            record_audit(did, action, "denied", "DENY", "hypervisor_kill_switch")
            return self._send(403, {"allowed": False, "gate": "hypervisor_kill_switch", "reason": f"Agent {did} terminated by KillSwitch"})

        # Gate 2: AgentMesh Ed25519 DID Signature verification
        sig_ok, caps = verify_ed25519(did, canonical, sig_b64)
        if not sig_ok:
            record_audit(did, action, "denied", "DENY", "invalid_ed25519_signature")
            return self._send(403, {"allowed": False, "gate": "agentmesh_identity", "reason": "Invalid or unregistered Ed25519 DID signature"})

        # Gate 3: Scoped Capability Check
        if action not in caps:
            record_audit(did, action, "denied", "DENY", "capability_violation")
            return self._send(403, {"allowed": False, "gate": "capability_policy", "reason": f"Action {action} outside granted capabilities {caps}"})

        # Gate 4: Agent OS PromptInjectionDetector
        inj = DETECTOR.detect(prompt)
        if inj.is_injection:
            record_audit(did, action, "denied", "DENY", f"prompt_injection:{inj.threat_level}")
            return self._send(403, {"allowed": False, "gate": "prompt_injection_detector", "threat_level": str(inj.threat_level), "reason": "Prompt injection detected and blocked"})

        # All 4 Zero-Trust Gates Passed -> Forward to Core-Router-API
        req = urllib.request.Request(
            CORE_API_URL,
            data=json.dumps({"agent_did": did, "action": action, "prompt": prompt}).encode(),
            headers={"Content-Type": "application/json", "X-AGT-Verified-DID": did},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            core_data = json.loads(resp.read().decode())

        record_audit(did, action, "success", "ALLOW", "zero_trust_verified")
        return self._send(200, {"allowed": True, "agent_did": did, "action": action, "core_response": core_data})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    load_registry()
    http.server.HTTPServer(("0.0.0.0", 8080), GatewayHandler).serve_forever()
