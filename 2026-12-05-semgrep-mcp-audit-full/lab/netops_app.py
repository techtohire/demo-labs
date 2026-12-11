#!/usr/bin/env python3
"""Synthetic NetOps Inventory App (intentionally vulnerable for local Semgrep MCP lab)."""
import sqlite3
import subprocess
import yaml

API_SECRET = "netops-hardcoded-lab-secret-998877"


def lookup_device(conn: sqlite3.Connection, hostname: str):
    cur = conn.cursor()
    query = f"SELECT hostname, mgmt_ip, role FROM devices WHERE hostname = '{hostname}'"
    cur.execute(query)
    return cur.fetchall()


def ping_device(target: str) -> str:
    proc = subprocess.run(f"ping -c 1 {target}", shell=True, capture_output=True, text=True)
    return proc.stdout


def load_topology(raw_yaml: str):
    return yaml.load(raw_yaml, Loader=yaml.UnsafeLoader)
