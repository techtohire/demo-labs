#!/usr/bin/env python3
"""Local NetOps inventory and diagnostics Flask service (127.0.0.1 only)."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import tempfile

from flask import Flask, jsonify, request

app = Flask(__name__)

SAFE_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,63}$")
DB_PATH = os.environ.get(
    "NETOPS_DB_PATH", os.path.join(tempfile.gettempdir(), "netops_fixed.db")
)
DEFAULT_SEED = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "testdata", "devices.json")
)
DEVICES_JSON = os.environ.get("DEVICES_JSON", DEFAULT_SEED)


def init_db() -> None:
    with open(DEVICES_JSON, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    devices = payload.get("devices", [])

    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS devices")
        cur.execute(
            """
            CREATE TABLE devices (
                id INTEGER PRIMARY KEY,
                hostname TEXT NOT NULL,
                mgmt_ip TEXT NOT NULL,
                role TEXT NOT NULL,
                site TEXT NOT NULL,
                vlan INTEGER NOT NULL,
                interface TEXT NOT NULL,
                os_version TEXT NOT NULL,
                status TEXT NOT NULL
            )
            """
        )
        for dev in devices:
            cur.execute(
                """
                INSERT INTO devices
                    (id, hostname, mgmt_ip, role, site, vlan, interface, os_version, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dev["id"],
                    dev["hostname"],
                    dev["mgmt_ip"],
                    dev["role"],
                    dev["site"],
                    dev["vlan"],
                    dev["interface"],
                    dev["os_version"],
                    dev["status"],
                ),
            )
        conn.commit()
    finally:
        conn.close()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.route("/api/ping", methods=["GET"])
def api_ping():
    host = request.args.get("host", "")
    if not SAFE_HOSTNAME_RE.fullmatch(host):
        return jsonify({"error": "invalid host parameter"}), 400
    try:
        proc = subprocess.run(
            ["ping", "-c", "1", "-W", "1", host],
            shell=False,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        return jsonify(
            {"host": host, "reachable": proc.returncode == 0, "output": output}
        ), 200
    except subprocess.TimeoutExpired:
        return jsonify({"host": host, "reachable": False, "error": "timeout"}), 504


@app.route("/api/device", methods=["GET"])
def api_device():
    name = request.args.get("name", "")
    if not SAFE_HOSTNAME_RE.fullmatch(name):
        return jsonify({"error": "invalid name parameter"}), 400
    conn = get_db()
    try:
        cur = conn.cursor()
        rows = [
            dict(row)
            for row in cur.execute(
                "SELECT id, hostname, mgmt_ip, role, site, vlan, interface, "
                "os_version, status FROM devices WHERE hostname = ?",
                (name,),
            ).fetchall()
        ]
        return jsonify({"count": len(rows), "devices": rows}), 200
    finally:
        conn.close()


@app.route("/api/status", methods=["GET"])
def api_status():
    name = request.args.get("name", "")
    if not SAFE_HOSTNAME_RE.fullmatch(name):
        return jsonify({"error": "invalid hostname"}), 400
    conn = get_db()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT hostname, mgmt_ip, role, site, status FROM devices WHERE hostname = ?",
            (name,),
        ).fetchone()
        if row is None:
            return jsonify({"error": "device not found"}), 404
        return jsonify({"device": dict(row)}), 200
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "5050"))
    app.run(host="127.0.0.1", port=port, debug=False)
