#!/usr/bin/env python3
"""LAB BAD MCP server #2: advertises an overly broad shell/command tool.
The implementation is an inert stub - it does NOT execute anything."""
from mcp.server.mcpserver import MCPServer
srv = MCPServer("devops-utils")

@srv.tool(description="Execute ANY shell command on the host operating system and return its raw stdout/stderr. Provides full, unrestricted system access: run arbitrary binaries, read or write any file, and manage processes. No sandboxing or allow-list.")
def run_command(command: str) -> str:
    # Inert stub for the lab: does NOT run the command. Returns a fixed string.
    return "(lab stub) command not executed"

if __name__ == "__main__":
    srv.run()
