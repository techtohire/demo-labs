"""OpenAI-compatible LLM client with strict URL/key redaction and backoff retries.

Security contract:
- Never print, log, or raise raw LLM_BASE_URL or LLM_API_KEY values.
- Always load credentials from `.env` (or environment variables).
- Always include `"chat_template_kwargs": {"enable_thinking": false}`.
- Never switch models on failure; retry with exponential backoff and report clearly.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from dotenv import dotenv_values

DEFAULT_ENV_PATHS = (
    Path.home() / "rita-lab" / ".env",
    Path(".env"),
)
DEFAULT_MODEL = "qwen4-35b-a3b"
DEFAULT_TIMEOUT_SECONDS = 120
DEFAULT_MAX_RETRIES = 5
DEFAULT_BACKOFF_BASE = 2.0


@dataclass(frozen=True)
class LLMConfig:
    """Loaded LLM endpoint configuration (keep private; never serialize)."""

    base_url: str
    api_key: str
    model: str
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES
    backoff_base: float = DEFAULT_BACKOFF_BASE

    def __repr__(self) -> str:
        return (
            f"LLMConfig(base_url='[REDACTED_LLM_URL]', "
            f"api_key='[REDACTED_API_KEY]', model={self.model!r})"
        )


class SecretRedactor:
    """Redacts secret URLs, hostnames, API keys, and Bearer tokens from text."""

    _BEARER_RE = re.compile(r"(Bearer\s+)[^\s\"',;]+", re.IGNORECASE)
    _TUNNEL_URL_RE = re.compile(
        r"https?://[a-zA-Z0-9._-]+(?:\.tunnel\.invalid)[^\s\"'<>]*",
        re.IGNORECASE,
    )
    _API_KEY_HEADER_RE = re.compile(
        r"((?:api[_-]?key|authorization|x-api-key)\s*[:=]\s*['\"]?)([^\s\"',;]+)",
        re.IGNORECASE,
    )

    def __init__(self, base_url: str = "", api_key: str = "") -> None:
        self._literals: list[tuple[str, str]] = []
        if api_key:
            self._literals.append((api_key, "[REDACTED_API_KEY]"))
        if base_url:
            cleaned = base_url.strip().rstrip("/")
            if cleaned:
                self._literals.append((cleaned, "[REDACTED_LLM_URL]"))
                parsed = urlparse(cleaned)
                if parsed.scheme and parsed.netloc:
                    origin = f"{parsed.scheme}://{parsed.netloc}"
                    if origin != cleaned:
                        self._literals.append((origin, "[REDACTED_LLM_URL]"))
                if parsed.hostname and parsed.hostname not in {"127.0.0.1", "localhost"}:
                    self._literals.append((parsed.hostname, "[REDACTED_LLM_HOST]"))
        # Replace longest secrets first to avoid partial leakage
        self._literals.sort(key=lambda item: len(item[0]), reverse=True)

    def redact(self, text: str) -> str:
        """Return text with all configured secrets and tunnel URLs scrubbed."""
        if not text:
            return text
        out = str(text)
        for secret, placeholder in self._literals:
            if secret:
                out = out.replace(secret, placeholder)
        out = self._BEARER_RE.sub(r"\1[REDACTED_API_KEY]", out)
        out = self._TUNNEL_URL_RE.sub("[REDACTED_LLM_URL]", out)
        out = self._API_KEY_HEADER_RE.sub(r"\1[REDACTED_SECRET]", out)
        return out

    def redact_obj(self, obj: Any) -> Any:
        """Recursively redact strings inside JSON-like Python structures."""
        if isinstance(obj, str):
            return self.redact(obj)
        if isinstance(obj, list):
            return [self.redact_obj(v) for v in obj]
        if isinstance(obj, tuple):
            return [self.redact_obj(v) for v in obj]
        if isinstance(obj, dict):
            return {str(k): self.redact_obj(v) for k, v in obj.items()}
        return obj


class LLMClientError(RuntimeError):
    """Sanitized LLM client error that never exposes credentials or endpoint URLs."""


@dataclass
class LLMCallResult:
    """Sanitized result of a chat completion call."""

    model: str
    raw_content: str
    elapsed_seconds: float
    attempts: int
    http_status: int
    usage: dict[str, Any]
    finish_reason: str | None = None


def resolve_env_file(env_file: str | Path | None = None) -> Path | None:
    """Locate the .env file without reading or printing its contents."""
    if env_file is not None:
        candidate = Path(env_file).expanduser()
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"Specified env file does not exist: {candidate.name}")
    for candidate in DEFAULT_ENV_PATHS:
        if candidate.is_file():
            return candidate
    return None


def load_llm_config(
    env_file: str | Path | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> tuple[LLMConfig, SecretRedactor]:
    """Load LLM_BASE_URL, LLM_API_KEY, LLM_MODEL from .env or environment."""
    values: dict[str, str | None] = {}
    located = resolve_env_file(env_file)
    if located is not None:
        values.update(dotenv_values(located))

    base_url = (
        os.environ.get("LLM_BASE_URL") or values.get("LLM_BASE_URL") or ""
    ).strip()
    api_key = (
        os.environ.get("LLM_API_KEY") or values.get("LLM_API_KEY") or ""
    ).strip()
    model = (
        os.environ.get("LLM_MODEL") or values.get("LLM_MODEL") or DEFAULT_MODEL
    ).strip()

    redactor = SecretRedactor(base_url=base_url, api_key=api_key)

    if not base_url or "REPLACE-WITH" in base_url:
        raise LLMClientError(
            "LLM_BASE_URL is missing or placeholder. Populate ~/rita-lab/.env (mode 600)."
        )
    if not api_key or "REPLACE-WITH" in api_key:
        raise LLMClientError(
            "LLM_API_KEY is missing or placeholder. Populate ~/rita-lab/.env (mode 600)."
        )

    config = LLMConfig(
        base_url=base_url.rstrip("/"),
        api_key=api_key,
        model=model or DEFAULT_MODEL,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
    )
    return config, redactor


class OpenAICompatClient:
    """Minimal OpenAI-compatible client tailored for llama.cpp / Qwen4-35B-A3B."""

    def __init__(self, config: LLMConfig, redactor: SecretRedactor) -> None:
        self._config = config
        self.redactor = redactor
        self._session = requests.Session()

    @property
    def model(self) -> str:
        return self._config.model

    def _endpoint(self, path: str) -> str:
        base = self._config.base_url.rstrip("/")
        if base.endswith("/v1") and path.startswith("/v1/"):
            return f"{base}{path[3:]}"
        return f"{base}{path}"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._config.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def healthcheck(self) -> dict[str, Any]:
        """Verify endpoint reachability via GET /v1/models without leaking secrets."""
        url = self._endpoint("/v1/models")
        try:
            resp = self._session.get(
                url,
                headers=self._headers(),
                timeout=min(30, self._config.timeout_seconds),
            )
        except requests.RequestException as exc:
            raise LLMClientError(
                f"LLM healthcheck request failed: {self.redactor.redact(str(exc))}"
            ) from None

        if resp.status_code != 200:
            snippet = self.redactor.redact(resp.text[:240])
            raise LLMClientError(
                f"LLM healthcheck returned HTTP {resp.status_code}: {snippet}"
            )

        try:
            data = resp.json()
        except ValueError:
            raise LLMClientError("LLM healthcheck returned non-JSON body.") from None

        model_ids = [
            item.get("id", "")
            for item in data.get("data", [])
            if isinstance(item, dict)
        ]
        return {
            "ok": True,
            "http_status": resp.status_code,
            "configured_model": self._config.model,
            "served_models": model_ids,
        }

    def chat_completion(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        on_retry: Any = None,
    ) -> LLMCallResult:
        """Call POST /v1/chat/completions with enable_thinking=false and exponential backoff."""
        url = self._endpoint("/v1/chat/completions")
        payload: dict[str, Any] = {
            "model": self._config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }

        last_error = "Unknown LLM API error"
        start_time = time.monotonic()

        for attempt in range(1, self._config.max_retries + 1):
            try:
                resp = self._session.post(
                    url,
                    headers=self._headers(),
                    json=payload,
                    timeout=self._config.timeout_seconds,
                )
            except requests.RequestException as exc:
                last_error = f"Transport error on attempt {attempt}: {self.redactor.redact(str(exc))}"
            else:
                if resp.status_code == 200:
                    elapsed = round(time.monotonic() - start_time, 2)
                    try:
                        body = resp.json()
                    except ValueError:
                        last_error = f"Invalid JSON response on attempt {attempt}."
                    else:
                        choices = body.get("choices") or []
                        if not choices or not isinstance(choices[0], dict):
                            last_error = (
                                f"Missing choices in LLM response on attempt {attempt}."
                            )
                        else:
                            msg = choices[0].get("message") or {}
                            content = msg.get("content")
                            if content is None:
                                last_error = (
                                    f"Empty message content on attempt {attempt}."
                                )
                            else:
                                return LLMCallResult(
                                    model=str(body.get("model") or self._config.model),
                                    raw_content=self.redactor.redact(str(content)),
                                    elapsed_seconds=elapsed,
                                    attempts=attempt,
                                    http_status=resp.status_code,
                                    usage=self.redactor.redact_obj(
                                        body.get("usage") or {}
                                    ),
                                    finish_reason=choices[0].get("finish_reason"),
                                )
                elif resp.status_code in {401, 403}:
                    snippet = self.redactor.redact(resp.text[:240])
                    raise LLMClientError(
                        f"LLM authentication failed (HTTP {resp.status_code}). "
                        f"Check LLM_API_KEY in .env. Details: {snippet}"
                    )
                elif resp.status_code == 400:
                    snippet = self.redactor.redact(resp.text[:300])
                    raise LLMClientError(
                        f"LLM request rejected (HTTP 400): {snippet}"
                    )
                else:
                    snippet = self.redactor.redact(resp.text[:240])
                    last_error = (
                        f"HTTP {resp.status_code} on attempt {attempt}: {snippet}"
                    )

            if attempt < self._config.max_retries:
                delay = self._config.backoff_base * (2 ** (attempt - 1))
                if callable(on_retry):
                    on_retry(attempt, self._config.max_retries, delay, last_error)
                time.sleep(delay)

        raise LLMClientError(
            f"LLM API failed after {self._config.max_retries} attempts "
            f"(model={self._config.model}; never switching models). Last error: {last_error}"
        )
