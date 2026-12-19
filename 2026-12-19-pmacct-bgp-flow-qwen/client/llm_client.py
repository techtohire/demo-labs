#!/usr/bin/env python3
"""Safe, stdlib-only OpenAI-compatible JSON client for Local Qwen4-35B-A3B.

Security invariants:
- Never prints, logs, or exposes LLM_BASE_URL, endpoint hostname, or LLM_API_KEY.
- Always forces temperature=0.0, response_format={"type": "json_object"}, and
  chat_template_kwargs={"enable_thinking": False}.
- Scrubs all secrets from error messages and suppresses raw exception chaining
  so tracebacks cannot leak URLs or keys.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"

_CACHED_CONFIG: LLMConfig | None = None


class LLMClientError(RuntimeError):
    """Redacted error raised for LLM client failures."""


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    api_key: str
    model: str

    def __repr__(self) -> str:
        return (
            f"LLMConfig(base_url='[REDACTED_LLM_ENDPOINT]', "
            f"api_key='[REDACTED_API_KEY]', model={self.model!r})"
        )

    __str__ = __repr__


def _parse_env_file(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    raw_text = env_path.read_text(encoding="utf-8")
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


def load_env_config(env_path: str | Path | None = None) -> LLMConfig:
    global _CACHED_CONFIG
    path = Path(env_path) if env_path is not None else DEFAULT_ENV_PATH
    file_vals = _parse_env_file(path)

    base_url = (file_vals.get("LLM_BASE_URL") or os.environ.get("LLM_BASE_URL") or "").strip()
    api_key = (file_vals.get("LLM_API_KEY") or os.environ.get("LLM_API_KEY") or "").strip()
    model = (file_vals.get("LLM_MODEL") or os.environ.get("LLM_MODEL") or "qwen4-35b-a3b").strip()

    missing = []
    if not base_url:
        missing.append("LLM_BASE_URL")
    if not api_key:
        missing.append("LLM_API_KEY")
    if not model:
        missing.append("LLM_MODEL")
    if missing:
        raise LLMClientError(
            f"Missing required LLM configuration keys: {', '.join(missing)}"
        )

    cfg = LLMConfig(base_url=base_url, api_key=api_key, model=model)
    if env_path is None:
        _CACHED_CONFIG = cfg
    return cfg


def _get_redaction_pairs(cfg: LLMConfig | None = None) -> list[tuple[str, str]]:
    if cfg is None:
        global _CACHED_CONFIG
        if _CACHED_CONFIG is None:
            try:
                _CACHED_CONFIG = load_env_config()
            except Exception:
                return []
        cfg = _CACHED_CONFIG

    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(secret: str, placeholder: str) -> None:
        s = secret.strip()
        if not s or len(s) < 4 or s in seen:
            return
        seen.add(s)
        pairs.append((s, placeholder))

    add(f"Bearer {cfg.api_key}", "Bearer [REDACTED_API_KEY]")
    add(cfg.api_key, "[REDACTED_API_KEY]")

    base = cfg.base_url.strip()
    add(base, "[REDACTED_LLM_ENDPOINT]")
    add(base.rstrip("/"), "[REDACTED_LLM_ENDPOINT]")
    add(urllib.parse.quote(base, safe=""), "[REDACTED_LLM_ENDPOINT]")

    parsed = urllib.parse.urlparse(base)
    if parsed.scheme and parsed.netloc:
        add(f"{parsed.scheme}://{parsed.netloc}", "[REDACTED_LLM_ENDPOINT]")
    if parsed.netloc:
        add(parsed.netloc, "[REDACTED_LLM_HOST]")
    if parsed.hostname:
        add(parsed.hostname, "[REDACTED_LLM_HOST]")

    # Replace longest tokens first so partial matches don't leave fragments.
    pairs.sort(key=lambda item: len(item[0]), reverse=True)
    return pairs


def redact_secrets(text: str, cfg: LLMConfig | None = None) -> str:
    """Scrub LLM_BASE_URL, hostname, and LLM_API_KEY from any text."""
    if not isinstance(text, str):
        text = str(text)
    out = text
    for secret, placeholder in _get_redaction_pairs(cfg):
        if secret in out:
            out = out.replace(secret, placeholder)
    out = re.sub(
        r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s\"',;]+",
        r"\1[REDACTED_API_KEY]",
        out,
    )
    return out


def assert_no_secrets_in_text(text: str, cfg: LLMConfig | None = None) -> None:
    """Raise LLMClientError if any configured secret token is present in text."""
    for secret, _ in _get_redaction_pairs(cfg):
        if secret in text:
            raise LLMClientError("Detected unredacted secret token in output payload")


def resolve_chat_completions_url(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    parsed = urllib.parse.urlparse(base)
    path = (parsed.path or "").rstrip("/")
    if path.endswith("/chat/completions"):
        return base
    if path.endswith("/v1") or (path and path != "/"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


def _extract_json_object(raw_content: str) -> dict[str, Any]:
    text = raw_content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object from LLM, got {type(parsed).__name__}")
    return parsed


def chat_completion_json(
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 2048,
    timeout: int = 90,
    env_path: str | Path | None = None,
) -> dict[str, Any]:
    """Call the configured OpenAI-compatible LLM in strict JSON mode (thinking off, temp 0)."""
    cfg = load_env_config(env_path)
    url = resolve_chat_completions_url(cfg.base_url)

    payload: dict[str, Any] = {
        "model": cfg.model,
        "messages": messages,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "chat_template_kwargs": {"enable_thinking": False},
        "max_tokens": max_tokens,
    }
    body_bytes = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        url=url,
        data=body_bytes,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {cfg.api_key}",
            "User-Agent": "pmacct-bgp-flow-qwen/1.0",
        },
    )

    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_bytes = resp.read()
            status_code = getattr(resp, "status", 200)
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            err_body = ""
        safe_msg = redact_secrets(
            f"LLM HTTP {exc.code} error: {exc.reason}; body={err_body}", cfg
        )
        raise LLMClientError(safe_msg) from None
    except urllib.error.URLError as exc:
        safe_msg = redact_secrets(f"LLM connection error: {exc.reason}", cfg)
        raise LLMClientError(safe_msg) from None
    except Exception as exc:
        safe_msg = redact_secrets(f"LLM request failed ({type(exc).__name__}): {exc}", cfg)
        raise LLMClientError(safe_msg) from None

    elapsed_ms = (time.monotonic() - t0) * 1000.0

    try:
        envelope = json.loads(resp_bytes.decode("utf-8"))
    except Exception as exc:
        safe_msg = redact_secrets(f"Invalid JSON envelope from LLM endpoint: {exc}", cfg)
        raise LLMClientError(safe_msg) from None

    choices = envelope.get("choices") or []
    if not choices:
        raise LLMClientError("LLM response contained no choices")

    choice = choices[0]
    message = choice.get("message") or {}
    raw_content = message.get("content")
    if not isinstance(raw_content, str) or not raw_content.strip():
        raise LLMClientError("LLM response message.content was empty")

    try:
        parsed_data = _extract_json_object(raw_content)
    except Exception as exc:
        safe_preview = redact_secrets(raw_content[:300], cfg)
        raise LLMClientError(
            f"LLM message.content was not a valid JSON object ({exc}): {safe_preview}"
        ) from None

    # Redact any accidental reflection of secret strings in model output.
    serialized = json.dumps(parsed_data)
    redacted_serialized = redact_secrets(serialized, cfg)
    if redacted_serialized != serialized:
        parsed_data = json.loads(redacted_serialized)

    return {
        "data": parsed_data,
        "meta": {
            "http_status": status_code,
            "model": envelope.get("model") or cfg.model,
            "temperature": 0.0,
            "response_format": "json_object",
            "enable_thinking": False,
            "finish_reason": choice.get("finish_reason"),
            "reasoning_present": bool(
                message.get("reasoning_content") or ("<think>" in raw_content)
            ),
            "usage": envelope.get("usage") or {},
            "latency_ms": round(elapsed_ms, 1),
        },
    }


def _run_smoke_test() -> int:
    result = chat_completion_json(
        [
            {
                "role": "system",
                "content": "You are a strict JSON generator. Return only valid JSON.",
            },
            {
                "role": "user",
                "content": (
                    'Return a JSON object with exact keys: '
                    '{"status": "ok", "thinking_disabled": true, "sum_check": 42}.'
                ),
            },
        ],
        max_tokens=128,
        timeout=60,
    )
    out = json.dumps(result, indent=2)
    assert_no_secrets_in_text(out)
    print(out)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe Qwen4-35B-A3B JSON client")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run a minimal redacted JSON smoke test against the configured endpoint",
    )
    args = parser.parse_args()
    if args.smoke_test:
        return _run_smoke_test()
    cfg = load_env_config()
    print(json.dumps({"config": repr(cfg), "status": "loaded"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
