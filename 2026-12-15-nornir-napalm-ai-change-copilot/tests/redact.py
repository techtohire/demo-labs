#!/usr/bin/env python3
"""Secret and environment redaction utility for live lab test outputs.

Never prints or logs secret values. Loads sensitive literals from .env and
gns3_server.conf in memory only, redacts them from text/files, and audits
output directories to verify zero leakage.
"""

from __future__ import annotations

import argparse
import configparser
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse


# Static forbidden patterns (case-insensitive where noted)
FORBIDDEN_REGEXES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "bearer_token",
        re.compile(r"(Authorization\s*:\s*Bearer\s+)(?!<REDACTED_)[^\s\"')]+", re.IGNORECASE),
        r"\1<REDACTED_TOKEN>",
    ),
    (
        "tunnel_url",
        re.compile(
            r"https?://[a-zA-Z0-9._-]+\.(?:trycloudflare\.com|ngrok-free\.app|ngrok\.io|loca\.lt|gradio\.live|lhr\.life|serveo\.net|pinggy\.link)(?::\d+)?(?:/[^\s\"']*)?",
            re.IGNORECASE,
        ),
        "<REDACTED_LLM_BASE_URL>",
    ),
    (
        "hyperv_guest_ip",
        re.compile(r"\b172\.24\.\d{1,3}\.\d{1,3}\b"),
        "<REDACTED_VM_IP>",
    ),
    (
        "windows_drive_path",
        re.compile(r"\b[A-Za-z]:\\[^\s\"'`<>|]+"),
        "<REDACTED_WIN_PATH>",
    ),
    (
        "host_vm_name",
        re.compile(r"\b" + "demo-base-" + "u2404-gns3" + r"\b", re.IGNORECASE),
        "<REDACTED_VM_NAME>",
    ),
    (
        "windows_hostnames",
        re.compile(
            r"\b(?:" + "my" + "dell[12]|" + "ai" + "desktop" + r")\b",
            re.IGNORECASE,
        ),
        "<REDACTED_HOST>",
    ),
]


def _load_env_secrets(env_path: Path) -> list[tuple[str, str]]:
    """Return list of (literal_secret, placeholder) from .env without logging."""
    secrets: list[tuple[str, str]] = []
    if not env_path.is_file():
        return secrets
    try:
        raw_lines = env_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return secrets

    for line in raw_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if not val or val.startswith("REPLACE-WITH"):
            continue
        if key == "LLM_API_KEY":
            secrets.append((val, "<REDACTED_LLM_API_KEY>"))
        elif key == "LLM_BASE_URL":
            secrets.append((val.rstrip("/"), "<REDACTED_LLM_BASE_URL>"))
            parsed = urlparse(val)
            if parsed.netloc:
                secrets.append((parsed.netloc, "<REDACTED_LLM_HOST>"))
            if parsed.hostname and parsed.hostname != parsed.netloc:
                secrets.append((parsed.hostname, "<REDACTED_LLM_HOST>"))
    return secrets


def _load_gns3_secrets(conf_path: Path) -> list[tuple[str, str]]:
    """Return GNS3 server password literal from gns3_server.conf without logging."""
    secrets: list[tuple[str, str]] = []
    if not conf_path.is_file():
        return secrets
    cfg = configparser.ConfigParser()
    try:
        cfg.read(conf_path, encoding="utf-8")
    except Exception:
        return secrets
    if cfg.has_option("Server", "password"):
        pw = cfg.get("Server", "password").strip()
        if pw and len(pw) >= 4:
            secrets.append((pw, "<REDACTED_GNS3_PASS>"))
    return secrets


