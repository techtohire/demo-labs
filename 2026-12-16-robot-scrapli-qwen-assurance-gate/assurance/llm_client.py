"""Redacted OpenAI-compatible local LLM client for qwen4-35b-a3b.

Security rules enforced by this module:
- Loads LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL from `.env` (or environment).
- NEVER prints, echoes, logs, returns, or raises raw URLs or API keys.
- Always sends `chat_template_kwargs: {"enable_thinking": false}`.
- Retries transient errors/timeouts with exponential backoff; never switches models.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

import requests


DEFAULT_TIMEOUT_SECONDS = 240
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_BACKOFFS = (5, 15, 30)
DEFAULT_MODEL = "qwen4-35b-a3b"


class LLMClientError(RuntimeError):
    """Raised when the LLM API call fails after retries (always redacted)."""


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str = DEFAULT_MODEL
    env_source: str = ""

    def secret_tokens(self) -> List[str]:
        tokens: List[str] = []
        if self.api_key:
            tokens.append(self.api_key)
        if self.base_url:
            clean_url = self.base_url.rstrip("/")
            tokens.append(clean_url)
            if clean_url.endswith("/v1"):
                tokens.append(clean_url[:-3])
            parsed = urlparse(clean_url)
            if parsed.netloc:
                tokens.append(parsed.netloc)
            if parsed.hostname:
                tokens.append(parsed.hostname)
        # Deduplicate longest-first so full URLs are replaced before hostnames
        return sorted({t for t in tokens if t and len(t) >= 4}, key=len, reverse=True)


@dataclass
class LLMResponse:
    content: str
    model: str
    elapsed_seconds: float
    attempts: int
    usage: Dict[str, Any] = field(default_factory=dict)
    finish_reason: str = ""


def _parse_env_file(path: Path) -> Dict[str, str]:
    values: Dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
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


def candidate_env_paths(explicit_path: Optional[str] = None) -> List[Path]:
    paths: List[Path] = []
    if explicit_path:
        paths.append(Path(explicit_path).expanduser())
    if os.environ.get("RF_LAB_ENV"):
        paths.append(Path(os.environ["RF_LAB_ENV"]).expanduser())
    paths.extend(
        [
            Path.cwd() / ".env",
            Path(__file__).resolve().parent.parent / ".env",
            Path("/home/netops/rf-lab/.env"),
            Path.home() / "rf-lab" / ".env",
        ]
    )
    seen: set[str] = set()
    unique: List[Path] = []
    for p in paths:
        key = str(p)
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def load_llm_config(env_path: Optional[str] = None) -> LLMConfig:
    file_vals: Dict[str, str] = {}
    source = "environment"
    for candidate in candidate_env_paths(env_path):
        if candidate.is_file():
            file_vals = _parse_env_file(candidate)
            source = str(candidate)
            break

    base_url = (os.environ.get("LLM_BASE_URL") or file_vals.get("LLM_BASE_URL") or "").strip().rstrip("/")
    api_key = (os.environ.get("LLM_API_KEY") or file_vals.get("LLM_API_KEY") or "").strip()
    model = (os.environ.get("LLM_MODEL") or file_vals.get("LLM_MODEL") or DEFAULT_MODEL).strip()

    if not base_url:
        raise LLMClientError(
            "LLM_BASE_URL is not configured. Place credentials in .env (chmod 600) or RF_LAB_ENV."
        )
    if not api_key:
        raise LLMClientError(
            "LLM_API_KEY is not configured. Place credentials in .env (chmod 600) or RF_LAB_ENV."
        )
    if not base_url.endswith("/v1"):
        base_url = f"{base_url}/v1"

    return LLMConfig(base_url=base_url, api_key=api_key, model=model, env_source=source)


def redact_text(text: str, secrets: Iterable[str] = ()) -> str:
    """Scrub API keys, LLM endpoint URLs/hostnames, and Bearer tokens from text."""
    if not text:
        return text
    result = str(text)
    for token in sorted({s for s in secrets if s and len(s) >= 4}, key=len, reverse=True):
        if token.startswith("http://") or token.startswith("https://"):
            result = result.replace(token, "[REDACTED_LLM_URL]")
        else:
            result = result.replace(token, "[REDACTED_SECRET]")
    # Defense-in-depth scrubbing of Bearer tokens and quick-tunnel URLs
    result = re.sub(
        r"(Authorization\s*:\s*Bearer\s+)\S+",
        r"\1[REDACTED_TOKEN]",
        result,
        flags=re.IGNORECASE,
    )
    result = re.sub(
        r"Bearer\s+[A-Za-z0-9._\-]{12,}",
        "Bearer [REDACTED_TOKEN]",
        result,
    )
    result = re.sub(
        r"https?://[A-Za-z0-9.\-]+\.(?:trycloudflare|ngrok(?:-free)?|loca\.lt)\S*",
        "[REDACTED_LLM_URL]",
        result,
        flags=re.IGNORECASE,
    )
    return result


def redact_obj(obj: Any, secrets: Iterable[str] = ()) -> Any:
    """Recursively redact strings inside JSON-serializable structures."""
    if isinstance(obj, str):
        return redact_text(obj, secrets)
    if isinstance(obj, list):
        return [redact_obj(item, secrets) for item in obj]
    if isinstance(obj, dict):
        return {
            redact_text(str(k), secrets): redact_obj(v, secrets)
            for k, v in obj.items()
        }
    return obj


class LLMClient:
    """OpenAI-compatible client for the operator-hosted qwen4-35b-a3b server."""

    def __init__(
        self,
        config: Optional[LLMConfig] = None,
        env_path: Optional[str] = None,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> None:
        self.config = config or load_llm_config(env_path)
        self.timeout = int(timeout)
        self.max_retries = max(1, int(max_retries))
        self._secrets = self.config.secret_tokens()

    def redact(self, text: str) -> str:
        return redact_text(text, self._secrets)

    def redact_data(self, obj: Any) -> Any:
        return redact_obj(obj, self._secrets)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

    def check_health(self) -> Dict[str, Any]:
        """Call GET /v1/models and return redacted health metadata."""
        url = f"{self.config.base_url}/models"
        start = time.monotonic()
        try:
            resp = requests.get(url, headers=self._headers(), timeout=30)
        except requests.RequestException as exc:
            raise LLMClientError(
                f"LLM health check failed: {self.redact(str(exc))}"
            ) from None
        elapsed = round(time.monotonic() - start, 2)
        if resp.status_code != 200:
            raise LLMClientError(
                f"LLM health check returned HTTP {resp.status_code}: "
                f"{self.redact(resp.text[:300])}"
            )
        data = resp.json()
        model_ids = [
            m.get("id", "")
            for m in (data.get("data") or [])
            if isinstance(m, dict)
        ]
        return {
            "status": "ok",
            "configured_model": self.config.model,
            "available_models": model_ids,
            "elapsed_seconds": elapsed,
        }

    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        max_tokens: int = 2560,
        temperature: float = 0.1,
        timeout: Optional[int] = None,
    ) -> LLMResponse:
        """Send a chat completion request with thinking disabled and backoff retries."""
        url = f"{self.config.base_url}/chat/completions"
        req_timeout = int(timeout or self.timeout)
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
            "chat_template_kwargs": {"enable_thinking": False},
        }

        last_err = "unknown error"
        for attempt in range(1, self.max_retries + 1):
            start = time.monotonic()
            try:
                resp = requests.post(
                    url,
                    headers=self._headers(),
                    json=payload,
                    timeout=req_timeout,
                )
            except requests.RequestException as exc:
                last_err = self.redact(str(exc))
                if attempt < self.max_retries:
                    delay = DEFAULT_RETRY_BACKOFFS[min(attempt - 1, len(DEFAULT_RETRY_BACKOFFS) - 1)]
                    print(
                        f"[llm_client] Attempt {attempt}/{self.max_retries} failed "
                        f"({last_err}); retrying in {delay}s...",
                        file=sys.stderr,
                    )
                    time.sleep(delay)
                    continue
                raise LLMClientError(
                    f"LLM request failed after {self.max_retries} attempt(s): {last_err}"
                ) from None

            elapsed = round(time.monotonic() - start, 2)
            if resp.status_code == 200:
                try:
                    body = resp.json()
                    choice = (body.get("choices") or [{}])[0]
                    message = choice.get("message") or {}
                    content = str(message.get("content") or "")
                    finish_reason = str(choice.get("finish_reason") or "")
                    usage = body.get("usage") or {}
                except Exception as exc:
                    raise LLMClientError(
                        f"Malformed JSON from LLM API: {self.redact(str(exc))}"
                    ) from None

                return LLMResponse(
                    content=self.redact(content),
                    model=str(body.get("model") or self.config.model),
                    elapsed_seconds=elapsed,
                    attempts=attempt,
                    usage=self.redact_data(usage),
                    finish_reason=finish_reason,
                )

            snippet = self.redact(resp.text[:300])
            last_err = f"HTTP {resp.status_code}: {snippet}"
            retryable = resp.status_code in (408, 429, 500, 502, 503, 504)
            if retryable and attempt < self.max_retries:
                delay = DEFAULT_RETRY_BACKOFFS[min(attempt - 1, len(DEFAULT_RETRY_BACKOFFS) - 1)]
                print(
                    f"[llm_client] Attempt {attempt}/{self.max_retries} got HTTP {resp.status_code}; "
                    f"retrying in {delay}s...",
                    file=sys.stderr,
                )
                time.sleep(delay)
                continue

            raise LLMClientError(
                f"LLM API error on attempt {attempt}/{self.max_retries}: {last_err}"
            )

        raise LLMClientError(f"LLM API failed: {last_err}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Redacted local LLM client diagnostics.")
    parser.add_argument("--env", default=None, help="Optional explicit path to .env file.")
    parser.add_argument("--health", action="store_true", help="Verify GET /v1/models.")
    args = parser.parse_args()

    try:
        client = LLMClient(env_path=args.env)
        if args.health:
            info = client.check_health()
            print(
                f"LLM health: status={info['status']} model={info['configured_model']} "
                f"available={info['available_models']} elapsed={info['elapsed_seconds']}s"
            )
            return 0
        print(f"LLM config loaded: model={client.config.model} (endpoint/key redacted)")
        return 0
    except LLMClientError as exc:
        print(f"[llm_client] ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
