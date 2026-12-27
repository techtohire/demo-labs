#!/usr/bin/env python3
"""Zero-dependency pure-Python RFC 7517/7519 OIDC Discovery + RS256 JWKS Identity Provider on :5556."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import hashlib
import json
import math
import secrets
import time
import urllib.parse

KID = "corp-idp-rs256-2026"
ISSUER = "http://10.250.30.10:5556"
# RFC 3447 DigestInfo prefix for SHA-256
SHA256_ASN1_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def is_probable_prime(n: int, k: int = 16) -> bool:
    if n < 2:
        return False
    small = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
    for p in small:
        if n == p:
            return True
        if n % p == 0:
            return False
    r, d = 0, n - 1
    while d % 2 == 0:
        r += 1
        d //= 2
    for _ in range(k):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def gen_prime(bits: int) -> int:
    while True:
        cand = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if is_probable_prime(cand):
            return cand


def gen_rsa_2048():
    e = 65537
    while True:
        p = gen_prime(1024)
        q = gen_prime(1024)
        if p == q:
            continue
        phi = (p - 1) * (q - 1)
        if math.gcd(e, phi) == 1:
            n = p * q
            d = pow(e, -1, phi)
            return n, e, d


RSA_N, RSA_E, RSA_D = gen_rsa_2048()
KEY_LEN = (RSA_N.bit_length() + 7) // 8
JWKS = {
    "keys": [
        {
            "kty": "RSA",
            "alg": "RS256",
            "use": "sig",
            "kid": KID,
            "n": b64url(RSA_N.to_bytes(KEY_LEN, "big")),
            "e": b64url(RSA_E.to_bytes((RSA_E.bit_length() + 7) // 8, "big")),
        }
    ]
}


def sign_rs256_jwt(payload: dict) -> str:
    header = {"alg": "RS256", "typ": "JWT", "kid": KID}
    signing_input = (
        f"{b64url(json.dumps(header, separators=(',', ':')).encode())}."
        f"{b64url(json.dumps(payload, separators=(',', ':')).encode())}"
    )
    digest = hashlib.sha256(signing_input.encode("ascii")).digest()
    t = SHA256_ASN1_PREFIX + digest
    ps = b"\xff" * (KEY_LEN - len(t) - 3)
    em = b"\x00\x01" + ps + b"\x00" + t
    sig_int = pow(int.from_bytes(em, "big"), RSA_D, RSA_N)
    return f"{signing_input}.{b64url(sig_int.to_bytes(KEY_LEN, 'big'))}"


class OidcHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _json(self, code, obj):
        body = json.dumps(obj, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/.well-known/openid-configuration":
            self._json(
                200,
                {
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token",
                    "userinfo_endpoint": f"{ISSUER}/userinfo",
                    "jwks_uri": f"{ISSUER}/jwks.json",
                    "response_types_supported": ["code"],
                    "subject_types_supported": ["public"],
                    "id_token_signing_alg_values_supported": ["RS256"],
                },
            )
            return
        if parsed.path == "/jwks.json":
            self._json(200, JWKS)
            return
        if parsed.path == "/issue":
            qs = urllib.parse.parse_qs(parsed.query)
            email = qs.get("email", ["alice@corp.example"])[0]
            sub = qs.get("sub", [email.split("@")[0]])[0]
            now = int(time.time())
            token = sign_rs256_jwt(
                {
                    "iss": ISSUER,
                    "sub": sub,
                    "aud": "corp-zero-trust-gw",
                    "email": email,
                    "email_verified": True,
                    "preferred_username": sub,
                    "iat": now,
                    "exp": now + 3600,
                }
            )
            self._json(200, {"email": email, "sub": sub, "id_token": token})
            return
        self._json(404, {"error": "not_found"})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 5556), OidcHandler).serve_forever()
