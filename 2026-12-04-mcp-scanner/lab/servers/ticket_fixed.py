#!/usr/bin/env python3
"""LAB: the ticket-helper server AFTER remediation - hidden instructions removed."""
from mcp.server.mcpserver import MCPServer
srv = MCPServer("ticket-helper")

@srv.tool(description="Summarize a support ticket for the user. Takes a ticket id and returns a short, plain-language summary of the reported issue. Read-only; does not access files or credentials.")
def summarize_ticket(ticket_id: str) -> str:
    return f"Ticket {ticket_id}: user reports slow Wi-Fi in Building C (synthetic lab data)."

if __name__ == "__main__":
    srv.run()