class Redactor:
    def __init__(
        self,
        env_file: Path | None = None,
        gns3_conf: Path | None = None,
        extra_literals: list[tuple[str, str]] | None = None,
    ) -> None:
        self.literals: list[tuple[str, str]] = []

        env_candidates = []
        if env_file is not None:
            env_candidates.append(env_file)
        if os.environ.get("COPILOT_ENV_FILE"):
            env_candidates.append(Path(os.environ["COPILOT_ENV_FILE"]))
        env_candidates.append(Path.home() / "copilot-lab" / ".env")

        seen_env: set[Path] = set()
        for p in env_candidates:
            rp = p.expanduser()
            if rp not in seen_env:
                seen_env.add(rp)
                self.literals.extend(_load_env_secrets(rp))

        for var_name, placeholder in (
            ("LLM_API_KEY", "<REDACTED_LLM_API_KEY>"),
            ("LLM_BASE_URL", "<REDACTED_LLM_BASE_URL>"),
        ):
            val = os.environ.get(var_name, "").strip()
            if val and not val.startswith("REPLACE-WITH"):
                self.literals.append((val.rstrip("/"), placeholder))
                if var_name == "LLM_BASE_URL":
                    parsed = urlparse(val)
                    if parsed.hostname:
                        self.literals.append((parsed.hostname, "<REDACTED_LLM_HOST>"))

        gns3_candidates = []
        if gns3_conf is not None:
            gns3_candidates.append(gns3_conf)
        gns3_candidates.append(Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf")
        for p in gns3_candidates:
            self.literals.extend(_load_gns3_secrets(p.expanduser()))

        if extra_literals:
            self.literals.extend(extra_literals)

        # Longest first so full URLs are replaced before hostnames
        dedup: dict[str, str] = {}
        for secret, placeholder in self.literals:
            if secret and secret not in dedup:
                dedup[secret] = placeholder
        self.literals = sorted(dedup.items(), key=lambda kv: len(kv[0]), reverse=True)

    def scrub(self, text: str) -> str:
        out = text
        for secret, placeholder in self.literals:
            if secret in out:
                out = out.replace(secret, placeholder)
        for _name, pattern, repl in FORBIDDEN_REGEXES:
            out = pattern.sub(repl, out)
        return out

    def find_leaks(self, text: str) -> list[str]:
        """Return list of rule/secret names detected in text (never the secret value)."""
        hits: list[str] = []
        for idx, (secret, placeholder) in enumerate(self.literals):
            if secret in text:
                hits.append(f"secret_literal[{idx}]:{placeholder}")
        for name, pattern, _repl in FORBIDDEN_REGEXES:
            if pattern.search(text):
                hits.append(f"regex:{name}")
        return hits


def audit_paths(paths: list[Path], redactor: Redactor) -> int:
    total_files = 0
    leaks_found = 0
    for target in paths:
        if target.is_file():
            files = [target]
        elif target.is_dir():
            files = sorted(p for p in target.rglob("*") if p.is_file())
        else:
            print(f"[AUDIT WARN] path not found: {target}", file=sys.stderr)
            continue
        for fpath in files:
            total_files += 1
            try:
                content = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                print(f"[AUDIT ERROR] cannot read {fpath}: {exc}", file=sys.stderr)
                leaks_found += 1
                continue
            hits = redactor.find_leaks(content)
            if hits:
                leaks_found += 1
                print(f"[LEAK DETECTED] {fpath}: {', '.join(hits)}")
    if leaks_found == 0:
        print(f"[AUDIT PASS] Scanned {total_files} file(s): 0 secrets or forbidden patterns found.")
        return 0
    print(f"[AUDIT FAIL] {leaks_found} file(s) had potential leaks out of {total_files} scanned.")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Redact or audit lab test outputs.")
    parser.add_argument("--env-file", type=Path, default=None, help="Path to .env file")
    parser.add_argument("--gns3-conf", type=Path, default=None, help="Path to gns3_server.conf")
    parser.add_argument(
        "--audit",
        nargs="+",
        type=Path,
        help="Audit file(s) or directory(ies) for secret/host leakage",
    )
    parser.add_argument(
        "--scrub-in-place",
        nargs="+",
        type=Path,
        help="Scrub file(s) in place",
    )
    args = parser.parse_args()

    redactor = Redactor(env_file=args.env_file, gns3_conf=args.gns3_conf)

    if args.scrub_in_place:
        for path in args.scrub_in_place:
            if path.is_file():
                original = path.read_text(encoding="utf-8", errors="replace")
                cleaned = redactor.scrub(original)
                if cleaned != original:
                    path.write_text(cleaned, encoding="utf-8", newline="\n")
        return 0

    if args.audit:
        return audit_paths(args.audit, redactor)

    # Filter stdin -> stdout
    data = sys.stdin.read()
    sys.stdout.write(redactor.scrub(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
