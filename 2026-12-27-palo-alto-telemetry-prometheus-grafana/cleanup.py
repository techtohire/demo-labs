"""Dispose only of the project created in this process."""
import json


def cleanup(mcp, project, name):
    inventory = json.loads(mcp.list_projects())["projects"]
    if not name.startswith("pa-telemetry-") or not any(
        item["project_id"] == project and item["name"] == name for item in inventory
    ):
        raise RuntimeError("Refusing to remove an unknown project")
    try:
        mcp.stop_all_nodes(project)
    finally:
        try:
            mcp.close_project(project)
        finally:
            mcp.delete_project(project)
    if project in mcp.list_projects():
        raise RuntimeError("Project still listed")
    print("Removed", project)
