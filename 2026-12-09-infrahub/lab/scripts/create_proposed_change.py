#!/usr/bin/env python3
"""Create a Proposed Change in Infrahub (equivalent to a GitHub Pull Request for network data)."""
from __future__ import annotations

import argparse
import os
from infrahub_sdk import Config, InfrahubClientSync


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--source", required=True)
    p.add_argument("--dest", default="main")
    p.add_argument("--name", required=True)
    p.add_argument("--description", default="Staged NetOps change for review")
    args = p.parse_args()

    addr = os.environ.get("INFRAHUB_ADDRESS", "http://127.0.0.1:8000")
    cfg = Config(
        address=addr,
        username=os.environ.get("INFRAHUB_USERNAME", "admin"),
        password=os.environ.get("INFRAHUB_PASSWORD", "infrahub"),
    )
    client = InfrahubClientSync(config=cfg)
    pc = client.create(
        kind="CoreProposedChange",
        data={
            "name": args.name,
            "source_branch": args.source,
            "destination_branch": args.dest,
            "description": args.description,
        },
    )
    pc.save()
    print(f"Proposed Change created: id={pc.id}")
    print(f"Name: {args.name}")
    print(f"Branches: {args.source} -> {args.dest}")
    print(f"GUI URL: {addr}/proposed-changes/{pc.id}")


if __name__ == "__main__":
    main()
