#!/usr/bin/env python3
"""OpenAI-compatible local LLM client with secret redaction and retry logic.

Uses Python standard library only. Loads LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL
from ~/fn-lab/.env (or environment variables) and NEVER exposes secrets or URLs
in logs, exceptions, or return values.
"""

from __future__ import annotations

import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


DEFAULT_ENV_PATH = Path.home() / "fn-lab" / ".env"


class LLMClientError(RuntimeError):
    """Sanitized LLM client error (never contains URL or API key)."""


def _parse_env_file(env_path: Path) -> Dict[str, str]:
    """Parse KEY=VALUE pairs from a .env file without logging any values."""
    values: Dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _build_redactor(base_url: str, api_key: str):
    """Return a function that scrubs any trace of base_url, host, or api_key."""
    tokens: List[Tuple[str, str]] = []
    if api_key:
        tokens.append((api_key, "[REDACTED_KEY]"))
    if base_url:
        cleaned = base_url.rstrip("/")
        tokens.append((base_url, "[REDACTED_URL]"))
        if cleaned != base_url:
            tokens.append((cleaned, "[REDACTED_URL]"))
        parsed = urllib.parse.urlparse(cleaned)
        if parsed.netloc:
            tokens.append((parsed.netloc, "[REDACTED_HOST]"))
        if parsed.hostname and parsed.hostname not in ("127.0.0.1", "localhost"):
            tokens.append((parsed.hostname, "[REDACTED_HOST]"))

    # Longest secrets first to avoid partial replacements.
    tokens.sort(key=lambda item: len(item[0]), reverse=True)

    def redact(text: str) -> str:
        out = str(text)
        for secret, placeholder in tokens:
            if secret and secret in out:
                out = out.replace(secret, placeholder)
        return out

    return redact


def strip_json_wrappers(text: str) -> str:
    """Strip optional <think> blocks and markdown code fences around JSON."""
    cleaned = text.strip()
    # Remove any <think>...</think> preamble if a model ever emits it.
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL).strip()
    # Strip ```json ... ``` or ``` ... ``` fences.
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    return cleaned


def extract_json_object(text: str) -> Dict[str, Any]:
    """Parse a JSON object from LLM text, handling fences or surrounding prose."""
    cleaned = strip_json_wrappers(text)
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    # Fallback: locate the outermost balanced JSON object.
    start = cleaned.find("{")
    if start == -1:
        raise ValueError("No JSON object found in model output")
    depth = 0
    in_str = False
    escape = False
    for idx in range(start, len(cleaned)):
        ch = cleaned[idx]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidate = cleaned[start : idx + 1]
                    obj = json.loads(candidate)
                    if isinstance(obj, dict):
                        return obj
                    break
    raise ValueError("Could not parse a valid JSON object from model output")


