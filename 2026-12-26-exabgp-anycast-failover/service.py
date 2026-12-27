from http.server import BaseHTTPRequestHandler, HTTPServer
from socket import gethostname


class Endpoint(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()
        self.wfile.write(f"{gethostname()}  HTTP OK\n".encode())


# Avoid reverse DNS during startup in the isolated namespace.
from socketserver import TCPServer


class Server(HTTPServer):
    server_bind = TCPServer.server_bind


Server(("203.0.113.80", 8080), Endpoint).serve_forever()
