#!/usr/bin/env python3
"""DMZ Strict mTLS HTTPS Server (:8443) enforcing Smallstep Root CA client certificates."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import ssl

CERT_FILE = os.environ.get("TLS_CERT", "/etc/dmz-tls/server.crt")
KEY_FILE = os.environ.get("TLS_KEY", "/etc/dmz-tls/server.key")
CA_FILE = os.environ.get("TLS_CA", "/etc/dmz-tls/root_ca.crt")


class MtlsHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        cert = self.connection.getpeercert()
        subject = dict(x[0] for x in cert.get("subject", [])) if cert else {}
        serial = cert.get("serialNumber", "") if cert else ""
        payload = {
            "status": "MTLS_VERIFIED_BY_SMALLSTEP_PKI",
            "client_cn": subject.get("commonName", ""),
            "client_serial": serial,
            "tls_version": self.connection.version(),
            "cipher": self.connection.cipher()[0],
            "path": self.path,
        }
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=CERT_FILE, keyfile=KEY_FILE)
    ctx.load_verify_locations(cafile=CA_FILE)
    ctx.verify_mode = ssl.CERT_REQUIRED
    srv = ThreadingHTTPServer(("0.0.0.0", 8443), MtlsHandler)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