class LLMClient:
    """Minimal stdlib client for an OpenAI-compatible /chat/completions endpoint."""

    def __init__(
        self,
        env_path: Optional[Path] = None,
        timeout_seconds: float = 120.0,
        max_retries: int = 4,
        backoff_base: float = 1.5,
    ) -> None:
        self.env_path = Path(env_path) if env_path else DEFAULT_ENV_PATH
        file_env = _parse_env_file(self.env_path)

        self._base_url = (
            os.environ.get("LLM_BASE_URL") or file_env.get("LLM_BASE_URL") or ""
        ).strip().rstrip("/")
        self._api_key = (
            os.environ.get("LLM_API_KEY") or file_env.get("LLM_API_KEY") or ""
        ).strip()
        self.model = (
            os.environ.get("LLM_MODEL") or file_env.get("LLM_MODEL") or "qwen4-35b-a3b"
        ).strip()

        self._redact = _build_redactor(self._base_url, self._api_key)
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base = backoff_base

        if not self._base_url:
            raise LLMClientError("LLM_BASE_URL is not configured (check ~/fn-lab/.env)")
        if not self._api_key:
            raise LLMClientError("LLM_API_KEY is not configured (check ~/fn-lab/.env)")

    def _endpoint_url(self) -> str:
        if self._base_url.endswith("/chat/completions"):
            return self._base_url
        return f"{self._base_url}/chat/completions"

    def _post_json(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
        }
        req = urllib.request.Request(
            self._endpoint_url(), data=body, headers=headers, method="POST"
        )
        with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)

    def chat_json(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int = 1200,
        use_response_format: bool = True,
    ) -> Dict[str, Any]:
        """Call /chat/completions and return parsed JSON plus metadata.

        Always includes chat_template_kwargs: {"enable_thinking": false}.
        Automatically falls back if response_format={"type": "json_object"} is
        unsupported by the server, and retries transient errors with exponential
        backoff.
        """
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        used_response_format = False
        if use_response_format:
            payload["response_format"] = {"type": "json_object"}
            used_response_format = True

        last_err: Optional[str] = None
        start_time = time.monotonic()

        for attempt in range(self.max_retries + 1):
            try:
                resp_data = self._post_json(payload)
                elapsed = round(time.monotonic() - start_time, 3)

                choices = resp_data.get("choices") or []
                if not choices:
                    raise LLMClientError("LLM response contained no choices")
                message = choices[0].get("message") or {}
                raw_text = message.get("content") or ""
                finish_reason = choices[0].get("finish_reason")
                usage = resp_data.get("usage") or {}
                resp_model = resp_data.get("model") or self.model

                try:
                    parsed = extract_json_object(raw_text)
                except Exception as parse_exc:
                    raise LLMClientError(
                        self._redact(
                            f"Failed to parse JSON from LLM output: {parse_exc}"
                        )
                    ) from None

                return {
                    "parsed": parsed,
                    "raw_text": raw_text,
                    "elapsed_seconds": elapsed,
                    "model": resp_model,
                    "usage": usage,
                    "finish_reason": finish_reason,
                    "used_response_format": used_response_format,
                    "attempts": attempt + 1,
                }

            except urllib.error.HTTPError as http_err:
                status = http_err.code
                try:
                    err_body = http_err.read().decode("utf-8", errors="replace")[:500]
                except Exception:
                    err_body = ""
                safe_body = self._redact(err_body)

                # Graceful fallback if server rejects response_format.
                if (
                    status in (400, 422)
                    and used_response_format
                    and "response_format" in payload
                ):
                    payload.pop("response_format", None)
                    used_response_format = False
                    last_err = f"HTTP {status} (retrying without response_format): {safe_body}"
                    continue

                last_err = f"HTTP {status}: {safe_body}"
                if status in (408, 429) or status >= 500:
                    if attempt < self.max_retries:
                        time.sleep(self.backoff_base * (2 ** attempt))
                        continue
                raise LLMClientError(self._redact(f"LLM API request failed: {last_err}")) from None

            except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, OSError) as net_err:
                last_err = self._redact(f"Network/timeout error: {net_err}")
                if attempt < self.max_retries:
                    time.sleep(self.backoff_base * (2 ** attempt))
                    continue
                raise LLMClientError(f"LLM API request failed after retries: {last_err}") from None

            except LLMClientError:
                raise

            except Exception as exc:
                raise LLMClientError(
                    self._redact(f"Unexpected LLM client error: {type(exc).__name__}: {exc}")
                ) from None

        raise LLMClientError(f"LLM API request failed: {last_err or 'unknown error'}")


def _healthcheck() -> int:
    """Run a tiny benign JSON check without printing any secrets or URLs."""
    client = LLMClient()
    result = client.chat_json(
        messages=[
            {
                "role": "system",
                "content": "Return ONLY a valid JSON object with keys 'status' (string 'ok') and 'echo' (integer 42).",
            },
            {"role": "user", "content": "Health check."},
        ],
        temperature=0.0,
        max_tokens=64,
    )
    summary = {
        "ok": result["parsed"].get("status") == "ok" and result["parsed"].get("echo") == 42,
        "model": result["model"],
        "elapsed_seconds": result["elapsed_seconds"],
        "used_response_format": result["used_response_format"],
        "finish_reason": result["finish_reason"],
        "usage": result["usage"],
        "parsed": result["parsed"],
    }
    print(json.dumps(summary, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(_healthcheck())
