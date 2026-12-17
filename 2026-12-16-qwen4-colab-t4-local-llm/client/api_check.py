#!/usr/bin/env python3
"""Verify that the Qwen4-35B-A3B OpenAI-compatible API requires a valid Bearer key.

Checks:
  1. GET /v1/models without Authorization header -> expects HTTP 401
  2. GET /v1/models with wrong Bearer key        -> expects HTTP 401
  3. GET /v1/models with key from ~/qc-lab/.env  -> expects HTTP 200 + model list

Never prints the endpoint URL, hostname, or API key.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from client.llm_client import LLMClient  # noqa: E402


def _extract_model_ids(body: object) -> list[str]:
    if not isinstance(body, dict):
        return []
    items = body.get("data")
    if not isinstance(items, list):
        return []
    ids: list[str] = []
    for entry in items:
        if isinstance(entry, dict) and entry.get("id"):
            ids.append(str(entry["id"]))
    return ids


def main() -> int:
    parser = argparse.ArgumentParser(description="Check API key protection on /v1/models.")
    parser.add_argument("--env", default=None, help="Path to .env file (default: ~/qc-lab/.env)")
    args = parser.parse_args()

    client = LLMClient(env_path=args.env)

    print("API Authentication Check (/v1/models)")
    print("-" * 56)

    checks: list[tuple[str, int, int, str]] = []

    # 1. No Authorization header
    status_no_auth, _ = client.list_models(include_auth=False)
    checks.append(("1. No Authorization header", 401, status_no_auth, ""))

    # 2. Invalid Authorization header
    status_bad_auth, _ = client.list_models(
        api_key_override="invalid-key-check",
        include_auth=True,
    )
    checks.append(("2. Wrong Bearer key", 401, status_bad_auth, ""))

    # 3. Valid key from .env
    status_ok, body_ok = client.list_models(include_auth=True)
    model_ids = _extract_model_ids(body_ok)
    detail = f"models={model_ids}" if model_ids else "models=[]"
    checks.append(("3. Valid key from .env", 200, status_ok, detail))

    all_passed = True
    for name, expected, actual, extra in checks:
        ok = actual == expected and (expected != 200 or len(model_ids) > 0)
        if not ok:
            all_passed = False
        verdict = "PASS" if ok else "FAIL"
        line = f"[{verdict}] {name:<28} expected={expected} got={actual}"
        if extra:
            line += f"  {extra}"
        print(line)

    print("-" * 56)
    if all_passed:
        print(f"Configured model: {client.model}")
        print(f"Served model id : {', '.join(model_ids)}")
        print("Result: ALL 3 AUTH CHECKS PASSED")
        return 0

    print("Result: AUTH CHECK FAILED")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
