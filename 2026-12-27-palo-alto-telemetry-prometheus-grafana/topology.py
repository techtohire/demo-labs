"""Run with the Python environment of the local GNS3 v2 MCP server."""
import json
import os
import sys
from uuid import uuid4
from cleanup import cleanup

sys.path.insert(0, os.environ["GNS3_MCP_DIR"])
import gns3_mcp_server as mcp


def build(project):
    mcp.open_project(project)

    def node(template, name, x, y):
        obj = json.loads(mcp.create_node(project, template, name, x, y))
        props = obj["properties"]
        if obj["node_type"] == "qemu":
            options = props.get("options", "")
            if not props.get("linked_clone") or "-accel whpx" not in options:
                raise RuntimeError("Require linked clones and WHPX")
            if name == "Windows11":
                if not (props.get("uefi") and props.get("tpm") and
                        "-machine pc-q35-focal" in options and "-cpu Cascadelake-Server" in options):
                    raise RuntimeError("Unexpected Windows template")
        print(name, obj["node_id"], obj.get("console_type"), obj.get("console"))
        return obj["node_id"]

    win = node("Win11-Client", "Windows11", -320, 0)
    pa = node("palo_alto_vm_11", "Firewall", 0, 0)
    server = node("CML Alpine 3.23.3 Host", "Server", 0, 230)
    mgmt = node("NAT", "Management", 0, -220)
    wan = node("NAT", "Internet", 320, 0)
    for index, peer in enumerate([mgmt, wan, win, server]):
        mcp.create_link(project, pa, index, 0, peer, 0, 0)
    print(mcp.list_links(project))
    for device in [pa, win, server]:
        mcp.start_node(project, device)
    print(mcp.list_nodes(project))
    input("Leave this process open. Press Enter after testing to destroy the lab. ")


if __name__ == "__main__":
    name = "pa-telemetry-" + uuid4().hex[:10]
    project = json.loads(mcp.create_project(name))["project_id"]
    print(name, project, flush=True)
    try:
        build(project)
    finally:
        cleanup(mcp, project, name)
