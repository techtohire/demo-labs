#!/usr/bin/env python3
"""Run Browser Use (1.0.9) with local Ollama qwen3:8b and local Chromium
against the synthetic NetOps router console on 127.0.0.1.

- No cloud API keys (uses local Ollama OpenAI-compatible endpoint).
- Thinking disabled via reasoning_effort='none'.
- Admin password is NEVER sent to the LLM: passed via Browser Use sensitive_data
  placeholder (type_secret('admin_password')) and verified on every HTTP call.
- Times every LLM HTTP call and writes structured JSON metrics + logs.
- Verifies final state via GET /api/rules and GET /api/audit.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shlex
import stat
import sys
import tempfile
import time
import urllib.request
import warnings
from pathlib import Path
from typing import Any

os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
warnings.filterwarnings("ignore", message=".*httpx\\.AsyncClient.*deprecated.*")

import httpx
from browser_use import Agent, Browser, ChatOpenAI
from browser_use.browser.local import find_binary
from browser_use.llm import compatible_profile
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider


DEFAULT_TARGET_URL = "http://127.0.0.1:8088"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/v1"
DEFAULT_MODEL = "qwen3:8b"
DEFAULT_USERNAME = "netops-admin"


def build_task_prompt(target_url: str, username: str) -> str:
    return (
        f"Drive Chromium on {target_url} using the python tool:\n"
        f"Step 1: Call python to open {target_url}/login with goto_url, wait_for_load(). "
        f"The username ({username}) is pre-filled and the password field is focused; "
        f"call type_secret('admin_password'), then press_key('Enter'), then wait_for_load(), "
        f"then print(js('document.getElementById(`nat-rules-table`).innerText')).\n"
        f"Step 2: From the printed Inbound NAT table, identify the rule ID exposing RDP on TCP port 3389. "
        f"Call python to click its Disable button ONCE using "
        f"js('document.querySelector(`button[data-rule-id=RULE_ID][data-action=disable]`).click()') with the real rule ID, "
        f"then wait_for_load(), then print(js('document.querySelector(`tr[data-rule-id=RULE_ID]`).innerText')).\n"
        f"Step 3: Once the printed row shows DISABLED, call finish (NOT finish_from_repl, and do NOT click again) "
        f"with a concise one-line text summary giving the rule ID and its new status."
    )


class TimedOllamaChat(ChatOpenAI):
    """ChatOpenAI subclass that instruments every Ollama /v1/chat/completions call."""

    def __init__(
        self,
        model: str,
        *,
        base_url: str,
        secret_to_guard: str,
        max_tokens: int = 512,
        timeout_s: float = 300.0,
    ) -> None:
        super().__init__(
            model,
            api_key="ollama",
            base_url=base_url,
            temperature=0.0,
            reasoning_effort="none",
        )
        self._secret_to_guard = secret_to_guard
        self._max_tokens = max_tokens
        self._timeout_s = timeout_s
        self.call_timings: list[dict[str, Any]] = []
        self.password_leak_detected: bool = False
        self._in_flight: dict[int, float] = {}
        self._call_counter = 0
        self._http_client: httpx.AsyncClient | None = None

    def _ensure_client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout_s, connect=10.0),
                event_hooks={
                    "request": [self._on_request],
                    "response": [self._on_response],
                },
            )
        return self._http_client

    async def _on_request(self, request: httpx.Request) -> None:
        self._call_counter += 1
        call_id = self._call_counter
        request.extensions["call_id"] = call_id
        self._in_flight[call_id] = time.perf_counter()

        body_bytes = request.content or b""
        body_text = body_bytes.decode("utf-8", errors="replace")
        leaked = bool(self._secret_to_guard) and (self._secret_to_guard in body_text)
        if leaked:
            self.password_leak_detected = True
        request.extensions["req_bytes"] = len(body_bytes)
        request.extensions["leaked"] = leaked

    async def _on_response(self, response: httpx.Response) -> None:
        call_id = int(response.request.extensions.get("call_id", 0))
        start = self._in_flight.pop(call_id, time.perf_counter())
        await response.aread()
        elapsed = round(time.perf_counter() - start, 3)

        prompt_tokens = None
        completion_tokens = None
        total_tokens = None
        reasoning_present = False
        msg_preview = ""
        try:
            payload = response.json()
            usage = payload.get("usage") or {}
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")
            total_tokens = usage.get("total_tokens")
            choices = payload.get("choices") or []
            if choices:
                msg = choices[0].get("message") or {}
                reasoning_present = bool(msg.get("reasoning"))
                tc = msg.get("tool_calls")
                if tc:
                    msg_preview = f"tool_calls={len(tc)} fn={tc[0].get('function', {}).get('name')} args={str(tc[0].get('function', {}).get('arguments', ''))[:160]}"
                else:
                    msg_preview = f"finish={choices[0].get('finish_reason')} keys={list(msg.keys())} content={str(msg.get('content', ''))[:160]!r}"
        except Exception:
            pass

        leaked = bool(response.request.extensions.get("leaked", False))
        record = {
            "call": call_id,
            "path": str(response.request.url.path),
            "status_code": response.status_code,
            "latency_s": elapsed,
            "request_bytes": int(response.request.extensions.get("req_bytes", 0)),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "reasoning_present": reasoning_present,
            "secret_leaked_in_request": leaked,
        }
        self.call_timings.append(record)
        print(
            f"[llm] call #{call_id} status={response.status_code} "
            f"latency={elapsed:.3f}s prompt_tok={prompt_tokens} "
            f"completion_tok={completion_tokens} reasoning={reasoning_present} "
            f"secret_leaked={leaked} {msg_preview}",
            flush=True,
        )

    def pydantic_model(self) -> Any:
        provider = OpenAIProvider(
            api_key="ollama",
            base_url=self.base_url,
            http_client=self._ensure_client(),
        )
        return OpenAIChatModel(
            self.model,
            provider=provider,
            profile=compatible_profile(),
        )

    def model_settings(self) -> dict[str, Any]:
        return {
            "temperature": 0.0,
            "max_tokens": self._max_tokens,
            "openai_reasoning_effort": "none",
        }

    async def aclose(self) -> None:
        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None


def http_get_json(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def create_chromium_nosandbox_wrapper() -> tuple[Path, tempfile.TemporaryDirectory[str]]:
    """Wrap Playwright Chromium with --no-sandbox for Ubuntu 24.04 AppArmor userns."""
    chrome_bin = find_binary()
    tmpdir = tempfile.TemporaryDirectory(prefix="bu-chromium-wrap-")
    wrapper = Path(tmpdir.name) / "chromium-wrapper.sh"
    wrapper.write_text(
        f"#!/usr/bin/env bash\nexec {shlex.quote(chrome_bin)} --no-sandbox \"$@\"\n",
        encoding="utf-8",
    )
    wrapper.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
    return wrapper, tmpdir


async def run_agent(args: argparse.Namespace) -> dict[str, Any]:
    admin_password = os.environ.get("ROUTER_ADMIN_PASSWORD", "")
    if len(admin_password) < 8:
        raise RuntimeError(
            "ROUTER_ADMIN_PASSWORD must be set in the environment (>= 8 chars) "
            "and match the running router_app.py instance."
        )

    before_rules = http_get_json(f"{args.target_url}/api/rules")
    task_prompt = build_task_prompt(args.target_url, args.username)

    llm = TimedOllamaChat(
        args.model,
        base_url=args.ollama_url,
        secret_to_guard=admin_password,
        max_tokens=args.max_tokens,
    )
    wrapper_path, wrapper_tmpdir = create_chromium_nosandbox_wrapper()
    browser = Browser(
        "chromium",
        headless=not args.headed,
        executable_path=str(wrapper_path),
        allowed_domains=["127.0.0.1"],
    )

    extend_sys = (
        "Act by calling the python tool with short valid Python (3-8 lines). "
        "CRITICAL: Inside python code, avoid double quotes; use single quotes or backticks so JSON tool arguments never break. "
        "Do NOT call finish or finish_from_repl until python output shows the RDP 3389 rule is DISABLED. "
        "Never guess or print passwords; always use type_secret('admin_password')."
    )

    agent = Agent(
        task=task_prompt,
        llm=llm,
        browser=browser,
        sensitive_data={args.target_url: {"admin_password": admin_password}},
        extend_system_message=extend_sys,
        use_vision=False,
        judge=False,
    )

    run_start = time.perf_counter()
    try:
        history = await agent.run(max_steps=args.max_steps, timeout=args.timeout)
    finally:
        await llm.aclose()
        wrapper_tmpdir.cleanup()
    total_wall_s = round(time.perf_counter() - run_start, 3)

    after_rules = http_get_json(f"{args.target_url}/api/rules")
    after_audit = http_get_json(f"{args.target_url}/api/audit")

    # Verify rule state changes
    before_map = {r["id"]: bool(r["enabled"]) for r in before_rules.get("rules", [])}
    after_map = {r["id"]: bool(r["enabled"]) for r in after_rules.get("rules", [])}
    changed_rules = [
        {"id": rid, "before": before_map[rid], "after": after_map[rid]}
        for rid in before_map
        if before_map[rid] != after_map.get(rid)
    ]

    rdp_disabled = after_map.get("nat-rdp-3389") is False
    only_rdp_changed = changed_rules == [
        {"id": "nat-rdp-3389", "before": True, "after": False}
    ]
    final_result_text = ""
    if hasattr(history, "final_result"):
        fr = history.final_result()
        final_result_text = "" if fr is None else str(fr)
    password_in_final = admin_password in final_result_text

    total_llm_s = round(sum(c["latency_s"] for c in llm.call_timings), 3)
    summary = {
        "target_url": args.target_url,
        "ollama_url": args.ollama_url,
        "model": args.model,
        "reasoning_effort": "none",
        "use_vision": False,
        "judge": False,
        "auth_method": "browser_use_sensitive_data_placeholder",
        "task_prompt": task_prompt,
        "total_wall_s": total_wall_s,
        "total_llm_s": total_llm_s,
        "llm_call_count": len(llm.call_timings),
        "llm_calls": llm.call_timings,
        "password_leaked_to_llm": llm.password_leak_detected,
        "password_leaked_in_final_result": password_in_final,
        "final_result": final_result_text,
        "rdp_3389_disabled": rdp_disabled,
        "only_rdp_3389_changed": only_rdp_changed,
        "changed_rules": changed_rules,
        "audit_entries_count": len(after_audit.get("audit_log", [])),
    }

    if args.metrics_out:
        args.metrics_out.parent.mkdir(parents=True, exist_ok=True)
        args.metrics_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print("\n=== AGENT RUN SUMMARY ===", flush=True)
    print(
        json.dumps(
            {
                "total_wall_s": total_wall_s,
                "total_llm_s": total_llm_s,
                "llm_call_count": len(llm.call_timings),
                "password_leaked_to_llm": llm.password_leak_detected,
                "password_leaked_in_final_result": password_in_final,
                "rdp_3389_disabled": rdp_disabled,
                "only_rdp_3389_changed": only_rdp_changed,
                "changed_rules": changed_rules,
                "final_result": final_result_text,
            },
            indent=2,
        ),
        flush=True,
    )

    if llm.password_leak_detected or password_in_final:
        raise RuntimeError("SECURITY CHECK FAILED: admin password leaked!")
    if not (rdp_disabled and only_rdp_changed):
        raise RuntimeError(
            f"VERIFICATION FAILED: expected only nat-rdp-3389 disabled, got {changed_rules}"
        )
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Browser Use + local Ollama qwen3:8b against local synthetic router console"
    )
    parser.add_argument("--target-url", default=DEFAULT_TARGET_URL)
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--username", default=DEFAULT_USERNAME)
    parser.add_argument("--max-steps", type=int, default=10)
    parser.add_argument("--max-tokens", type=int, default=384)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--headed", action="store_true", help="Show Chromium window")
    parser.add_argument("--metrics-out", type=Path, default=None)
    return parser.parse_args()


def main() -> int:
    # Ensure no cloud API keys are accidentally used
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "BROWSER_USE_API_KEY"):
        os.environ.pop(key, None)

    args = parse_args()
    asyncio.run(run_agent(args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
