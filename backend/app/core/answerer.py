"""Grounded answering with citations, confidence, corroboration and abstention.

Pipeline: hybrid retrieval -> sentence-level evidence scoring -> diversity selection
(prefer independent documents) -> grounding check (are the question's key terms covered?)
-> confidence score -> answer (extractive, or LLM-synthesised from the same evidence).
If the evidence does not cover the question, the system ABSTAINS instead of guessing.
"""
from __future__ import annotations

import re

from .. import config
from .text import expand, key_terms, split_sentences, stem, tokenize
from .timeparse import time_tokens


def _humanise(s: str) -> str:
    """'call_time: X | caller: Y' -> 'Call time X · Caller Y' for readable answers."""
    if " | " not in s:
        return s
    parts = []
    for p in s.split(" | "):
        k, _, v = p.partition(": ")
        parts.append(f"{k.replace('_', ' ').capitalize()} {v}" if v else p)
    return " · ".join(parts)


def _cover(terms: list[str], text_tokens: set[str]) -> tuple[list[str], list[str]]:
    hit, miss = [], []
    for t in terms:
        (hit if any(x in text_tokens for x in expand(t)) else miss).append(t)
    return hit, miss


INTENTS = [
    ("COUNT", re.compile(r"\bhow (many|much)\b|\bnumber of\b|\bamount\b", re.I)),
    ("TIME", re.compile(r"\bwhen\b|\bwhat time\b|\bat what\b", re.I)),
    ("PERSON", re.compile(r"\bwho\b|\bwhose\b|\bbelong", re.I)),
    ("PLACE", re.compile(r"\bwhere\b", re.I)),
]
INTENT_TYPES = {"PERSON": {"PERSON", "ORG"}, "PLACE": {"LOCATION", "TOWER"}}
_NUMERIC = re.compile(r"(?<![-\w])\d+(?![-\w])|\b(one|two|three|four|five|six)\b|Rs\.?\s?\d", re.I)
_TIME_IN = re.compile(r"\d{1,2}:\d{2}|\b\d{1,2}\s*[ap]m\b", re.I)
_NEG = re.compile(r"\b(not|never|no|nothing)\b", re.I)


def detect_intents(q: str) -> set[str]:
    return {name for name, pat in INTENTS if pat.search(q)}


