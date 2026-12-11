"""Self-owned intentionally vulnerable Flask NetOps Diagnostics App for OpenAnt lab."""
import os
import sqlite3
import subprocess
from flask import Flask, jsonify, request

app = Flask(__name__)
DB_PATH = os.environ.get("NETOPS_DB", "/tmp/netops_inventory.db")
BACKUP_DIR = os.environ.get("NETOPS_BACKUPS", "/tmp/netops_backups")


@app.route("/api/ping", methods=["GET"])
def ping_device():
    """Run a diagnostic ping against a target host (INTENTIONALLY VULNERABLE: CWE-78)."""
    host = request.args.get("host", "127.0.0.1")
    output = subprocess.check_output(
        f"ping -c 1 {host}", shell=True, text=True, timeout=5
    )
    return jsonify({"host": host, "output": output})


@app.route("/api/device", methods=["GET"])
def lookup_device():
    """Look up a network device by hostname (INTENTIONALLY VULNERABLE: CWE-89)."""
    hostname = request.args.get("hostname", "")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    query = f"SELECT id, hostname, mgmt_ip, role FROM devices WHERE hostname = '{hostname}'"
    rows = cur.execute(query).fetchall()
    conn.close()
    return jsonify({"devices": rows})


@app.route("/api/backup", methods=["GET"])
def read_backup():
    """Return a saved router configuration backup (INTENTIONALLY VULNERABLE: CWE-22)."""
    filename = request.args.get("file", "core-rtr-01.cfg")
    full_path = os.path.join(BACKUP_DIR, filename)
    with open(full_path, "r", encoding="utf-8") as fh:
        data = fh.read()
    return jsonify({"file": filename, "content": data})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=18530, debug=False)
