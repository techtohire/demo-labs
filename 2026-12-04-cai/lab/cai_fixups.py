"""Compat fixups for CAI's frozen 0.5.10 package (all disclosed on screen + Muse brief);
agent prompts, tools and reasoning are untouched:

 1. mcp/pydantic skew: the pinned `mcp` imports `eval_type_backport` from pydantic
    internals, renamed to `eval_type_lenient` in newer pydantic (identical signature).
    Without it CAI silently swallows the ImportError and EVERY tool call dies with
    'cannot import name MCPServer'.

 2. cai.util.fix_message_list: on multi-turn tool use, CAI's OpenAIChatCompletionsModel
    both keeps its own message_history AND is handed the Runner's full input list, so by
    turn ~4 the conversation is DOUBLED (duplicate tool results, a merged multi-tool_call
    assistant, a repeated user turn). CAI's own normalizer then (a) spins forever in a
    non-terminating reorder loop, or (b) emits a sequence OpenAI rejects
    ("tool must follow a matching assistant / every tool_call needs a response").
    We replace it with a strict canonicalizer: dedup by tool_call_id and by (role,content),
    then emit each assistant-with-tool_calls immediately followed by its tool result(s),
    exactly once, in first-occurrence order -> always a valid OpenAI sequence.
"""
import pydantic._internal._typing_extra as _te
if not hasattr(_te, "eval_type_backport"):
    _te.eval_type_backport = _te.eval_type_lenient

import cai.util as _u

def _canonical_fix_message_list(messages):
    norm = []
    for m in messages:
        m = dict(m)
        if m.get("role") == "tool" and m.get("tool_call_id"):
            m["tool_call_id"] = str(m["tool_call_id"])[:40]
        if m.get("role") == "assistant" and m.get("tool_calls"):
            m["tool_calls"] = [{**tc, "id": str(tc.get("id") or "")[:40]} for tc in m["tool_calls"]]
        norm.append(m)

    first_result = {}
    for m in norm:
        if m.get("role") == "tool" and m.get("tool_call_id") and m["tool_call_id"] not in first_result:
            r = dict(m)
            if r.get("content") in (None, ""):
                r["content"] = f"Tool response for {r['tool_call_id']}"
            first_result[m["tool_call_id"]] = r

    out, emitted, seen_plain = [], set(), set()
    for m in norm:
        role = m.get("role")
        if role == "tool":
            continue
        if role == "assistant" and m.get("tool_calls"):
            kept = [tc for tc in m["tool_calls"]
                    if tc.get("id") and tc["id"] in first_result and tc["id"] not in emitted]
            if not kept:
                if m.get("content"):
                    key = ("assistant", str(m.get("content")))
                    if key not in seen_plain:
                        seen_plain.add(key)
                        out.append({"role": "assistant", "content": m["content"]})
                continue
            out.append({"role": "assistant", "content": m.get("content"), "tool_calls": kept})
            for tc in kept:
                out.append(first_result[tc["id"]])
                emitted.add(tc["id"])
        else:
            if m.get("content") in (None, ""):
                continue
            key = (role, str(m.get("content")))
            if key in seen_plain:
                continue
            seen_plain.add(key)
            out.append(m)
    return out

_u.fix_message_list = _canonical_fix_message_list
