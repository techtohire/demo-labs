"""Pure-stdlib OpenAI-compatible client for the private Qwen4-35B-A3B endpoint.

Loads credentials from ~/qc-lab/.env (or QC_ENV_FILE), redacts secrets and hostnames
from all error messages and outputs, retries transient failures with backoff, and
supports both blocking and SSE streaming chat completions.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_ENV_PATH = Path.home() / "qc-lab" / ".env"
TRANSIENT_HTTP_CODES = {408, 429, 500, 502, 503, 504}
USER_AGENT = "qc-lab-client/1.0"

_CACHED_ENV: dict[str, str] | None = None
_TRYCLOUDFLARE_RE = re.compile(
    r"(?:https?://)?[A-Za-z0-9._-]+\.trycloudflare\.com(?::\d+)?(?:/[^\s\"'<>]*)?",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def load_env(env_path: str | os.PathLike[str] | None = None) -> dict[str, str]:
    """Load LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL from ~/qc-lab/.env."""
    global _CACHED_ENV

    if env_path is None:
        env_override = os.environ.get("QC_ENV_FILE")
        path = Path(env_override).expanduser() if env_override else DEFAULT_ENV_PATH
    else:
        path = Path(env_path).expanduser()

    if not path.is_file():
        raise FileNotFoundError(f"Environment file not found: {path.name}")

    parsed: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = _strip_quotes(val)
        if key:
            parsed[key] = val

    missing = [k for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL") if not parsed.get(k)]
    if missing:
        raise ValueError(f"Missing required keys in env file: {', '.join(missing)}")

    base_url = parsed["LLM_BASE_URL"].rstrip("/")
    result = {
        "LLM_BASE_URL": base_url,
        "LLM_API_KEY": parsed["LLM_API_KEY"],
        "LLM_MODEL": parsed["LLM_MODEL"],
    }
    _CACHED_ENV = dict(result)
    return result


def redact(text: str, env: dict[str, str] | None = None) -> str:
    """Strip API keys, base URLs, tunnel hostnames, and Bearer tokens from text."""
    out = text if isinstance(text, str) else str(text)

    effective_env = env
    if effective_env is None:
        if _CACHED_ENV is not None:
            effective_env = _CACHED_ENV
        else:
            try:
                effective_env = load_env()
            except Exception:
                effective_env = {}

    if effective_env:
        secrets_to_mask: list[str] = []
        api_key = effective_env.get("LLM_API_KEY", "")
        if api_key:
            secrets_to_mask.append(api_key)

        base_url = effective_env.get("LLM_BASE_URL", "")
        if base_url:
            clean_base = base_url.rstrip("/")
            secrets_to_mask.append(clean_base)
            if clean_base.endswith("/v1"):
                secrets_to_mask.append(clean_base[:-3])
            parsed = urllib.parse.urlparse(clean_base)
            if parsed.netloc:
                secrets_to_mask.append(parsed.netloc)
            if parsed.hostname:
                secrets_to_mask.append(parsed.hostname)

        # Replace longest strings first so full URLs are replaced before hostnames.
        for secret in sorted({s for s in secrets_to_mask if s}, key=len, reverse=True):
            out = out.replace(secret, "[REDACTED]")

    out = _TRYCLOUDFLARE_RE.sub("[REDACTED]", out)
    out = _BEARER_RE.sub("Bearer [REDACTED]", out)
    return out


class LLMClient:
    """OpenAI-compatible client for llama-server behind an authenticated endpoint."""

    def __init__(
        self,
        env_path: str | os.PathLike[str] | None = None,
        timeout: int = 120,
        max_retries: int = 3,
    ) -> None:
        self._env = load_env(env_path)
        self._base_url = self._env["LLM_BASE_URL"]
        self._api_key = self._env["LLM_API_KEY"]
        self.model = self._env["LLM_MODEL"]
        self.timeout = timeout
        self.max_retries = max(1, int(max_retries))
        self._ssl_ctx = ssl.create_default_context()

    def __repr__(self) -> str:
        return f"LLMClient(model={self.model!r}, timeout={self.timeout}, max_retries={self.max_retries})"

    def _redact(self, text: Any) -> str:
        return redact(str(text), self._env)

    def _build_headers(
        self,
        *,
        api_key_override: str | None = None,
        include_auth: bool = True,
        json_body: bool = False,
    ) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if json_body:
            headers["Content-Type"] = "application/json"
        if include_auth:
            key = self._api_key if api_key_override is None else api_key_override
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _sleep_backoff(self, attempt: int) -> None:
        delay = min(15.0, 1.5 * (2 ** attempt))
        time.sleep(delay)

    def list_models(
        self,
        api_key_override: str | None = None,
        include_auth: bool = True,
    ) -> tuple[int, dict[str, Any] | str]:
        """Call GET /v1/models and return (http_status, json_body_or_redacted_text)."""
        url = f"{self._base_url}/models"
        headers = self._build_headers(
            api_key_override=api_key_override,
            include_auth=include_auth,
            json_body=False,
        )

        last_err = "unknown error"
        for attempt in range(self.max_retries):
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout, context=self._ssl_ctx) as resp:
                    status = int(resp.status)
                    raw = resp.read().decode("utf-8", errors="replace")
                    safe_raw = self._redact(raw)
                    try:
                        return status, json.loads(safe_raw)
                    except json.JSONDecodeError:
                        return status, safe_raw
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                try:
                    raw = exc.read().decode("utf-8", errors="replace")
                except Exception:
                    raw = str(exc.reason)
                safe_raw = self._redact(raw)
                if status in TRANSIENT_HTTP_CODES and attempt < self.max_retries - 1:
                    last_err = f"HTTP {status}: {safe_raw}"
                    self._sleep_backoff(attempt)
                    continue
                try:
                    return status, json.loads(safe_raw)
                except json.JSONDecodeError:
                    return status, safe_raw
            except (urllib.error.URLError, TimeoutError, socket.timeout, http.client.HTTPException, OSError) as exc:
                last_err = self._redact(f"{type(exc).__name__}: {exc}")
                if attempt < self.max_retries - 1:
                    self._sleep_backoff(attempt)
                    continue
                raise RuntimeError(f"GET /models failed after {self.max_retries} attempts: {last_err}") from None

        raise RuntimeError(f"GET /models failed: {self._redact(last_err)}") from None

    def chat(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int = 512,
        temperature: float | None = None,
        enable_thinking: bool = False,
        stream: bool = False,
        extra_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Call POST /v1/chat/completions with retries, redaction, and timing capture."""
        url = f"{self._base_url}/chat/completions"
        headers = self._build_headers(include_auth=True, json_body=True)
        if stream:
            headers["Accept"] = "text/event-stream"

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "stream": bool(stream),
            "chat_template_kwargs": {"enable_thinking": bool(enable_thinking)},
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if stream:
            payload["stream_options"] = {"include_usage": True}
        if extra_body:
            for key, value in extra_body.items():
                if key == "chat_template_kwargs" and isinstance(value, dict):
                    merged = dict(value)
                    merged["enable_thinking"] = bool(enable_thinking)
                    payload["chat_template_kwargs"] = merged
                else:
                    payload[key] = value

        body_bytes = json.dumps(payload).encode("utf-8")
        last_err = "unknown error"

        for attempt in range(self.max_retries):
            req = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=self.timeout, context=self._ssl_ctx) as resp:
                    status = int(resp.status)
                    if not stream:
                        raw = resp.read().decode("utf-8", errors="replace")
                        elapsed_s = time.perf_counter() - t0
                        data = json.loads(raw)
                        choices = data.get("choices") or []
                        content = ""
                        if choices and isinstance(choices[0], dict):
                            msg = choices[0].get("message") or {}
                            content = msg.get("content") or ""
                        return {
                            "status": status,
                            "content": self._redact(content),
                            "model": str(data.get("model") or self.model),
                            "usage": data.get("usage") or {},
                            "timings": data.get("timings") or {},
                            "elapsed_s": round(elapsed_s, 4),
                            "ttft_s": None,
                        }

                    content_parts: list[str] = []
                    resp_model = self.model
                    usage: dict[str, Any] = {}
                    timings: dict[str, Any] = {}
                    ttft_s: float | None = None

                    for raw_line in resp:
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(chunk, dict):
                            if chunk.get("model"):
                                resp_model = str(chunk["model"])
                            if chunk.get("usage"):
                                usage = chunk["usage"]
                            if chunk.get("timings"):
                                timings = chunk["timings"]
                            choices = chunk.get("choices") or []
                            if choices and isinstance(choices[0], dict):
                                delta = choices[0].get("delta") or {}
                                piece = delta.get("content")
                                if piece:
                                    if ttft_s is None:
                                        ttft_s = time.perf_counter() - t0
                                    content_parts.append(piece)

                    elapsed_s = time.perf_counter() - t0
                    return {
                        "status": status,
                        "content": self._redact("".join(content_parts)),
                        "model": resp_model,
                        "usage": usage,
                        "timings": timings,
                        "elapsed_s": round(elapsed_s, 4),
                        "ttft_s": round(ttft_s, 4) if ttft_s is not None else None,
                    }

            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                try:
                    raw = exc.read().decode("utf-8", errors="replace")
                except Exception:
                    raw = str(exc.reason)
                safe_raw = self._redact(raw)
                last_err = f"HTTP {status}: {safe_raw}"
                if status in TRANSIENT_HTTP_CODES and attempt < self.max_retries - 1:
                    self._sleep_backoff(attempt)
                    continue
                raise RuntimeError(f"POST /chat/completions failed ({last_err})") from None
            except (
                urllib.error.URLError,
                TimeoutError,
                socket.timeout,
                http.client.HTTPException,
                OSError,
                json.JSONDecodeError,
            ) as exc:
                last_err = self._redact(f"{type(exc).__name__}: {exc}")
                if attempt < self.max_retries - 1:
                    self._sleep_backoff(attempt)
                    continue
                raise RuntimeError(
                    f"POST /chat/completions failed after {self.max_retries} attempts: {last_err}"
                ) from None

        raise RuntimeError(f"POST /chat/completions failed: {self._redact(last_err)}") from None
