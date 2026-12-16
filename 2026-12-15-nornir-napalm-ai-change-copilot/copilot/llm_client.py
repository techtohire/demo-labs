"""OpenAI-compatible client for local qwen4-35b-a3b with strict secret redaction."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import requests

try:
    from dotenv import dotenv_values as _dotenv_values
except ImportError:  # pragma: no cover
    _dotenv_values = None


def _parse_env_file(path: Path) -> Dict[str, Optional[str]]:
    """Parse KEY=VALUE pairs from a .env file using python-dotenv when available."""
    if _dotenv_values is not None:
        return dict(_dotenv_values(str(path)))
    parsed: Dict[str, Optional[str]] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        parsed[key] = val
    return parsed


class LLMClientError(RuntimeError):
    """Redacted error raised when the LLM endpoint fails."""


class Redactor:
    """Scrubs LLM URLs, hostnames, API keys, and Bearer tokens from all outputs."""

    _BEARER_RE = re.compile(r"(Authorization\s*:\s*Bearer\s+)\S+", re.IGNORECASE)
    _RAW_BEARER_RE = re.compile(r"(\bBearer\s+)\S+", re.IGNORECASE)
    _EXTERNAL_URL_RE = re.compile(
        r"https?://(?!(?:localhost|127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.))[A-Za-z0-9._-]+(?::\d+)?(?:/[^\s\"'<>]*)?",
        re.IGNORECASE,
    )

    def __init__(self, secrets: Optional[List[str]] = None, urls: Optional[List[str]] = None) -> None:
        self._secrets: List[str] = []
        self._urls: List[str] = []
        for s in secrets or []:
            self.add_secret(s)
        for u in urls or []:
            self.add_url(u)

    def add_secret(self, value: Optional[str]) -> None:
        if not value:
            return
        cleaned = value.strip()
        if cleaned and cleaned not in self._secrets:
            self._secrets.append(cleaned)
            self._secrets.sort(key=len, reverse=True)

    def add_url(self, value: Optional[str]) -> None:
        if not value:
            return
        cleaned = value.strip()
        if not cleaned:
            return
        candidates = [cleaned, cleaned.rstrip("/")]
        parsed = urlparse(cleaned)
        if parsed.netloc:
            candidates.append(parsed.netloc)
        if parsed.hostname:
            candidates.append(parsed.hostname)
        for item in candidates:
            if item and item not in self._urls:
                self._urls.append(item)
        self._urls.sort(key=len, reverse=True)

    def redact(self, text: Any) -> str:
        if text is None:
            return ""
        out = str(text)
        for secret in self._secrets:
            if secret:
                out = out.replace(secret, "[REDACTED_KEY]")
        for url in self._urls:
            if url:
                out = out.replace(url, "[REDACTED_URL]")
        out = self._BEARER_RE.sub(r"\1[REDACTED_KEY]", out)
        out = self._RAW_BEARER_RE.sub(r"\1[REDACTED_KEY]", out)
        out = self._EXTERNAL_URL_RE.sub("[REDACTED_URL]", out)
        return out

    def redact_obj(self, obj: Any) -> Any:
        if isinstance(obj, str):
            return self.redact(obj)
        if isinstance(obj, list):
            return [self.redact_obj(item) for item in obj]
        if isinstance(obj, tuple):
            return [self.redact_obj(item) for item in obj]
        if isinstance(obj, dict):
            return {self.redact(k): self.redact_obj(v) for k, v in obj.items()}
        return obj


@dataclass(frozen=True)
class LLMConfig:
    base_url_v1: str
    api_key: str
    model: str
    env_path: str


def normalize_base_url(raw_url: str) -> str:
    """Ensure the OpenAI-compatible base URL ends with /v1."""
    url = raw_url.strip().rstrip("/")
    if not url:
        raise ValueError("LLM_BASE_URL is empty")
    if not url.endswith("/v1"):
        url = f"{url}/v1"
    return url


def resolve_env_path(env_file: Optional[str] = None) -> Path:
    if env_file:
        return Path(env_file).expanduser()
    override = os.environ.get("COPILOT_ENV_FILE")
    if override:
        return Path(override).expanduser()
    return Path("~/copilot-lab/.env").expanduser()


def load_llm_config(env_file: Optional[str] = None) -> tuple[LLMConfig, Redactor]:
    """Load LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL strictly from .env."""
    env_path = resolve_env_path(env_file)
    if not env_path.is_file():
        raise LLMClientError(
            f"LLM environment file not found at {env_path}. "
            "Create it from .env.example (mode 600) with LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL."
        )

    values = _parse_env_file(env_path)
    raw_url = (values.get("LLM_BASE_URL") or "").strip()
    api_key = (values.get("LLM_API_KEY") or "").strip()
    model = (values.get("LLM_MODEL") or "").strip()

    redactor = Redactor(secrets=[api_key], urls=[raw_url])

    missing = [
        name
        for name, val in (
            ("LLM_BASE_URL", raw_url),
            ("LLM_API_KEY", api_key),
            ("LLM_MODEL", model),
        )
        if not val
    ]
    if missing:
        raise LLMClientError(f"Missing required keys in .env: {', '.join(missing)}")

    base_url_v1 = normalize_base_url(raw_url)
    redactor.add_url(base_url_v1)

    return (
        LLMConfig(
            base_url_v1=base_url_v1,
            api_key=api_key,
            model=model,
            env_path=str(env_path),
        ),
        redactor,
    )


def extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Extract a JSON object from raw model output (plain JSON or fenced block)."""
    text = raw_text.strip()
    if not text:
        raise ValueError("LLM returned empty response text")

    # Strip <think>...</think> if any model template emits residual empty tags.
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

    # 1. Direct JSON parse.
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # 2. Markdown ```json ... ``` fenced block.
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        parsed = json.loads(fence_match.group(1))
        if isinstance(parsed, dict):
            return parsed

    # 3. First balanced {...} substring.
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Could not parse a JSON object from LLM response")


