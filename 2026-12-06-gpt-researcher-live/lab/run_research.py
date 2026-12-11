#!/usr/bin/env python3
"""Run GPT Researcher in strict local-only mode with Ollama (qwen3:8b + nomic-embed-text).

No cloud API keys and no outbound web search are used.
Every LLM and embedding call is timed and recorded to a JSON file alongside the cited brief.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any


DEFAULT_QUERY = (
    "Using only the local Northbridge Campus Network documents, write a concise "
    "network-engineering decision brief comparing OSPF and IS-IS for the Northbridge "
    "Campus Network and recommending which IGP to adopt. Cite the exact local source "
    "filenames (for example campus-topology.txt, ospf-assessment.txt, "
    "isis-assessment.txt, ops-and-sla-requirements.txt, hardware-and-licensing.txt) "
    "for every key metric and hardware or licensing fact, and end with a References "
    "section listing only the local filenames used."
)


def configure_local_env(corpus_dir: Path, llm_model: str, embed_model: str) -> None:
    """Set GPT Researcher environment variables for strict local-only Ollama execution."""
    defaults = {
        "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
        "FAST_LLM": f"ollama:{llm_model}",
        "SMART_LLM": f"ollama:{llm_model}",
        "STRATEGIC_LLM": f"ollama:{llm_model}",
        "EMBEDDING": f"ollama:{embed_model}",
        "REPORT_SOURCE": "local",
        "DOC_PATH": str(corpus_dir),
        "RETRIEVER": "duckduckgo",  # Replaced with NoOpRetriever at runtime (0 web calls)
        "LLM_KWARGS": json.dumps({"reasoning": False}),
        "MAX_ITERATIONS": "2",
        "MAX_SUBTOPICS": "2",
        "TOTAL_WORDS": "350",
        "FAST_TOKEN_LIMIT": "1500",
        "SMART_TOKEN_LIMIT": "2000",
        "STRATEGIC_TOKEN_LIMIT": "1500",
        "SUMMARY_TOKEN_LIMIT": "400",
        "CURATE_SOURCES": "false",
        "TEMPERATURE": "0.2",
    }
    for k, v in defaults.items():
        os.environ.setdefault(k, v)
    # Always force DOC_PATH and REPORT_SOURCE to match CLI arguments
    os.environ["DOC_PATH"] = str(corpus_dir)
    os.environ["REPORT_SOURCE"] = "local"


def instrument_ollama_calls(call_log: list[dict[str, Any]]) -> None:
    """Wrap ChatOllama and OllamaEmbeddings methods to time every model call."""
    from langchain_ollama import ChatOllama, OllamaEmbeddings

    def _record(entry: dict[str, Any]) -> None:
        entry["call_index"] = len(call_log) + 1
        call_log.append(entry)
        kind = entry["kind"]
        elapsed = entry["elapsed_seconds"]
        extra = ""
        if kind == "llm":
            extra = (
                f" chars_out={entry.get('response_chars', 0)}"
                f" think_tags={entry.get('had_think_tags', False)}"
            )
        else:
            extra = f" texts={entry.get('num_texts', 1)}"
        print(
            f"[timing] #{entry['call_index']} {kind} ({entry['method']}) "
            f"model={entry['model']} elapsed={elapsed:.2f}s{extra}",
            flush=True,
        )

    def _extract_result_text(result: Any) -> str:
        try:
            parts: list[str] = []
            for gen in getattr(result, "generations", []):
                msg = getattr(gen, "message", None)
                content = getattr(msg, "content", None) if msg is not None else getattr(gen, "text", "")
                if isinstance(content, str):
                    parts.append(content)
            return "\n".join(parts)
        except Exception:
            return ""

    orig_agenerate = ChatOllama._agenerate
    orig_generate = ChatOllama._generate
    orig_astream = ChatOllama._astream

    async def timed_agenerate(self: Any, messages: Any, *args: Any, **kwargs: Any) -> Any:
        t0 = time.perf_counter()
        result = await orig_agenerate(self, messages, *args, **kwargs)
        elapsed = time.perf_counter() - t0
        text = _extract_result_text(result)
        _record(
            {
                "kind": "llm",
                "method": "_agenerate",
                "model": getattr(self, "model", "unknown"),
                "elapsed_seconds": round(elapsed, 3),
                "prompt_messages": len(messages) if messages is not None else 0,
                "response_chars": len(text),
                "had_think_tags": "<think>" in text.lower(),
            }
        )
        return result

    def timed_generate(self: Any, messages: Any, *args: Any, **kwargs: Any) -> Any:
        t0 = time.perf_counter()
        result = orig_generate(self, messages, *args, **kwargs)
        elapsed = time.perf_counter() - t0
        text = _extract_result_text(result)
        _record(
            {
                "kind": "llm",
                "method": "_generate",
                "model": getattr(self, "model", "unknown"),
                "elapsed_seconds": round(elapsed, 3),
                "prompt_messages": len(messages) if messages is not None else 0,
                "response_chars": len(text),
                "had_think_tags": "<think>" in text.lower(),
            }
        )
        return result

    async def timed_astream(self: Any, messages: Any, *args: Any, **kwargs: Any) -> Any:
        t0 = time.perf_counter()
        chunks: list[str] = []
        async for chunk in orig_astream(self, messages, *args, **kwargs):
            msg = getattr(chunk, "message", None)
            content = getattr(msg, "content", "") if msg is not None else ""
            if isinstance(content, str):
                chunks.append(content)
            yield chunk
        elapsed = time.perf_counter() - t0
        text = "".join(chunks)
        _record(
            {
                "kind": "llm",
                "method": "_astream",
                "model": getattr(self, "model", "unknown"),
                "elapsed_seconds": round(elapsed, 3),
                "prompt_messages": len(messages) if messages is not None else 0,
                "response_chars": len(text),
                "had_think_tags": "<think>" in text.lower(),
            }
        )

    ChatOllama._agenerate = timed_agenerate  # type: ignore[method-assign]
    ChatOllama._generate = timed_generate  # type: ignore[method-assign]
    ChatOllama._astream = timed_astream  # type: ignore[method-assign]

    orig_embed_docs = OllamaEmbeddings.embed_documents
    orig_embed_query = OllamaEmbeddings.embed_query

    def timed_embed_docs(self: Any, texts: list[str]) -> list[list[float]]:
        t0 = time.perf_counter()
        res = orig_embed_docs(self, texts)
        elapsed = time.perf_counter() - t0
        _record(
            {
                "kind": "embedding",
                "method": "embed_documents",
                "model": getattr(self, "model", "unknown"),
                "elapsed_seconds": round(elapsed, 3),
                "num_texts": len(texts),
            }
        )
        return res

    def timed_embed_query(self: Any, text: str) -> list[float]:
        t0 = time.perf_counter()
        res = orig_embed_query(self, text)
        elapsed = time.perf_counter() - t0
        _record(
            {
                "kind": "embedding",
                "method": "embed_query",
                "model": getattr(self, "model", "unknown"),
                "elapsed_seconds": round(elapsed, 3),
                "num_texts": 1,
            }
        )
        return res

    OllamaEmbeddings.embed_documents = timed_embed_docs  # type: ignore[method-assign]
    OllamaEmbeddings.embed_query = timed_embed_query  # type: ignore[method-assign]


async def run_local_research(
    query: str,
    corpus_dir: Path,
    out_brief: Path,
    out_timings: Path,
    llm_model: str,
    embed_model: str,
) -> dict[str, Any]:
    configure_local_env(corpus_dir, llm_model, embed_model)

    call_log: list[dict[str, Any]] = []
    instrument_ollama_calls(call_log)

    from gpt_researcher import GPTResearcher

    noop_calls: list[str] = []

    class NoOpRetriever:
        """Guarantees zero outbound web searches even during plan_research()."""

        def __init__(self, query: str, query_domains: Any = None, **kwargs: Any) -> None:
            self.query = query
            self.query_domains = query_domains

        def search(self, max_results: int = 5) -> list[dict[str, Any]]:
            noop_calls.append(self.query)
            return []

    t_total_start = time.perf_counter()

    researcher = GPTResearcher(
        query=query,
        report_type="research_report",
        report_source="local",
        verbose=True,
    )
    researcher.retrievers = [NoOpRetriever]

    print(f"[local-research] Corpus directory: {corpus_dir.name}", flush=True)
    print(f"[local-research] LLM: ollama:{llm_model} (reasoning=False)", flush=True)
    print(f"[local-research] Embeddings: ollama:{embed_model}", flush=True)
    print("[local-research] Web search: DISABLED (NoOpRetriever)", flush=True)

    t_research_start = time.perf_counter()
    await researcher.conduct_research()
    research_seconds = time.perf_counter() - t_research_start

    t_write_start = time.perf_counter()
    report = await researcher.write_report()
    write_seconds = time.perf_counter() - t_write_start

    total_seconds = time.perf_counter() - t_total_start

    out_brief.parent.mkdir(parents=True, exist_ok=True)
    out_brief.write_text(report.strip() + "\n", encoding="utf-8")

    llm_calls = [c for c in call_log if c["kind"] == "llm"]
    embed_calls = [c for c in call_log if c["kind"] == "embedding"]

    timings: dict[str, Any] = {
        "mode": "local_only",
        "ollama_base_url": os.environ["OLLAMA_BASE_URL"],
        "llm_model": llm_model,
        "embedding_model": embed_model,
        "reasoning_disabled": True,
        "web_searches_executed": 0,
        "noop_retriever_intercepts": len(noop_calls),
        "corpus_files": sorted(p.name for p in corpus_dir.iterdir() if p.is_file()),
        "phases": {
            "conduct_research_seconds": round(research_seconds, 3),
            "write_report_seconds": round(write_seconds, 3),
            "total_seconds": round(total_seconds, 3),
        },
        "summary": {
            "llm_call_count": len(llm_calls),
            "llm_total_seconds": round(sum(c["elapsed_seconds"] for c in llm_calls), 3),
            "embedding_call_count": len(embed_calls),
            "embedding_total_seconds": round(sum(c["elapsed_seconds"] for c in embed_calls), 3),
            "think_tags_detected": sum(1 for c in llm_calls if c.get("had_think_tags")),
            "brief_chars": len(report),
            "brief_words": len(report.split()),
        },
        "calls": call_log,
    }

    out_timings.parent.mkdir(parents=True, exist_ok=True)
    out_timings.write_text(json.dumps(timings, indent=2) + "\n", encoding="utf-8")

    print("\n=== Research Run Complete ===", flush=True)
    print(f"Total elapsed:       {timings['phases']['total_seconds']}s", flush=True)
    print(f"  conduct_research:  {timings['phases']['conduct_research_seconds']}s", flush=True)
    print(f"  write_report:      {timings['phases']['write_report_seconds']}s", flush=True)
    print(
        f"Model calls:         {timings['summary']['llm_call_count']} LLM "
        f"({timings['summary']['llm_total_seconds']}s), "
        f"{timings['summary']['embedding_call_count']} embedding "
        f"({timings['summary']['embedding_total_seconds']}s)",
        flush=True,
    )
    print(f"Web searches:        0 (intercepted {len(noop_calls)} planner calls)", flush=True)
    print(f"Think tags seen:     {timings['summary']['think_tags_detected']}", flush=True)
    print(f"Brief written:       {out_brief} ({timings['summary']['brief_words']} words)", flush=True)
    print(f"Timings written:     {out_timings}", flush=True)
    return timings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run GPT Researcher locally against a document corpus using Ollama."
    )
    parser.add_argument("--corpus", default="corpus", type=Path, help="Local document corpus directory")
    parser.add_argument("--out-brief", default="outputs/brief.md", type=Path, help="Output Markdown brief path")
    parser.add_argument("--out-timings", default="outputs/timings.json", type=Path, help="Output timing JSON path")
    parser.add_argument("--llm-model", default="qwen3:8b", help="Local Ollama chat model")
    parser.add_argument("--embed-model", default="nomic-embed-text", help="Local Ollama embedding model")
    parser.add_argument("--query", default=DEFAULT_QUERY, help="Research query")
    args = parser.parse_args(argv)

    corpus_dir = args.corpus.resolve()
    if not corpus_dir.is_dir():
        print(f"ERROR: corpus directory not found: {corpus_dir}", file=sys.stderr)
        return 2

    asyncio.run(
        run_local_research(
            query=args.query,
            corpus_dir=corpus_dir,
            out_brief=args.out_brief,
            out_timings=args.out_timings,
            llm_model=args.llm_model,
            embed_model=args.embed_model,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
