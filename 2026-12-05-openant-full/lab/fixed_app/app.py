"""Hardened Flask NetOps Diagnostics App after OpenAnt remediation."""
import os
import re
import sqlite3
import subprocess
from pathlib import Path
from flask import Flask, abort, jsonify, request

app = Flask(__name__)
DB_PATH = os.environ.get("NETOPS_DB", "/tmp/netops_inventory.db")
BACKUP_ROOT = Path(os.environ.get("NETOPS_BACKUPS", "/tmp/netops_backups")).resolve()
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,64}$")
SAFE_FILE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


@app.route("/api/ping", methods=["GET"])
def ping_device():
    """Run a diagnostic ping using allowlisted hostnames and shell=False."""
    host = request.args.get("host", "127.0.0.1")
    if not HOST_RE.fullmatch(host) or host.startswith("-"):
        abort(400, description="Invalid host parameter")
    output = subprocess.check_output(
        ["ping", "-c", "1", "--", host], shell=False, text=True, timeout=5
    )
    return jsonify({"host": host, "output": output})


@app.route("/api/device", methods=["GET"])
def lookup_device():
    """Look up a network device using a parameterized SQLite query."""
    hostname = request.args.get("hostname", "")
    if not HOST_RE.fullmatch(hostname):
        abort(400, description="Invalid hostname parameter")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    rows = cur.execute(
        "SELECT id, hostname, mgmt_ip, role FROM devices WHERE hostname = ?",
        (hostname,),
    ).fetchall()
    conn.close()
    return jsonify({"devices": rows})


@app.route("/api/backup", methods=["GET"])
def read_backup():
    """Return a saved router configuration strictly inside BACKUP_ROOT."""
    filename = request.args.get("file", "core-rtr-01.cfg")
    if not SAFE_FILE_RE.fullmatch(filename):
        abort(400, description="Invalid filename")
    candidate = (BACKUP_ROOT / filename).resolve()
    if not candidate.is_relative_to(BACKUP_ROOT) or not candidate.is_file():
        abort(403, description="Access denied")
    data = candidate.read_text(encoding="utf-8")
    return jsonify({"file": filename, "content": data})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=18530, debug=False)
