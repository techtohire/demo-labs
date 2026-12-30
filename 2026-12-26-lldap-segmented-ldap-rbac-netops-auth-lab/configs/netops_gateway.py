#!/usr/bin/env python3
"""
Core-NetOps-Gateway (:8080)
Authenticates HTTP Basic credentials live against LLDAP-Server (10.187.30.10:3890)
using pure RFC 4511 ASN.1 BER LDAPv3 Simple Bind + Group Membership Search.
"""
import base64
import json
import os
import socket
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

LDAP_HOST = os.environ.get("LDAP_HOST", "10.187.30.10")
LDAP_PORT = int(os.environ.get("LDAP_PORT", "3890"))
LDAP_BASE_DN = os.environ.get("LDAP_BASE_DN", "dc=netops,dc=lab")
LDAP_BIND_USER = os.environ.get("LDAP_BIND_USER", "admin")
LDAP_BIND_PASS = os.environ.get("LDAP_BIND_PASS", "LabAdminPass180!")

AUDIT_LOG = []
RESETS_EXECUTED = 0


def ber_len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def ber_tlv(tag, val):
    return bytes([tag]) + ber_len(len(val)) + val


def ber_int(n):
    b = n.to_bytes(max(1, (n.bit_length() + 8) // 8), "big", signed=True)
    return ber_tlv(0x02, b)


def ber_oct(s):
    return ber_tlv(0x04, s.encode() if isinstance(s, str) else s)


def ber_seq(items):
    return ber_tlv(0x30, b"".join(items))


def read_ber(sock):
    tag = sock.recv(1)
    if not tag:
        return b""
    b0 = sock.recv(1)[0]
    if b0 < 0x80:
        ln = b0
        hdr = tag + bytes([b0])
    else:
        nb = b0 & 0x7F
        ln_bytes = sock.recv(nb)
        ln = int.from_bytes(ln_bytes, "big")
        hdr = tag + bytes([b0]) + ln_bytes
    buf = b""
    while len(buf) < ln:
        chunk = sock.recv(ln - len(buf))
        if not chunk:
            break
        buf += chunk
    return hdr + buf


def ldap_authenticate_and_get_groups(uid, password):
    """Perform real RFC 4511 LDAPv3 Simple Bind as user, then search ou=groups for member=dn."""
    if not uid or not password:
        return False, []
    s = socket.create_connection((LDAP_HOST, LDAP_PORT), timeout=5)
    try:
        user_dn = f"uid={uid},ou=people,{LDAP_BASE_DN}"
        bind_req = ber_tlv(0x60, ber_int(3) + ber_oct(user_dn) + ber_tlv(0x80, password.encode()))
        s.sendall(ber_seq([ber_int(1), bind_req]))
        resp = read_ber(s)
        if b"\x0a\x01\x00" not in resp:
            return False, []

        # Bind as directory reader to resolve live group memberships (no stale cache!)
        admin_dn = f"uid={LDAP_BIND_USER},ou=people,{LDAP_BASE_DN}"
        s.sendall(ber_seq([ber_int(2), ber_tlv(0x60, ber_int(3) + ber_oct(admin_dn) + ber_tlv(0x80, LDAP_BIND_PASS.encode()))]))
        _ = read_ber(s)

        flt = ber_tlv(0xA3, ber_oct("member") + ber_oct(user_dn))
        attrs = ber_seq([ber_oct("cn")])
        srch = ber_tlv(
            0x63,
            ber_oct(f"ou=groups,{LDAP_BASE_DN}")
            + ber_tlv(0x0A, b"\x02")
            + ber_tlv(0x0A, b"\x00")
            + ber_int(0)
            + ber_int(0)
            + ber_tlv(0x01, b"\x00")
            + flt
            + attrs,
        )
        s.sendall(ber_seq([ber_int(3), srch]))
        groups = []
        while True:
            pkt = read_ber(s)
            if not pkt:
                break
            if b"\x65" in pkt and b"\x0a\x01\x00" in pkt and b"\x64" not in pkt:
                break
            for gname in ("netops_admins", "netops_readonly", "lldap_admin"):
                if gname.encode() in pkt and gname not in groups:
                    groups.append(gname)
        return True, groups
    finally:
        s.close()


class NetOpsHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _check_auth(self):
        hdr = self.headers.get("Authorization", "")
        if not hdr.startswith("Basic "):
            return None, []
        try:
            decoded = base64.b64decode(hdr.split(" ", 1)[1]).decode()
            uid, pw = decoded.split(":", 1)
        except Exception:
            return None, []
        ok, groups = ldap_authenticate_and_get_groups(uid, pw)
        return (uid if ok else None), groups

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"status": "ok", "ldap_target": f"{LDAP_HOST}:{LDAP_PORT}"})
        if self.path == "/audit":
            return self._send(200, {"resets_executed": RESETS_EXECUTED, "decisions": AUDIT_LOG})
        if self.path == "/bgp/status":
            uid, groups = self._check_auth()
            if not uid:
                AUDIT_LOG.append({"ts": int(time.time()), "path": self.path, "user": "anonymous", "decision": "401_UNAUTHORIZED"})
                return self._send(401, {"error": "LDAP authentication failed"})
            if not any(g in groups for g in ("netops_admins", "netops_readonly")):
                AUDIT_LOG.append({"ts": int(time.time()), "path": self.path, "user": uid, "groups": groups, "decision": "403_FORBIDDEN"})
                return self._send(403, {"error": "Missing netops_admins or netops_readonly group", "groups": groups})
            AUDIT_LOG.append({"ts": int(time.time()), "path": self.path, "user": uid, "groups": groups, "decision": "200_ALLOW_READ"})
            return self._send(200, {
                "user": uid,
                "groups": groups,
                "bgp_peers": [
                    {"peer": "198.51.100.1", "asn": 65501, "state": "Established", "prefixes": 42},
                    {"peer": "198.51.100.2", "asn": 65502, "state": "Established", "prefixes": 38},
                ],
                "resets_executed": RESETS_EXECUTED,
            })
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        global RESETS_EXECUTED
        length = int(self.headers.get("Content-Length", "0"))
        if length:
            _ = self.rfile.read(length)
        if self.path == "/bgp/reset":
            uid, groups = self._check_auth()
            if not uid:
                AUDIT_LOG.append({"ts": int(time.time()), "path": self.path, "user": "anonymous", "decision": "401_UNAUTHORIZED"})
                return self._send(401, {"error": "LDAP authentication failed"})
            if "netops_admins" not in groups:
                AUDIT_LOG.append({"ts": int(time.time()), "path": self.path, "user": uid, "groups": groups, "decision": "403_FORBIDDEN_REQUIRES_ADMIN"})
                return self._send(403, {"error": "Requires netops_admins LDAP group", "user": uid, "groups": groups})
            RESETS_EXECUTED += 1
            AUDIT_LOG.append({"ts": int(time.time()), "path": self.path, "user": uid, "groups": groups, "decision": "200_ALLOW_ADMIN_RESET"})
            return self._send(200, {"status": "bgp_session_reset_executed", "user": uid, "groups": groups, "resets_executed": RESETS_EXECUTED})
        return self._send(404, {"error": "not_found"})


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), NetOpsHandler).serve_forever()
