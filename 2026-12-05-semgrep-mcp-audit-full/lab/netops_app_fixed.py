#!/usr/bin/env python3
"""Hardened NetOps Inventory App (parameterized SQL, shell=False, yaml.safe_load)."""
import os
import sqlite3
import subprocess
import yaml


def get_api_secret() -> str:
    return os.environ.get("NETOPS_API_SECRET", "")


def lookup_device(conn: sqlite3.Connection, hostname: str):
    cur = conn.cursor()
    cur.execute("SELECT hostname, mgmt_ip, role FROM devices WHERE hostname = ?", (hostname,))
    return cur.fetchall()


def ping_device(target: str) -> str:
    proc = subprocess.run(["ping", "-c", "1", target], shell=False, capture_output=True, text=True)
    return proc.stdout


def load_topology(raw_yaml: str):
    return yaml.safe_load(raw_yaml)
