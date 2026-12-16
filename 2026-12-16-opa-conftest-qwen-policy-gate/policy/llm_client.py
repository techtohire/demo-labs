#!/usr/bin/env python3
"""OpenAI-compatible local LLM client with strict secret redaction and retries.

Loads LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL from a .env file (mode 600).
NEVER prints, logs, or leaks LLM_BASE_URL or LLM_API_KEY in outputs or exceptions.
Always sends {"chat_template_kwargs": {"enable_thinking": false}} and never
switches away from the configured LLM_MODEL.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover - stdlib fallback
    requests = None


DEFAULT_MODEL = "qwen4-35b-a3b"
TRANSIENT_HTTP_CODES = {408, 429, 500, 502, 503, 504, 520, 522, 524}


class LLMClientError(RuntimeError):
    """Sanitized exception raised on LLM client/API errors."""


@dataclass
class LLMResponse:
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_seconds: float
    finish_reason: str
    attempts: int


def _parse_env_file(path: Path) -> Dict[str, str]:
    values: Dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


def _candidate_env_paths(explicit_path: Optional[str] = None) -> List[Path]:
    paths: List[Path] = []
    if explicit_path:
        paths.append(Path(explicit_path).expanduser())
    env_override = os.environ.get("OPA_LAB_ENV_FILE")
    if env_override:
        paths.append(Path(env_override).expanduser())
    # Repo root relative to policy/llm_client.py
    paths.append(Path(__file__).resolve().parent.parent / ".env")
    # Current working directory
    paths.append(Path.cwd() / ".env")
    # Standard lab location inside VM / ci node
    paths.append(Path.home() / "opa-lab" / ".env")
    # Deduplicate preserving order
    seen = set()
    unique: List[Path] = []
    for p in paths:
        rp = str(p)
        if rp not in seen:
            seen.add(rp)
            unique.append(p)
    return unique


class LLMClient:
    """OpenAI-compatible chat completions client with mandatory redaction."""

    def __init__(
        self,
        env_path: Optional[str] = None,
        timeout: int = 180,
        max_retries: int = 4,
        base_backoff: float = 3.0,
    ) -> None:
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.base_backoff = base_backoff

        loaded: Dict[str, str] = {}
        self._env_source: str = "environment"
        if env_path is not None:
            explicit = Path(env_path).expanduser()
            if not explicit.is_file():
                raise LLMClientError("Specified .env file does not exist")
            loaded = _parse_env_file(explicit)
            self._env_source = explicit.name
        else:
            for cand in _candidate_env_paths(None):
                if cand.is_file():
                    loaded = _parse_env_file(cand)
                    self._env_source = cand.name
                    break

        base_url = (loaded.get("LLM_BASE_URL") or os.environ.get("LLM_BASE_URL") or "").strip()
        api_key = (loaded.get("LLM_API_KEY") or os.environ.get("LLM_API_KEY") or "").strip()
        model = (loaded.get("LLM_MODEL") or os.environ.get("LLM_MODEL") or DEFAULT_MODEL).strip()

        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model or DEFAULT_MODEL

        # Build redaction targets immediately so even config errors are safe
        self._secret_urls: List[str] = []
        self._secret_keys: List[str] = []
        if self._base_url:
            self._secret_urls.append(self._base_url)
            parsed = urllib.parse.urlparse(self._base_url)
            if parsed.scheme and parsed.netloc:
                self._secret_urls.append(f"{parsed.scheme}://{parsed.netloc}")
            if parsed.netloc:
                self._secret_urls.append(parsed.netloc)
            if parsed.hostname:
                self._secret_urls.append(parsed.hostname)
        if self._api_key:
            self._secret_keys.append(self._api_key)

        if not self._base_url or "REPLACE-WITH-YOUR" in self._base_url:
            raise LLMClientError("LLM_BASE_URL is missing or placeholder in .env")
        if not self._api_key or "REPLACE-WITH-YOUR" in self._api_key:
            raise LLMClientError("LLM_API_KEY is missing or placeholder in .env")

        if not self._base_url.endswith("/v1"):
            self._api_root = f"{self._base_url}/v1"
        else:
            self._api_root = self._base_url

    def redact(self, text: Any) -> str:
        """Remove any trace of LLM_BASE_URL, its host, or LLM_API_KEY from text."""
        if text is None:
            return ""
        out = str(text)
        for key in sorted(self._secret_keys, key=len, reverse=True):
            if key:
                out = out.replace(key, "[REDACTED_KEY]")
        for url_part in sorted(self._secret_urls, key=len, reverse=True):
            if url_part and len(url_part) >= 4:
                out = out.replace(url_part, "[REDACTED_URL]")
        # Defensive regex scrubbing for auth headers and env lines
        out = re.sub(r"(?i)(Authorization\s*:\s*Bearer\s+)[^\s\"']+", r"\1[REDACTED_KEY]", out)
        out = re.sub(r"(?m)^(LLM_API_KEY\s*=\s*).*$", r"\1[REDACTED_KEY]", out)
        out = re.sub(r"(?m)^(LLM_BASE_URL\s*=\s*).*$", r"\1[REDACTED_URL]", out)
        return out

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _http_request(self, method: str, endpoint: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self._api_root}/{endpoint.lstrip('/')}"
        last_err: Optional[str] = None

        for attempt in range(1, self.max_retries + 1):
            try:
                if requests is not None:
                    resp = requests.request(
                        method=method,
                        url=url,
                        headers=self._headers(),
                        json=payload if payload is not None else None,
                        timeout=self.timeout,
                    )
                    status = resp.status_code
                    body_text = resp.text
                else:
                    data = json.dumps(payload).encode("utf-8") if payload is not None else None
                    req = urllib.request.Request(url, data=data, headers=self._headers(), method=method)
                    try:
                        with urllib.request.urlopen(req, timeout=self.timeout) as resp_obj:
                            status = resp_obj.status
                            body_text = resp_obj.read().decode("utf-8", errors="replace")
                    except urllib.error.HTTPError as he:
                        status = he.code
                        body_text = he.read().decode("utf-8", errors="replace")

                if 200 <= status < 300:
                    try:
                        parsed = json.loads(body_text)
                        parsed["_attempts"] = attempt
                        return parsed
                    except json.JSONDecodeError as je:
                        raise LLMClientError(
                            self.redact(f"Invalid JSON from LLM endpoint (HTTP {status}): {je}")
                        ) from None

                redacted_body = self.redact(body_text[:400])
                last_err = f"HTTP {status} from LLM endpoint: {redacted_body}"
                if status not in TRANSIENT_HTTP_CODES or attempt == self.max_retries:
                    raise LLMClientError(self.redact(last_err))

            except LLMClientError:
                raise
            except Exception as exc:
                last_err = self.redact(f"{type(exc).__name__}: {exc}")
                if attempt == self.max_retries:
                    raise LLMClientError(f"LLM request failed after {attempt} attempts: {last_err}") from None

            sleep_s = self.base_backoff * (2 ** (attempt - 1)) + random.uniform(0.0, 0.75)
            sys.stderr.write(
                f"[llm_client] Transient error on attempt {attempt}/{self.max_retries} "
                f"({self.redact(last_err)}); retrying in {sleep_s:.1f}s...\n"
            )
            time.sleep(sleep_s)

        raise LLMClientError(self.redact(last_err or "Unknown LLM error"))

    def check_health(self) -> List[str]:
        """Call GET /v1/models and return available model IDs (sanitized)."""
        data = self._http_request("GET", "/models")
        models = [item.get("id", "") for item in data.get("data", []) if isinstance(item, dict)]
        return [self.redact(m) for m in models if m]

    def _http_request_stream(self, endpoint: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """POST an SSE-streaming chat completion so HTTPS tunnels never hit idle timeouts."""
        url = f"{self._api_root}/{endpoint.lstrip('/')}"
        last_err: Optional[str] = None

        for attempt in range(1, self.max_retries + 1):
            try:
                chunks: List[str] = []
                model_name = self.model
                finish_reason = ""
                usage: Dict[str, Any] = {}

                if requests is not None:
                    with requests.post(
                        url=url,
                        headers=self._headers(),
                        json=payload,
                        timeout=(30, self.timeout),
                        stream=True,
                    ) as resp:
                        status = resp.status_code
                        if not (200 <= status < 300):
                            body_text = self.redact(resp.text[:400])
                            last_err = f"HTTP {status} from LLM endpoint: {body_text}"
                            if status not in TRANSIENT_HTTP_CODES or attempt == self.max_retries:
                                raise LLMClientError(self.redact(last_err))
                            raise RuntimeError(last_err)

                        for raw_line in resp.iter_lines(decode_unicode=True):
                            if not raw_line:
                                continue
                            line = raw_line.strip()
                            if not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                evt = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            if evt.get("model"):
                                model_name = str(evt["model"])
                            if isinstance(evt.get("usage"), dict):
                                usage = evt["usage"]
                            choices = evt.get("choices") or []
                            if choices and isinstance(choices[0], dict):
                                delta = choices[0].get("delta") or {}
                                if delta.get("content"):
                                    chunks.append(str(delta["content"]))
                                if choices[0].get("finish_reason"):
                                    finish_reason = str(choices[0]["finish_reason"])
                else:
                    data = json.dumps(payload).encode("utf-8")
                    req = urllib.request.Request(url, data=data, headers=self._headers(), method="POST")
                    try:
                        with urllib.request.urlopen(req, timeout=self.timeout) as resp_obj:
                            for raw_bytes in resp_obj:
                                line = raw_bytes.decode("utf-8", errors="replace").strip()
                                if not line.startswith("data:"):
                                    continue
                                data_str = line[5:].strip()
                                if data_str == "[DONE]":
                                    break
                                try:
                                    evt = json.loads(data_str)
                                except json.JSONDecodeError:
                                    continue
                                if evt.get("model"):
                                    model_name = str(evt["model"])
                                if isinstance(evt.get("usage"), dict):
                                    usage = evt["usage"]
                                choices = evt.get("choices") or []
                                if choices and isinstance(choices[0], dict):
                                    delta = choices[0].get("delta") or {}
                                    if delta.get("content"):
                                        chunks.append(str(delta["content"]))
                                    if choices[0].get("finish_reason"):
                                        finish_reason = str(choices[0]["finish_reason"])
                    except urllib.error.HTTPError as he:
                        status = he.code
                        body_text = self.redact(he.read().decode("utf-8", errors="replace")[:400])
                        last_err = f"HTTP {status} from LLM endpoint: {body_text}"
                        if status not in TRANSIENT_HTTP_CODES or attempt == self.max_retries:
                            raise LLMClientError(self.redact(last_err)) from None
                        raise RuntimeError(last_err) from None

                return {
                    "model": model_name,
                    "choices": [{"message": {"content": "".join(chunks)}, "finish_reason": finish_reason}],
                    "usage": usage,
                    "_attempts": attempt,
                }

            except LLMClientError:
                raise
            except Exception as exc:
                last_err = self.redact(f"{type(exc).__name__}: {exc}")
                if attempt == self.max_retries:
                    raise LLMClientError(f"LLM request failed after {attempt} attempts: {last_err}") from None

            sleep_s = self.base_backoff * (2 ** (attempt - 1)) + random.uniform(0.0, 0.75)
            sys.stderr.write(
                f"[llm_client] Transient error on attempt {attempt}/{self.max_retries} "
                f"({self.redact(last_err)}); retrying in {sleep_s:.1f}s...\n"
            )
            sys.stderr.flush()
            time.sleep(sleep_s)

        raise LLMClientError(self.redact(last_err or "Unknown LLM error"))

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 4096,
        stream: bool = True,
    ) -> LLMResponse:
        """Call POST /v1/chat/completions with enable_thinking=false and pinned model."""
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        t0 = time.monotonic()
        if stream:
            payload["stream"] = True
            payload["stream_options"] = {"include_usage": True}
            data = self._http_request_stream("/chat/completions", payload=payload)
        else:
            data = self._http_request("POST", "/chat/completions", payload=payload)
        elapsed = round(time.monotonic() - t0, 2)

        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise LLMClientError("LLM response contained no choices")

        msg = choices[0].get("message") or {}
        content = msg.get("content") or ""
        # Defensively strip any residual thinking tags if a backend ever emits them
        content = re.sub(r"<think>.*?</think>\s*", "", content, flags=re.DOTALL)
        content = self.redact(content)

        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))

        return LLMResponse(
            content=content,
            model=self.redact(data.get("model") or self.model),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_seconds=elapsed,
            finish_reason=str(choices[0].get("finish_reason") or ""),
            attempts=int(data.get("_attempts") or 1),
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify local LLM endpoint health (redacted).")
    parser.add_argument("--env", default=None, help="Optional path to .env file")
    parser.add_argument("--check", action="store_true", help="Test GET /v1/models")
    parser.add_argument("--ping", action="store_true", help="Send a minimal chat completion test")
    args = parser.parse_args()

    try:
        client = LLMClient(env_path=args.env)
        if args.check or not args.ping:
            models = client.check_health()
            print(f"[OK] LLM endpoint reachable (URL/key redacted). Configured model: {client.model}")
            print(f"     Reported models: {', '.join(models) if models else '(none listed)'}")
        if args.ping:
            resp = client.chat(
                [{"role": "user", "content": "Reply with exactly: READY"}],
                temperature=0.0,
                max_tokens=32,
            )
            print(
                f"[OK] Chat completion succeeded in {resp.latency_seconds}s "
                f"(model={resp.model}, tokens={resp.total_tokens}): {resp.content.strip()}"
            )
        return 0
    except LLMClientError as err:
        sys.stderr.write(f"[ERROR] {err}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
