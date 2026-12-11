"""
networktool - a tiny intentionally-vulnerable Flask app for local AppSec testing.

LAB ONLY. Runs on loopback (127.0.0.1). Only scan or test systems you own or are
authorized to test. All sample addresses are RFC 5737 documentation ranges.
"""
import os
import sqlite3
import subprocess
from flask import Flask, request, jsonify

app = Flask(__name__)
DB = "./lab"


def init_db():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS hosts (id INTEGER PRIMARY KEY, name TEXT, ip TEXT)")
    con.execute("DELETE FROM hosts")
    con.executemany(
        "INSERT INTO hosts (name, ip) VALUES (?, ?)",
        [("edge-rtr1", "192.0.2.1"), ("core-sw1", "192.0.2.2"), ("mgmt-host", "198.51.100.10")],
    )
    con.commit()
    con.close()


@app.route("/")
def index():
    return "networktool lab - endpoints: /ping?host=, /lookup?name=\n"


@app.route("/ping")
def ping():
    # VULN: OS command injection - user input flows into a shell command unsanitized.
    host = request.args.get("host", "127.0.0.1")
    cmd = "ping -c 1 " + host
    output = subprocess.check_output(cmd, shell=True, stderr=subprocess.STDOUT)
    return output


@app.route("/lookup")
def lookup():
    # VULN: SQL injection - user input concatenated straight into the query.
    name = request.args.get("name", "")
    con = sqlite3.connect(DB)
    query = "SELECT id, name, ip FROM hosts WHERE name = '" + name + "'"
    rows = con.execute(query).fetchall()
    con.close()
    return jsonify(rows)


if __name__ == "__main__":
    init_db()
    # Loopback only. Never bind to a public interface in a lab.
    app.run(host="127.0.0.1", port=5000)
