"""netinv - a tiny SYNTHETIC 'network inventory' web app for a Semgrep lab.
LAB ONLY: runs on loopback, uses RFC5737/TEST-NET addresses, .example names and FAKE
credentials. Every function below contains a DELIBERATE vulnerability for the scanner to find."""
import hashlib
import sqlite3
import subprocess

import requests
import yaml
from flask import Flask, jsonify, request

app = Flask(__name__)

# VULN 1: hardcoded cloud credentials / API token (FAKE, lab-only) used to back up inventory
AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET_ACCESS_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"

DB_PATH = "file::memory:?cache=shared"


def _db():
    conn = sqlite3.connect(DB_PATH, uri=True)
    conn.execute("CREATE TABLE IF NOT EXISTS devices (name TEXT, mgmt_ip TEXT, role TEXT)")
    return conn


@app.route("/ping")
def ping():
    # VULN 2: command injection via subprocess shell=True on user input
    host = request.args.get("host", "")
    out = subprocess.check_output("ping -c 1 " + host, shell=True)
    return out


@app.route("/device")
def device():
    # VULN 3: SQL injection via string concatenation
    name = request.args.get("name", "")
    conn = _db()
    rows = conn.execute("SELECT * FROM devices WHERE name = '" + name + "'").fetchall()
    return jsonify(rows)


@app.route("/import_config", methods=["POST"])
def import_config():
    # VULN 4: unsafe YAML deserialization (yaml.load without SafeLoader)
    data = request.get_data()
    cfg = yaml.load(data)
    return jsonify({"loaded": bool(cfg)})


def fetch_device_facts(mgmt_ip):
    # VULN 5: TLS certificate verification disabled
    url = "https://" + mgmt_ip + "/restconf/data/facts"
    resp = requests.get(url, verify=False, timeout=5,
                        headers={"Authorization": "Bearer " + AWS_SECRET_ACCESS_KEY})
    return resp.text


def store_password(password):
    # VULN 6: weak hash (MD5) used for passwords
    return hashlib.md5(password.encode()).hexdigest()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001)
