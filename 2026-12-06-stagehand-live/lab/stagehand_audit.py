#!/usr/bin/env python3
"""Stagehand NetOps Firewall Audit Automation (127.0.0.1 lab target only).

Uses official upstream Stagehand (Python SDK) with local Google Chrome and
local Ollama (qwen3:8b, thinking disabled) to:
  1. Observe the synthetic firewall login form and deterministically fill
     credentials via Stagehand's locator API WITHOUT sending the password to
     the LLM (verified by an outbound request audit log).
  2. Extract the NAT rules table and Firewall rules table with strict Pydantic
     schemas into out/nat_rules.csv and out/firewall_rules.csv.
  3. Verify 100% exact match against lab/fixtures/expected_*.csv.
  4. Record installed versions, per-call LLM timings, and privacy audit results.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field
from stagehand import (
    LLMGenerateInput,
    LLMGenerateOutput,
    LLMMessageGenerateParams,
    LLMMessageGenerateResult,
    LLMRole,
    LLMStructuredGenerateParams,
    LLMStructuredGenerateResult,
    LLMTextContent,
    LLMUsage,
    Stagehand,
    local_browser,
)

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")
FW_BASE_URL = os.environ.get("FW_BASE_URL", "http://127.0.0.1:18080")

OBSERVE_LOGIN_PROMPT = (
    "Find the username text input field, the password input field, "
    "and the Sign In submit button on this firewall login page."
)
EXTRACT_NAT_PROMPT = (
    "Extract every row from the NAT Rules table with exact values for "
    "id, type, src_cidr, dst_ip, translated_ip, protocol, port, and comment."
)
EXTRACT_FW_PROMPT = (
    "Extract every row from the Firewall Rules table with exact values for "
    "id, zone_src, zone_dst, src_cidr, dst_cidr, protocol, port, action, and description."
)

NAT_COLUMNS = ["id", "type", "src_cidr", "dst_ip", "translated_ip", "protocol", "port", "comment"]
FW_COLUMNS = [
    "id",
    "zone_src",
    "zone_dst",
    "src_cidr",
    "dst_cidr",
    "protocol",
    "port",
    "action",
    "description",
]


class NatRule(BaseModel):
    id: str = Field(description="Rule identifier such as NAT-101")
    type: str = Field(description="NAT type: DNAT, SNAT, or MASQUERADE")
    src_cidr: str = Field(description="Source CIDR")
    dst_ip: str = Field(description="Destination IP address")
    translated_ip: str = Field(description="Translated IP address")
    protocol: str = Field(description="Protocol such as tcp, udp, or any")
    port: str = Field(description="Port number or any")
    comment: str = Field(description="Rule comment")


class NatRulesTable(BaseModel):
    rules: list[NatRule] = Field(description="All rows from the NAT Rules table in order")


class FirewallRule(BaseModel):
    id: str = Field(description="Rule identifier such as FW-201")
    zone_src: str = Field(description="Source security zone")
    zone_dst: str = Field(description="Destination security zone")
    src_cidr: str = Field(description="Source CIDR")
    dst_cidr: str = Field(description="Destination CIDR")
    protocol: str = Field(description="Protocol such as tcp, udp, or any")
    port: str = Field(description="Port number or any")
    action: str = Field(description="Rule action: allow or deny")
    description: str = Field(description="Rule description")


class FirewallRulesTable(BaseModel):
    rules: list[FirewallRule] = Field(description="All rows from the Firewall Rules table in order")


def _extract_text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif hasattr(item, "text") and isinstance(item.text, str):
                parts.append(item.text)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)
    if hasattr(content, "text") and isinstance(content.text, str):
        return content.text
    return str(content)


class OllamaAuditClient:
    """Client-side Stagehand LLM callback backed by local Ollama with privacy audit."""

    def __init__(self, base_url: str, model: str, forbidden_secret: str, audit_log_path: Path):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.forbidden_secret = forbidden_secret
        self.audit_log_path = audit_log_path
        self.current_stage = "init"
        self.calls: list[dict[str, Any]] = []
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.audit_log_path.write_text("", encoding="utf-8")

    async def __call__(self, params: LLMGenerateInput) -> LLMGenerateOutput:
        messages: list[dict[str, str]] = []
        if getattr(params, "system_prompt", None):
            messages.append({"role": "system", "content": str(params.system_prompt)})
        for msg in params.messages:
            role_val = msg.role.value if hasattr(msg.role, "value") else str(msg.role)
            text_val = _extract_text_from_content(msg.content)
            messages.append({"role": role_val, "content": text_val})

        is_structured = isinstance(params, LLMStructuredGenerateParams)
        payload: dict[str, Any] = {
            "model": self.model,
            "think": False,
            "stream": False,
            "keep_alive": "15m",
            "options": {"temperature": 0, "num_ctx": 4096},
            "messages": messages,
        }
        if is_structured:
            schema_obj = params.response_format.schema_
            schema_dict = schema_obj.model_dump(by_alias=True, exclude_none=True)
            payload["format"] = schema_dict

        serialized_payload = json.dumps(payload, ensure_ascii=False)
        password_leaked = bool(self.forbidden_secret and self.forbidden_secret in serialized_payload)
        if password_leaked:
            raise RuntimeError("SECURITY VIOLATION: firewall password detected in outbound LLM payload!")

        call_index = len(self.calls) + 1
        req_bytes = len(serialized_payload.encode("utf-8"))
        print(
            f"[llm #{call_index}] sending stage={self.current_stage} request_bytes={req_bytes} "
            f"password_leaked={password_leaked}",
            flush=True,
        )
        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=420.0) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        wall_s = round(time.perf_counter() - t0, 3)

        msg_obj = data.get("message", {})
        text = msg_obj.get("content", "")
        thinking_text = msg_obj.get("thinking", "") or ""
        prompt_tokens = int(data.get("prompt_eval_count", 0) or 0)
        output_tokens = int(data.get("eval_count", 0) or 0)
        prompt_eval_s = round((data.get("prompt_eval_duration", 0) or 0) / 1e9, 3)
        eval_s = round((data.get("eval_duration", 0) or 0) / 1e9, 3)

        record = {
            "call_index": call_index,
            "stage": self.current_stage,
            "model": self.model,
            "think": False,
            "thinking_chars": len(thinking_text),
            "structured": is_structured,
            "wall_seconds": wall_s,
            "prompt_eval_seconds": prompt_eval_s,
            "eval_seconds": eval_s,
            "prompt_tokens": prompt_tokens,
            "output_tokens": output_tokens,
            "request_bytes": len(serialized_payload.encode("utf-8")),
            "response_chars": len(text),
            "password_leaked": password_leaked,
        }
        self.calls.append(record)
        with self.audit_log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")

        print(
            f"[llm #{call_index}] stage={self.current_stage} wall={wall_s:.2f}s "
            f"(prompt={prompt_eval_s:.2f}s eval={eval_s:.2f}s "
            f"tokens={prompt_tokens}->{output_tokens} think_chars={len(thinking_text)} "
            f"password_leaked={password_leaked})",
            flush=True,
        )

        usage = LLMUsage(
            input_tokens=prompt_tokens,
            output_tokens=output_tokens,
            total_tokens=prompt_tokens + output_tokens,
        )

        if is_structured:
            parsed = json.loads(text)
            return LLMStructuredGenerateResult.model_validate(
                {
                    "role": LLMRole.assistant,
                    "content": LLMTextContent(type="text", text=text),
                    "output_format": "json_schema",
                    "structured_content": parsed,
                    "stop_reason": "stop",
                    "usage": usage,
                }
            )

        assert isinstance(params, LLMMessageGenerateParams)
        return LLMMessageGenerateResult.model_validate(
            {
                "role": LLMRole.assistant,
                "content": LLMTextContent(type="text", text=text),
                "stop_reason": "stop",
                "usage": usage,
            }
        )


def _match_login_selectors(actions: list[Any]) -> tuple[str, str, str]:
    user_sel = ""
    pass_sel = ""
    submit_sel = ""
    for act in actions:
        desc = (getattr(act, "description", "") or "").lower()
        sel = getattr(act, "selector", "") or ""
        method = (getattr(act, "method", "") or "").lower()
        if not sel:
            continue
        if not user_sel and ("user" in desc or "username" in sel.lower()):
            user_sel = sel
        elif not pass_sel and ("pass" in desc or "password" in sel.lower()):
            pass_sel = sel
        elif not submit_sel and (
            "sign in" in desc or "submit" in desc or "login" in desc or "button" in desc or method == "click"
        ):
            submit_sel = sel
    if not (user_sel and pass_sel and submit_sel):
        observed_dump = [
            {"selector": getattr(a, "selector", ""), "description": getattr(a, "description", ""), "method": getattr(a, "method", "")}
            for a in actions
        ]
        raise RuntimeError(f"Could not map all 3 login elements from Stagehand observe(): {observed_dump}")
    return user_sel, pass_sel, submit_sel


async def _wait_after_navigation(page: Any, selector: str, attempts: int = 20) -> None:
    """Wait for a selector after a click that navigates; retry if the old page context is destroyed mid-call."""
    for i in range(attempts):
        try:
            await page.wait_for_selector(selector)
            return
        except Exception as exc:
            if "context" not in str(exc).lower() or i == attempts - 1:
                raise
            await asyncio.sleep(0.5)


def _write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({col: str(row[col]).strip() for col in columns})


def _compare_csv(actual_path: Path, expected_path: Path) -> dict[str, Any]:
    actual_text = actual_path.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    expected_text = expected_path.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    actual_lines = actual_text.splitlines()
    expected_lines = expected_text.splitlines()
    exact_match = actual_text == expected_text
    return {
        "exact_match": exact_match,
        "actual_rows": max(0, len(actual_lines) - 1),
        "expected_rows": max(0, len(expected_lines) - 1),
        "header_match": bool(actual_lines and expected_lines and actual_lines[0] == expected_lines[0]),
    }


def _cmd_version(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=10)
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        return lines[-1] if lines else "unknown"
    except Exception:
        return "not-installed"


def _collect_versions(ollama_url: str, ollama_model: str) -> dict[str, str]:
    versions: dict[str, str] = {
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "stagehand": importlib.metadata.version("stagehand"),
        "pydantic": importlib.metadata.version("pydantic"),
        "httpx": importlib.metadata.version("httpx"),
        "browserbase": importlib.metadata.version("browserbase"),
        "websockets": importlib.metadata.version("websockets"),
        "google_chrome": _cmd_version(["google-chrome-stable", "--version"]),
        "firefox": _cmd_version(["firefox", "--version"]),
        "ollama": _cmd_version(["ollama", "--version"]),
        "ollama_model": ollama_model,
    }
    try:
        r = httpx.get(f"{ollama_url.rstrip('/')}/api/tags", timeout=10.0)
        r.raise_for_status()
        for m in r.json().get("models", []):
            if m.get("name") == ollama_model:
                details = m.get("details", {})
                versions["ollama_model_params"] = str(details.get("parameter_size", ""))
                versions["ollama_model_quant"] = str(details.get("quantization_level", ""))
                versions["ollama_model_digest"] = str(m.get("digest", ""))[:19]
                break
    except Exception:
        pass
    return versions


async def run_audit(base_url: str, fixtures_dir: Path, out_dir: Path) -> int:
    t_total_start = time.perf_counter()
    auth_cfg = json.loads((fixtures_dir / "auth.json").read_text(encoding="utf-8"))
    username = auth_cfg["auth"]["username"]
    password = auth_cfg["auth"]["password"]

    out_dir.mkdir(parents=True, exist_ok=True)
    audit_log_path = out_dir / "ollama_audit.jsonl"
    ollama_cb = OllamaAuditClient(
        base_url=OLLAMA_URL,
        model=OLLAMA_MODEL,
        forbidden_secret=password,
        audit_log_path=audit_log_path,
    )

    print(f"[audit] Target: {base_url} (synthetic lab target only)", flush=True)
    print(f"[audit] Local LLM: {OLLAMA_URL} model={OLLAMA_MODEL} think=false", flush=True)

    browser = await local_browser.launch(headless=True)
    try:
        stagehand = await Stagehand.create(browser=browser, model=ollama_cb)
        pages = await browser.context.pages()
        page = pages[0]

        # 1. Navigate to login page and use Stagehand observe() to locate inputs
        print("[audit] Step 1/3: Observing login form (password will NOT be sent to LLM)...", flush=True)
        await page.goto(f"{base_url}/login")
        await page.wait_for_selector("#login-form")

        ollama_cb.current_stage = "observe_login"
        obs_res = await stagehand.observe(OBSERVE_LOGIN_PROMPT, page=page, timeout=180_000)
        actions = list(obs_res.data or [])
        user_sel, pass_sel, submit_sel = _match_login_selectors(actions)
        print(
            f"[audit] Observed login selectors: user={user_sel!r} pass={pass_sel!r} submit={submit_sel!r}",
            flush=True,
        )

        # Deterministically fill credentials locally — password never touches Ollama
        await page.locator(user_sel).fill(username)
        await page.locator(pass_sel).fill(password)
        await page.locator(submit_sel).click()
        await _wait_after_navigation(page, "#nat-rules-table")
        print("[audit] Logged in cleanly -> landed on /nat", flush=True)

        # 2. Extract NAT Rules table with strict Pydantic schema (scoped to table)
        print("[audit] Step 2/3: Extracting NAT Rules table via Stagehand extract()...", flush=True)
        ollama_cb.current_stage = "extract_nat"
        nat_res = await stagehand.extract(
            EXTRACT_NAT_PROMPT,
            NatRulesTable,
            page=page,
            locator=page.locator("#nat-rules-table"),
            timeout=420_000,
        )
        nat_rows = [r.model_dump() for r in nat_res.data.rules]
        nat_csv_path = out_dir / "nat_rules.csv"
        _write_csv(nat_csv_path, NAT_COLUMNS, nat_rows)
        print(f"[audit] Wrote {len(nat_rows)} NAT rules to out/nat_rules.csv", flush=True)

        # 3. Navigate to /firewall and extract Firewall Rules table (scoped to table)
        print("[audit] Step 3/3: Extracting Firewall Rules table via Stagehand extract()...", flush=True)
        await page.goto(f"{base_url}/firewall")
        await _wait_after_navigation(page, "#firewall-rules-table")
        ollama_cb.current_stage = "extract_firewall"
        fw_res = await stagehand.extract(
            EXTRACT_FW_PROMPT,
            FirewallRulesTable,
            page=page,
            locator=page.locator("#firewall-rules-table"),
            timeout=420_000,
        )
        fw_rows = [r.model_dump() for r in fw_res.data.rules]
        fw_csv_path = out_dir / "firewall_rules.csv"
        _write_csv(fw_csv_path, FW_COLUMNS, fw_rows)
        print(f"[audit] Wrote {len(fw_rows)} firewall rules to out/firewall_rules.csv", flush=True)
    finally:
        await browser.close()

    # 4. Exact CSV verification
    nat_cmp = _compare_csv(out_dir / "nat_rules.csv", fixtures_dir / "expected_nat.csv")
    fw_cmp = _compare_csv(out_dir / "firewall_rules.csv", fixtures_dir / "expected_firewall.csv")
    any_leak = any(c["password_leaked"] for c in ollama_cb.calls)
    total_wall_s = round(time.perf_counter() - t_total_start, 3)

    versions = _collect_versions(OLLAMA_URL, OLLAMA_MODEL)
    versions_lines = [f"{k}={v}" for k, v in versions.items()]
    (out_dir / "versions.txt").write_text("\n".join(versions_lines) + "\n", encoding="utf-8")

    summary = {
        "target_url": base_url,
        "llm_url": OLLAMA_URL,
        "llm_model": OLLAMA_MODEL,
        "llm_thinking_disabled": True,
        "total_wall_seconds": total_wall_s,
        "llm_call_count": len(ollama_cb.calls),
        "llm_calls": ollama_cb.calls,
        "password_sent_to_llm": any_leak,
        "observed_login_selectors": {
            "username": user_sel,
            "password": pass_sel,
            "submit": submit_sel,
        },
        "nat_csv_check": nat_cmp,
        "firewall_csv_check": fw_cmp,
        "versions": versions,
        "passed": bool(nat_cmp["exact_match"] and fw_cmp["exact_match"] and not any_leak),
    }
    (out_dir / "run_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(
        f"[audit] DONE total_wall={total_wall_s:.2f}s llm_calls={len(ollama_cb.calls)} "
        f"password_sent_to_llm={any_leak} nat_exact={nat_cmp['exact_match']} "
        f"firewall_exact={fw_cmp['exact_match']}",
        flush=True,
    )
    return 0 if summary["passed"] else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Stagehand NetOps Firewall Audit")
    parser.add_argument("--base-url", default=FW_BASE_URL)
    parser.add_argument("--fixtures-dir", type=Path, default=Path("lab/fixtures"))
    parser.add_argument("--out-dir", type=Path, default=Path("out"))
    args = parser.parse_args()

    rc = asyncio.run(run_audit(args.base_url.rstrip("/"), args.fixtures_dir, args.out_dir))
    sys.exit(rc)


if __name__ == "__main__":
    main()
