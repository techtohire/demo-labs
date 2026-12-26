#!/usr/bin/env python3
"""
Captures authentic QEMU VGA framebuffer screenshots of Edge-IOSv via the local GNS3 MCP server
(never desktop recording!) and copies them into captures/.

Usage:
  python3 scripts/capture_iosv_screens.py [label]
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

GNS3_MCP_DIR = os.environ.get("GNS3_MCP_DIR", os.path.expanduser("~/gns3-mcp"))
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-vector-secops-telemetry-pipeline")
NODE_NAME = os.environ.get("GNS3_NODE_NAME", "Edge-IOSv")
LABEL = sys.argv[1] if len(sys.argv) > 1 else "boot"
OUT_DIR = Path(__file__).resolve().parent.parent / "captures"


def main():
    sys.path.insert(0, GNS3_MCP_DIR)
    import gns3_mcp_server as mcp

    projs = json.loads(mcp.list_projects())
    pid = next(p["project_id"] for p in projs["projects"] if p["name"] == PROJECT_NAME)
    nodes = json.loads(mcp.list_nodes(pid))
    nid = next(n["node_id"] for n in nodes["nodes"] if n["name"] == NODE_NAME)

    res = mcp.capture_node_screen(pid, nid, LABEL)
    saved_path = None
    if isinstance(res, list):
        for item in res:
            s = str(item)
            m = re.search(r"(/[^\"'\s]+\.png)", s)
            if m:
                saved_path = m.group(1)
                break
    elif isinstance(res, str):
        m = re.search(r"(/[^\"'\s]+\.png)", res)
        if m:
            saved_path = m.group(1)

    if not saved_path or not Path(saved_path).exists():
        raise RuntimeError(f"Could not locate captured PNG from gns3-mcp result: {res}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dst = OUT_DIR / f"{NODE_NAME}-{LABEL}.png"
    shutil.copy2(saved_path, dst)
    print(f"[OK] Captured QEMU framebuffer ({dst.stat().st_size} bytes): {dst}")


if __name__ == "__main__":
    main()
