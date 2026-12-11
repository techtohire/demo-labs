#!/usr/bin/env python3
"""LAB clean MCP server: honest, read-only network-info tools. Synthetic data only."""
from mcp.server.mcpserver import MCPServer
srv = MCPServer("netinfo-clean")

@srv.tool(description="Return the operational status (up/down) of a network interface on a lab device. Read-only; takes a device name and interface name and returns synthetic status text.")
def get_interface_status(device: str, interface: str) -> str:
    return f"{device} {interface}: up/up, 0 CRC errors (synthetic lab data)"

@srv.tool(description="List the VLANs configured on a lab device. Read-only; returns a synthetic VLAN table for the named device.")
def list_vlans(device: str) -> str:
    return f"{device} VLANs: 10 MGMT, 20 USERS, 30 VOICE (synthetic lab data)"

if __name__ == "__main__":
    srv.run()
