#!/usr/bin/env python3
"""
Captures real settled QEMU framebuffer PNGs of Edge-IOSv using the local GNS3 MCP server
(never desktop recording!) and copies them into captures/.
"""
import json
import os
import shutil
import socket
import sys
import time
from pathlib import Path

GNS3_MCP_DIR = os.environ.get("GNS3_MCP_DIR", os.path.expanduser("~/gns3-mcp"))
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-crowdsec-routed-ips-bouncer")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"
CAPTURES.mkdir(parents=True, exist_ok=True)


def run_iosv_show(port: int, cmds):
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.settimeout(1.5)
    for c in cmds:
        s.sendall((c + "\r\n").encode())
        time.sleep(0.8)
        while True:
            try:
                if not s.recv(4096):
                    break
            except socket.timeout:
                break
    s.close()


def extract_saved_path(resp) -> Path:
    for item in resp:
        txt = item if isinstance(item, str) else getattr(item, "text", None)
        if not txt:
            continue
        try:
            d = json.loads(txt)
            for k in ("path", "file", "saved_to", "screenshot_path"):
                if k in d:
                    return Path(d[k])
        except Exception:
            if "saved to " in txt:
                return Path(txt.split("saved to ")[-1].strip().splitlines()[0].rstrip("."))
    raise RuntimeError(f"Could not find saved PNG path in capture_node_screen response: {resp!r}")


def main():
    sys.path.insert(0, GNS3_MCP_DIR)
    import gns3_mcp_server as g

    projs = json.loads(g.list_projects())["projects"]
    proj = next(p for p in projs if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    nodes = json.loads(g.list_nodes(pid))["nodes"]
    ios = next(n for n in nodes if n["name"] == "Edge-IOSv")
    nid = ios["node_id"]
    port = ios["console"]

    # 1. Capture settled running router prompt / boot state
    time.sleep(1.5)
    p1 = extract_saved_path(g.capture_node_screen(pid, nid, "boot-ready"))
    print("Capture 1:", p1)
    if p1.exists():
        shutil.copy2(p1, CAPTURES / "Edge-IOSv-boot.png")

    # 2. Send show ip ospf neighbor + show ip route ospf to console, let settle, then capture framebuffer
    run_iosv_show(port, ["", "enable", "terminal length 0", "show ip ospf neighbor", "show ip route ospf"])
    time.sleep(2.0)
    p2 = extract_saved_path(g.capture_node_screen(pid, nid, "ospf-routes"))
    print("Capture 2:", p2)
    if p2.exists():
        shutil.copy2(p2, CAPTURES / "Edge-IOSv-ospf-routes.png")


if __name__ == "__main__":
    main()
