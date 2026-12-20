"""Optional LLM synthesis over already-retrieved evidence (OpenAI-compatible API).

The model only sees the evidence snippets, must cite [E#] for every sentence, and must
reply INSUFFICIENT when the snippets do not answer the question. Any answer that fails
these checks is discarded and the extractive answer is used instead.
"""
from __future__ import annotations

import re
import time

import httpx

from .. import config

SYSTEM = (
    "You are a forensic case assistant. Answer ONLY from the numbered evidence snippets. "
    "Every sentence must end with one or more citations like [E1]. Do not speculate about guilt. "
    "If the snippets do not answer the question, reply exactly: INSUFFICIENT. Keep it to 1-3 sentences."
)


CACHE_SECONDS = 600
_cache: dict[tuple[str, str], tuple[float, str]] = {}


def synthesize(question: str, evidence: list[dict]) -> str | None:
    snippets = "\n".join(f"[{e['ref']}] ({e['doc_title']}, line {e['line']}): {e['context']}" for e in evidence)
    key = (question, snippets)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    try:
        r = httpx.post(
            f"{config.LLM_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
            json={"model": config.LLM_MODEL, "temperature": 0,
                  "messages": [{"role": "system", "content": SYSTEM},
                               {"role": "user", "content": f"Evidence:\n{snippets}\n\nQuestion: {question}"}]},
            timeout=config.LLM_TIMEOUT,
        )
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
    if text.upper().startswith("INSUFFICIENT"):
        return None
    valid_refs = {e["ref"] for e in evidence}
    sentences = [s for s in re.split(r"(?<=[.!?\]])\s+", text) if s.strip()]
    for s in sentences:
        refs = set(re.findall(r"\[(E\d+)\]", s))
        if not refs or not refs <= valid_refs:
            return None  # uncited or hallucinated citation -> reject
    if len(_cache) >= 200:
        _cache.clear()
    _cache[key] = (time.monotonic(), text)
    return text