class LLMClient:
    """HTTP client for the local OpenAI-compatible qwen4-35b-a3b server."""

    _RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}

    def __init__(
        self,
        config: LLMConfig,
        redactor: Redactor,
        timeout_seconds: int = 120,
        max_retries: int = 4,
        backoff_base_seconds: float = 2.0,
    ) -> None:
        self.config = config
        self.redactor = redactor
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            }
        )

    @classmethod
    def from_env(
        cls,
        env_file: Optional[str] = None,
        timeout_seconds: int = 120,
        max_retries: int = 4,
        backoff_base_seconds: float = 2.0,
    ) -> "LLMClient":
        config, redactor = load_llm_config(env_file=env_file)
        return cls(
            config=config,
            redactor=redactor,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            backoff_base_seconds=backoff_base_seconds,
        )

    def _request_with_retry(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> tuple[requests.Response, float]:
        url = f"{self.config.base_url_v1}/{path.lstrip('/')}"
        last_error: Optional[str] = None

        for attempt in range(1, self.max_retries + 1):
            t0 = time.monotonic()
            try:
                resp = self._session.request(
                    method=method,
                    url=url,
                    json=payload,
                    timeout=self.timeout_seconds,
                )
                elapsed = time.monotonic() - t0

                if resp.status_code in self._RETRYABLE_STATUS and attempt < self.max_retries:
                    delay = self.backoff_base_seconds * (2 ** (attempt - 1))
                    last_error = f"HTTP {resp.status_code}"
                    time.sleep(delay)
                    continue

                if resp.status_code >= 400:
                    body_snippet = self.redactor.redact(resp.text[:300])
                    raise LLMClientError(
                        f"LLM API returned HTTP {resp.status_code} on /{path.lstrip('/')}: {body_snippet}"
                    )

                return resp, elapsed
            except LLMClientError:
                raise
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_error = self.redactor.redact(f"{type(exc).__name__}: {exc}")
                if attempt < self.max_retries:
                    delay = self.backoff_base_seconds * (2 ** (attempt - 1))
                    time.sleep(delay)
                    continue
                raise LLMClientError(
                    f"LLM API request failed after {self.max_retries} attempts on /{path.lstrip('/')}: {last_error}"
                ) from None
            except requests.RequestException as exc:
                msg = self.redactor.redact(f"{type(exc).__name__}: {exc}")
                raise LLMClientError(f"LLM API request error on /{path.lstrip('/')}: {msg}") from None

        raise LLMClientError(
            f"LLM API request failed after {self.max_retries} attempts on /{path.lstrip('/')}: {last_error}"
        )

    def health_check(self) -> Dict[str, Any]:
        """Verify GET /v1/models returns 200 and lists the configured model (redacted)."""
        resp, elapsed = self._request_with_retry("GET", "models")
        try:
            data = resp.json()
        except ValueError as exc:
            raise LLMClientError(
                f"Invalid JSON from /v1/models: {self.redactor.redact(exc)}"
            ) from None

        model_ids = [
            item.get("id", "")
            for item in data.get("data", [])
            if isinstance(item, dict)
        ]
        return self.redactor.redact_obj(
            {
                "status_code": resp.status_code,
                "ok": resp.status_code == 200,
                "configured_model": self.config.model,
                "models": model_ids,
                "model_available": self.config.model in model_ids,
                "latency_seconds": round(elapsed, 3),
            }
        )

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> Dict[str, Any]:
        """Call POST /v1/chat/completions with enable_thinking=False for fast replies."""
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        resp, elapsed = self._request_with_retry("POST", "chat/completions", payload=payload)
        try:
            data = resp.json()
        except ValueError as exc:
            raise LLMClientError(
                f"Invalid JSON from /v1/chat/completions: {self.redactor.redact(exc)}"
            ) from None

        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise LLMClientError("LLM response contained no choices")

        message = choices[0].get("message") or {}
        content = message.get("content") or ""
        usage = data.get("usage") or {}

        return self.redactor.redact_obj(
            {
                "model": data.get("model", self.config.model),
                "content": content,
                "finish_reason": choices[0].get("finish_reason"),
                "usage": {
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                    "total_tokens": usage.get("total_tokens"),
                },
                "latency_seconds": round(elapsed, 3),
            }
        )
