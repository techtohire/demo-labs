#!/usr/bin/env python3
"""Verify that every citation in a generated Markdown brief maps to a real local corpus file.

Usage:
    python verify_citations.py --brief outputs/brief.md --corpus corpus --json outputs/citation_report.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse


DOC_EXTS = (".md", ".txt", ".pdf", ".docx", ".doc", ".csv", ".rst", ".html", ".htm")

# Markdown link: [label](target)
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

# Explicit local-looking document filename reference (e.g. ospf-assessment.md, corpus/isis-assessment.md)
FILENAME_RE = re.compile(
    r"(?<![A-Za-z0-9_@:/-])"
    r"((?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:md|txt|pdf|docx|doc|csv|rst|html|htm))"
    r"(?![A-Za-z0-9_.-])",
    re.IGNORECASE,
)

# HTTP(S) URLs (should not appear as citations in local-only mode)
URL_RE = re.compile(r"https?://[^\s\)\]>\"']+", re.IGNORECASE)

# Heading for References / Sources section
REF_HEADING_RE = re.compile(
    r"^\s{0,3}#{1,6}\s+(?:references|sources|citations|bibliography)\b.*$",
    re.IGNORECASE,
)
ANY_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+")


def list_corpus_files(corpus_dir: Path) -> dict[str, Path]:
    """Return mapping of lowercased basename -> Path for all files in corpus_dir."""
    files: dict[str, Path] = {}
    if not corpus_dir.is_dir():
        return files
    for p in sorted(corpus_dir.rglob("*")):
        if p.is_file() and not p.name.startswith("."):
            files[p.name.lower()] = p
    return files


def normalize_local_candidate(raw: str) -> tuple[str, bool]:
    """Normalize a citation target.

    Returns (candidate_basename_or_target, is_external_url).
    """
    cleaned = raw.strip().strip("<>\"'`.,;:")
    if cleaned.lower().startswith(("http://", "https://")):
        return cleaned, True
    if cleaned.lower().startswith("file://"):
        parsed = urlparse(cleaned)
        cleaned = unquote(parsed.path)
    # Strip URL fragments or query strings if any (e.g. file.md#section)
    cleaned = cleaned.split("#", 1)[0].split("?", 1)[0]
    cleaned = cleaned.replace("\\", "/")
    basename = os.path.basename(cleaned)
    return basename or cleaned, False


def extract_citations(markdown_text: str) -> list[dict[str, Any]]:
    """Extract all citation candidates from the markdown brief with line numbers."""
    findings: list[dict[str, Any]] = []
    seen_keys: set[tuple[int, str]] = set()
    lines = markdown_text.splitlines()

    in_ref_section = False

    def add_finding(line_no: int, raw: str, kind: str) -> None:
        key = (line_no, raw.strip())
        if key in seen_keys:
            return
        seen_keys.add(key)
        findings.append({"line": line_no, "raw": raw.strip(), "kind": kind})

    for idx, line in enumerate(lines, start=1):
        if REF_HEADING_RE.match(line):
            in_ref_section = True
            continue
        if in_ref_section and ANY_HEADING_RE.match(line):
            in_ref_section = False

        # Track character spans consumed by markdown links so we don't double-count
        consumed_spans: list[tuple[int, int]] = []
        for m in MD_LINK_RE.finditer(line):
            target = m.group(2).strip()
            consumed_spans.append((m.start(), m.end()))
            if target.startswith("#"):
                # Internal markdown anchor link, not a source citation
                continue
            add_finding(idx, target, "markdown_link")

        def in_consumed(pos: int) -> bool:
            return any(s <= pos < e for s, e in consumed_spans)

        # Bare URLs outside markdown links
        for m in URL_RE.finditer(line):
            if not in_consumed(m.start()):
                add_finding(idx, m.group(0), "url")

        # Filename mentions (e.g. ospf-assessment.md) outside markdown links
        for m in FILENAME_RE.finditer(line):
            if not in_consumed(m.start()):
                add_finding(idx, m.group(1), "filename")

        # Unstructured entries inside References / Sources section
        if in_ref_section:
            stripped = line.strip()
            if not stripped:
                continue
            # Bullet or numbered reference item
            ref_item = re.sub(r"^(?:[-*+]\s+|\d+[.)]\s+|\[\d+\]\s+)", "", stripped)
            if ref_item and ref_item != stripped:
                # Only add as raw reference if no link/url/filename was already captured on this line
                if not any(f["line"] == idx for f in findings):
                    add_finding(idx, ref_item, "reference_entry")

    return findings


def verify_brief(brief_path: Path, corpus_dir: Path) -> dict[str, Any]:
    """Verify all citations in brief_path against corpus_dir."""
    corpus_map = list_corpus_files(corpus_dir)
    corpus_names = sorted(p.name for p in corpus_map.values())

    text = brief_path.read_text(encoding="utf-8")
    extracted = extract_citations(text)

    matched: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []
    cited_files: set[str] = set()

    for item in extracted:
        raw = item["raw"]
        candidate, is_external = normalize_local_candidate(raw)
        if is_external:
            unmatched.append(
                {
                    **item,
                    "normalized": candidate,
                    "reason": "external_url_in_local_mode",
                }
            )
            continue

        key = candidate.lower()
        if key in corpus_map:
            real_name = corpus_map[key].name
            cited_files.add(real_name)
            matched.append(
                {
                    **item,
                    "normalized": real_name,
                    "corpus_file": real_name,
                }
            )
        else:
            # Also check if a reference_entry contains a corpus filename stem without extension
            stem_matches = [
                p.name
                for p in corpus_map.values()
                if p.stem.lower() == key or p.name.lower() in raw.lower()
            ]
            if len(stem_matches) == 1:
                real_name = stem_matches[0]
                cited_files.add(real_name)
                matched.append(
                    {
                        **item,
                        "normalized": real_name,
                        "corpus_file": real_name,
                    }
                )
            else:
                unmatched.append(
                    {
                        **item,
                        "normalized": candidate,
                        "reason": "not_found_in_corpus",
                    }
                )

    uncited_files = sorted(set(corpus_names) - cited_files)
    passed = len(matched) > 0 and len(unmatched) == 0

    return {
        "brief": brief_path.name,
        "corpus_file_count": len(corpus_names),
        "corpus_files": corpus_names,
        "total_citations": len(extracted),
        "matched_count": len(matched),
        "unmatched_count": len(unmatched),
        "unique_cited_files": sorted(cited_files),
        "uncited_corpus_files": uncited_files,
        "matched": matched,
        "unmatched": unmatched,
        "passed": passed,
    }


def print_summary(report: dict[str, Any]) -> None:
    """Print a clean, operator-friendly summary table."""
    print("=== Citation Verification Summary ===")
    print(f"Brief:            {report['brief']}")
    print(f"Corpus files:     {report['corpus_file_count']}")
    print(f"Total citations:  {report['total_citations']}")
    print(f"Matched (valid):  {report['matched_count']}")
    print(f"Unmatched (fail): {report['unmatched_count']}")
    print(
        f"Cited sources:    {len(report['unique_cited_files'])}/{report['corpus_file_count']} "
        f"({', '.join(report['unique_cited_files']) or 'none'})"
    )
    if report["uncited_corpus_files"]:
        print(f"Uncited corpus:   {', '.join(report['uncited_corpus_files'])}")

    if report["unmatched"]:
        print("\nUnmatched / Hallucinated Citations:")
        for u in report["unmatched"]:
            print(f"  - line {u['line']}: {u['raw']}  [{u['reason']}]")

    status = "PASS" if report["passed"] else "FAIL"
    print(f"\nResult: {status}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify that every citation in a Markdown brief maps to a real local corpus file."
    )
    parser.add_argument("--brief", required=True, type=Path, help="Path to generated Markdown brief")
    parser.add_argument("--corpus", default=Path("corpus"), type=Path, help="Path to local corpus directory")
    parser.add_argument("--json", dest="json_out", type=Path, help="Optional path to write JSON report")
    args = parser.parse_args(argv)

    if not args.brief.is_file():
        print(f"ERROR: brief file not found: {args.brief}", file=sys.stderr)
        return 2
    if not args.corpus.is_dir():
        print(f"ERROR: corpus directory not found: {args.corpus}", file=sys.stderr)
        return 2

    report = verify_brief(args.brief, args.corpus)
    print_summary(report)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote JSON report: {args.json_out}")

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
