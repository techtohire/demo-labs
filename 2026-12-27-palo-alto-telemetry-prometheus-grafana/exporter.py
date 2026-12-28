"""Read a fresh operational snapshot for every Prometheus scrape."""
import concurrent.futures as futures
import http.client
import os
from pathlib import Path
import re
import ssl
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from http.server import HTTPServer, BaseHTTPRequestHandler

HOST = os.environ["PAN_HOST"]
KEY = Path("/run/secrets/pan_key").read_text().strip()
TLS = ssl.create_default_context(cafile="/run/secrets/pan_ca")
PORTS = ("ethernet1/1", "ethernet1/2", "ethernet1/3")


def op(command):
    client = http.client.HTTPSConnection(HOST, timeout=3, context=TLS)
    try:
        body = urllib.parse.urlencode({"type": "op", "cmd": "<show>" + command + "</show>"})
        client.request("POST", "/api/", body, {"X-PAN-KEY": KEY,
                       "Content-Type": "application/x-www-form-urlencoded"})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("HTTP failure")
        root = ET.fromstring(response.read(2_000_000))
        if root.get("status") != "success" or root.find("result") is None:
            raise ValueError("Operation failed")
        return root.find("result")
    finally:
        client.close()


def integer(node, *paths):
    for path in paths:
        value = node.findtext(path)
        if value and value.strip().isdigit():
            return int(value)
    raise ValueError("Missing counter")


def interface(port):
    result = op(f"<interface>{port}</interface>")
    label = '{interface="' + port + '"}'
    state = result.findtext("hw/state", "").strip().lower()
    if state not in ("up", "down"):
        raise ValueError("Unknown interface state")
    rows = [f"pan_link_up{label} {int(state == 'up')}"]
    for metric, tags in {
        "rx_bytes": ("ibytes", "rx-bytes"),
        "tx_bytes": ("obytes", "tx-bytes"),
        "rx_packets": ("ipackets", "rx-packets"),
        "tx_packets": ("opackets", "tx-packets"),
        "rx_errors": ("ierrors", "rx-error", "rx-errors"),
        "tx_errors": ("oerrors", "tx-error", "tx-errors"),
        "rx_drops": ("idrops", "rx-drop", "rx-drops"),
        "tx_drops": ("odrops", "tx-drop", "tx-drops"),
    }.items():
        try:
            value = integer(result, *[".//" + tag for tag in tags])
        except ValueError:
            if metric.endswith(("errors", "drops")):
                continue
            raise
        rows.append(f"pan_{metric}_total{label} {value}")
    return rows


def sessions():
    r = op("<session><info/></session>")
    return [f"pan_sessions_active {integer(r, 'num-active')}",
            f"pan_sessions_per_second {integer(r, 'cps')}"]


def resources():
    text = " ".join(op("<system><resources/></system>").itertext())
    idle = re.search(r"([\d.]+)\s*%?\s*id\b", text)
    mem = re.search(r"([KMG]iB)\s+Mem\s*:\s*([\d.]+)\s+total[^\n]*?([\d.]+)\s+used", text)
    rows = []
    if idle:
        rows.append(f"pan_management_cpu_percent {100 - float(idle[1]):.2f}")
    if mem:
        rows.append(f"pan_management_memory_percent {100 * float(mem[3])/float(mem[2]):.2f}")
    if not rows:
        raise ValueError("Resource format unavailable")
    return rows


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            self.snapshot()
        except (BrokenPipeError, ConnectionResetError):
            print("Scraper disconnected before delivery", file=sys.stderr)

    def snapshot(self):
        if self.path != "/metrics":
            return self.send_error(404)
        rows = []
        with futures.ThreadPoolExecutor(max_workers=5) as pool:
            jobs = {p: pool.submit(interface, p) for p in PORTS}
            jobs.update(sessions=pool.submit(sessions), resources=pool.submit(resources))
            for name, job in jobs.items():
                try:
                    rows.extend(job.result())
                except Exception as error:
                    print(name, type(error).__name__, file=sys.stderr)
                    return self.send_error(503, "PAN-OS operation failed")
        body = ("\n".join(rows) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 9189), Handler).serve_forever()