class Answerer:
    def __init__(self, engine):
        self.e = engine

    def _answer_type_bonus(self, sent: str, intents: set[str], mentions) -> float:
        """Reward sentences that contain the *kind* of thing the question asks for."""
        b = 0.0
        types = {m.etype for m in mentions if m.start >= 0}
        if "COUNT" in intents and _NUMERIC.search(sent):
            b += 0.18
        if "TIME" in intents and _TIME_IN.search(sent):
            b += 0.15
        for it in ("PERSON", "PLACE"):
            if it in intents and types & INTENT_TYPES[it]:
                b += 0.12
        b += 0.03 * min(len({m.name for m in mentions}), 3)  # specific facts > vague remarks
        if len(sent.split()) < 7:
            b -= 0.12
        if _NEG.search(sent):
            b -= 0.10
        return b

    def _score_sentence(self, sent: str, q_terms: list[str], q_times: set[str]) -> float:
        toks = set(tokenize(sent)) | set(time_tokens(sent))
        if not q_terms and not q_times:
            return 0.0
        num, den = 0.0, 0.0
        for t in q_terms:
            w = max(self.e.retriever.idf_of(t), 0.5)
            den += w
            if t in toks:
                num += w
            elif any(x in toks for x in expand(t)[1:]):
                num += 0.8 * w
        for t in q_times:
            den += 3.5
            if t in toks:
                num += 3.5
            elif t.startswith("t") and ("h" + t[1:3]) in toks:
                num += 1.0
        return num / den if den else 0.0

    def ask(self, question: str, use_llm: bool = True) -> dict:
        q_terms = key_terms(question)
        q_times = {t for t in time_tokens(question) if t.startswith("t")}
        intents = detect_intents(question)
        hits = self.e.retriever.search(question, k=config.TOP_K_CHUNKS)

        candidates = []
        for rank, h in enumerate(hits):
            ch = self.e.chunk_by_id[h["chunk_id"]]
            for s in split_sentences(ch.text) or [ch.text]:
                ss = self._score_sentence(s, q_terms, q_times)
                ments = self.e.extractor.extract(s)
                score = 0.6 * ss + 0.3 * h["bm25_norm"] + self._answer_type_bonus(s, intents, ments)
                if q_times and q_times & set(time_tokens(s)):
                    score += 0.25  # exact clock-time match is very strong evidence
                candidates.append({"chunk": ch, "sentence": s, "score": score, "sent_score": ss, "rank": rank})
        candidates.sort(key=lambda c: -c["score"])

        # Diversity: one sentence per chunk, prefer new documents (independent corroboration).
        chosen, used_chunks, used_docs = [], set(), set()
        for c in candidates:
            if c["chunk"].chunk_id in used_chunks or c["score"] < 0.08:
                continue
            bonus = 0.0 if c["chunk"].doc_id in used_docs else 0.05
            if chosen and c["score"] + bonus < 0.45 * chosen[0]["score"]:
                break
            chosen.append(c)
            used_chunks.add(c["chunk"].chunk_id)
            used_docs.add(c["chunk"].doc_id)
            if len(chosen) >= config.MAX_EVIDENCE:
                break

        ev_tokens = set()
        for c in chosen:
            ev_tokens |= set(tokenize(c["sentence"])) | set(time_tokens(c["sentence"]))
        hit, missing = _cover(q_terms, ev_tokens)
        coverage = len(hit) / len(q_terms) if q_terms else (1.0 if chosen else 0.0)
        # The rarest key term is the question's focus; it must be present.
        focus = max(q_terms, key=lambda t: self.e.retriever.idf_of(t), default=None)
        focus_missing = focus in missing if focus else False
        top = chosen[0]["score"] if chosen else 0.0

        abstain = (not chosen or top < config.ABSTAIN_MIN_SCORE or coverage < config.ABSTAIN_COVERAGE
                   or (focus_missing and self.e.retriever.idf_of(focus) == 0.0))
        evidence = [self._evidence(i, c) for i, c in enumerate(chosen, start=1)]
        docs_cited = sorted({e["doc_id"] for e in evidence})
        conflicts = self._conflicts_for({e["chunk_id"] for e in evidence})

        if abstain:
            shown = [next((w for w in re.findall(r"[A-Za-z0-9:+-]+", question) if stem(w.lower()) == t), t) for t in missing]
            reason = (f"No record in the case files mentions: {', '.join(shown)}." if missing
                      else "The retrieved records are too weakly related to answer reliably.")
            result = {
                "status": "abstained", "answer": "Insufficient evidence to answer this question.",
                "reason": reason, "confidence": 0, "confidence_label": "None",
                "evidence": evidence[:2], "related_note": "Closest records shown for context only." if evidence else "",
            }
        else:
            corroboration = len(docs_cited)
            conf = 100 * (0.45 * min(top / 0.9, 1) + 0.35 * coverage + 0.20 * min(corroboration / 3, 1))
            if conflicts:
                conf *= 0.8
            conf = int(round(min(conf, 97)))
            label = "High" if conf >= 70 else "Medium" if conf >= 45 else "Low"
            answer, mode = self._extractive(evidence), "extractive"
            if use_llm and config.LLM_API_KEY:
                from .llm import synthesize
                llm_answer = synthesize(question, evidence)
                if llm_answer:
                    answer, mode = llm_answer, "llm"
            result = {"status": "answered", "answer": answer, "mode": mode, "confidence": conf,
                      "confidence_label": label, "evidence": evidence}
        # Show the user's own words in the grounding check, not internal stems.
        surface = {}
        for w in re.findall(r"[A-Za-z0-9:+-]+", question):
            surface.setdefault(stem(w.lower()), w)
        hit = [surface.get(t, t) for t in hit]
        missing = [surface.get(t, t) for t in missing]
        result.update({
            "question": question, "intents": sorted(intents), "key_terms": q_terms, "matched_terms": hit, "missing_terms": missing,
            "coverage": round(coverage, 2), "corroborating_docs": docs_cited, "conflicts": conflicts,
            "follow_ups": self._follow_ups(question, evidence),
        })
        return result

    def _evidence(self, i: int, c: dict) -> dict:
        ch = c["chunk"]
        doc = self.e.doc_by_id[ch.doc_id]
        return {"ref": f"E{i}", "doc_id": doc.doc_id, "doc_title": doc.title, "doc_kind": doc.kind,
                "chunk_id": ch.chunk_id, "line": ch.start_line, "end_line": ch.end_line,
                "sentence": _humanise(c["sentence"] if len(c["sentence"]) >= 45 else ch.text), "context": ch.text, "score": round(c["score"], 3),
                "citation": f"{doc.doc_id}:L{ch.start_line}"}

    @staticmethod
    def _extractive(evidence: list[dict]) -> str:
        lead = evidence[0]
        parts = [f"{lead['sentence']} [{lead['ref']}]"]
        for e in evidence[1:3]:
            parts.append(f"{e['sentence']} [{e['ref']}]")
        return " ".join(parts)

    def _conflicts_for(self, chunk_ids: set[str]) -> list[dict]:
        out = []
        for c in self.e.contradictions:
            if c["a"]["chunk_id"] in chunk_ids or c["b"]["chunk_id"] in chunk_ids:
                out.append({"id": c["id"], "type": c["type"], "title": c["title"], "explanation": c["explanation"]})
        return out[:3]

    def _follow_ups(self, question: str, evidence: list[dict]) -> list[str]:
        ql = question.lower()
        ents = []
        for e in evidence:
            for m in self.e.mentions.get(e["chunk_id"], []):
                if m.etype in ("PERSON", "VEHICLE", "ORG", "PHONE") and m.name.split()[0].lower() not in ql \
                        and m.name not in ents:
                    ents.append(m.name)
        out = []
        for name in ents[:3]:
            if name.startswith("+91"):
                out.append(f"Who does the phone number {name} belong to?")
            elif re.match(r"[A-Z]{2}-\d{2}", name):
                out.append(f"Who owns vehicle {name}?")
            else:
                out.append(f"What do the records say about {name}?")
        return out
