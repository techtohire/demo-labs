#!/usr/bin/env python3
"""SYNTHETIC lab attack surface, all on 127.0.0.1 (loopback). Three mock web services under
.test/.example names (via /etc/hosts), each staging a realistic exposure whose response
genuinely matches a real nuclei community template. NO real hosts, domains, people, or secrets:
every credential/host below is fake and uses RFC5737 documentation ranges. Nothing leaves loopback."""
import http.server, socketserver, threading, sys, os

# ---- staged responses (synthetic) ----
LARAVEL_ENV = (
"APP_NAME=ExampleShop\n"
"APP_ENV=production\n"
"APP_KEY=base64:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=\n"   # fake
"APP_DEBUG=true\n"
"APP_URL=http://shop.example.test\n"
"DB_HOST=198.51.100.20\n"                                          # RFC5737 (fake)
"DB_DATABASE=shop\n"
"DB_USERNAME=shop_app\n"
"DB_PASSWORD=NOT_A_REAL_PASSWORD_lab_only\n"                       # fake
"MAIL_HOST=203.0.113.25\n"                                         # RFC5737 (fake)
)
GIT_CONFIG = (
"[core]\n"
"\trepositoryformatversion = 0\n"
"\tfilemode = true\n"
"[remote \"origin\"]\n"
"\turl = https://ci-bot:NOT_A_REAL_TOKEN_lab@git.example.test/shop/web.git\n"  # fake creds
"\tfetch = +refs/heads/*:refs/remotes/origin/*\n"
)
SWAGGER_JSON = (
'{"swagger":"2.0","info":{"title":"Example Shop API","version":"1.3.0","description":"Internal orders API"},'
'"host":"api.example.test","basePath":"/v1","schemes":["http"],'
'"paths":{"/orders":{"get":{"summary":"List all orders"}},'
'"/users/{id}":{"get":{"summary":"Get user by id"}},'
'"/internal/debug":{"get":{"summary":"Debug endpoint (should not be public)"}}}}'
)
# phpMyAdmin login page (version 4.8.4 = outdated). Matches: name="pma_username, alt="phpMyAdmin, /pmahomme/, v=4.8.4
PMA_PAGE = (
'<!DOCTYPE html><html><head><title>phpMyAdmin</title>'
'<link rel="stylesheet" href="/pmahomme/css/theme.css?v=4.8.4">'
'</head><body><img alt="phpMyAdmin" src="/pmahomme/img/logo.png?v=4.8.4">'
'<form action="index.php" method="post">'
'<input type="text" name="pma_username" value="">'
'<input type="password" name="pma_password" value="">'
'<input type="submit" value="Go"></form>'
'<div class="footer">phpMyAdmin 4.8.4</div></body></html>'
)

def make_handler(service):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def version_string(self):
            return SERVER_BANNERS[service]
        def _send(self, code, body, ctype, extra_server=None):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            p = self.path.split("?")[0]
            if service == "shop":
                if p == "/.env":
                    return self._send(200, LARAVEL_ENV, "text/plain; charset=utf-8")
                return self._send(200, "<html><body>Example Shop</body></html>", "text/html")
            if service == "api":
                if p in ("/swagger.json","/api/swagger.json","/v2/api-docs","/api-docs"):
                    return self._send(200, SWAGGER_JSON, "application/json")
                if p == "/.git/config":
                    return self._send(200, GIT_CONFIG, "text/plain; charset=utf-8")
                return self._send(200, "<html><body>Example API</body></html>", "text/html")
            if service == "admin":
                if p in ("/","/index.php","/phpmyadmin/","/phpMyAdmin/"):
                    return self._send(200, PMA_PAGE, "text/html; charset=utf-8")
                return self._send(404, "<html><body>not found</body></html>", "text/html")
            return self._send(404, "nope", "text/plain")
    return H

SERVER_BANNERS = {
  "shop":  "nginx/1.14.0",        # outdated (2018)
  "api":   "Apache/2.4.29 (Ubuntu)",  # outdated (2017)
  "admin": "Apache/2.4.29 (Ubuntu)",
}
PORTS = {"shop": 8081, "api": 8082, "admin": 8083}

servers = []
for svc, port in PORTS.items():
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), make_handler(svc))
    httpd.daemon_threads = True
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    servers.append(httpd)
    print(f"[mock] {svc} on 127.0.0.1:{port}", flush=True)

with open(os.path.join(os.path.dirname(__file__), "..", "out", "mock.pid"), "w") as f:
    f.write(str(os.getpid()))
print(f"[mock] pid={os.getpid()} ready", flush=True)
try:
    threading.Event().wait()
except KeyboardInterrupt:
    pass
