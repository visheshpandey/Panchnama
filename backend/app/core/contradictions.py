"""Contradiction Hunter: flags places where sources disagree.

Rules (each produces a side-by-side pair with exact citations):
  1. ALIBI      - a person's stated whereabouts vs records placing them elsewhere (calls, badges, chats)
  2. DENIAL     - 'I have not spoken to X' vs call records / chats between them
  3. VEHICLE    - different vehicle type or colour reported at the same place
  4. HEADCOUNT  - different number of people seen at the same place
  5. QUANTITY   - different number of stolen items
  6. POLARITY   - one source asserts an action, another negates it (returned vs never returned)

A flag is a lead for an investigator to review, never proof of wrongdoing.
"""
from __future__ import annotations

import itertools
import re
from datetime import datetime, timedelta

from .text import stem, tokenize

VEHICLE_TYPES = {"sedan": "sedan", "van": "van", "truck": "truck", "bike": "bike", "motorcycle": "bike", "suv": "suv"}
COLOURS = {"blue", "white", "black", "red", "silver", "grey", "gray", "green", "yellow"}
NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "a": 1, "single": 1}
NUM_RE = r"(\d+|one|two|three|four|five|six)"
PEOPLE_RE = re.compile(r"\b" + NUM_RE + r"\s+(?:\w+\s+)?(man|men|person|persons|people|individuals?)\b", re.I)
ITEMS_RE = re.compile(r"\b" + NUM_RE + r"\s+(?:prototype\s+)?(?:storage\s+)?drives?\b|\ball\s+(two|three|four|five|six)\b", re.I)
NEG_RE = re.compile(r"\b(not|never|no|didn't|did not|haven't|have not|nothing)\b", re.I)
ACTION_TERMS = {"return", "returned", "forc", "forced", "lock", "locked", "open", "opened", "block", "blocked",
                "deactivat", "deactivated", "spoken", "leave", "use", "used"}
ALIBI_RE = re.compile(r"\bI was at (?:home )?(?:in |at )?(?P<place>[A-Z][\w ]+?)(?: the whole night| all night|[.,])", re.I)
LEAVE_RE = re.compile(r"did not leave .*? after (?P<h>\d{1,2})\s*(?P<ampm>[ap]m)", re.I)
DENIAL_RE = re.compile(r"\b(?:have not|haven't|never|not)\s+(?:spoken|talked|contacted|been in contact)\b", re.I)
SPEAKER_RE = re.compile(r"^(?:Person|Witness|Guard on duty|Complainant):\s*(?P<name>[A-Z][a-z]+ [A-Z][a-z]+)", re.M)


def _sentences(chunk_text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", chunk_text) if s.strip()]


def _cite(doc, chunk, text=None) -> dict:
    return {"doc_id": doc.doc_id, "doc_title": doc.title, "doc_kind": doc.kind, "chunk_id": chunk.chunk_id,
            "line": chunk.start_line, "text": text or chunk.text}


def _negated(sentence: str, stem_term: str) -> bool:
    words = re.findall(r"[A-Za-z']+", sentence.lower())
    for i, w in enumerate(words):
        if stem(w) == stem_term or w.startswith(stem_term):
            if any(x in {"not", "never", "no", "didn't", "haven't"} for x in words[max(0, i - 3): i]):
                return True
    return False


def _num(tok: str) -> int | None:
    tok = tok.lower()
    return int(tok) if tok.isdigit() else NUM.get(tok)


class ContradictionHunter:
    def __init__(self, engine):
        self.e = engine

    # ------------------------------------------------------------------ helpers
    def _chunk_places(self, chunk) -> set[str]:
        return {m.name for m in self.e.mentions[chunk.chunk_id] if m.etype == "LOCATION"}

    def _chunk_people(self, chunk) -> set[str]:
        people = {m.name for m in self.e.mentions[chunk.chunk_id] if m.etype == "PERSON"}
        for m in self.e.mentions[chunk.chunk_id]:
            if m.etype == "PHONE" and m.name in self.e.extractor.phone_owner:
                people.add(self.e.extractor.phone_owner[m.name])
        return people | self.e.doc_participants.get(chunk.doc_id, set())

    def _chunk_time(self, chunk) -> datetime | None:
        t = self.e.chunk_times.get(chunk.chunk_id)
        return datetime.fromisoformat(t) if t else None

    # ------------------------------------------------------------------ rules
    def alibi_and_denial(self) -> list[dict]:
        out = []
        for doc in self.e.docs:
            sp = SPEAKER_RE.search(doc.text)
            if not sp or doc.kind not in ("Suspect statement", "Witness statement"):
                continue
            speaker = sp.group("name")
            night = self.e.default_date
            for ch in doc.chunks:
                m_alibi = ALIBI_RE.search(ch.text)
                if m_alibi and night:
                    claimed = m_alibi.group("place").strip()
                    lv = LEAVE_RE.search(ch.text)
                    start_h = (int(lv.group("h")) % 12 + (12 if lv.group("ampm").lower() == "pm" else 0)) if lv else 21
                    w_start = datetime(night.year, night.month, night.day, start_h, 0)
                    w_end = w_start.replace(hour=6) + timedelta(days=1)
                    for d2 in self.e.docs:
                        if d2.doc_id == doc.doc_id:
                            continue
                        for c2 in d2.chunks:
                            t = self._chunk_time(c2)
                            if not t or not (w_start <= t <= w_end):
                                continue
                            if speaker not in self._chunk_people(c2) and speaker not in c2.text:
                                continue
                            places = self._chunk_places(c2) - {claimed}
                            if claimed.split()[0].lower() in c2.text.lower():
                                continue  # record agrees with the alibi
                            if not places and "Reached" not in c2.text:
                                continue
                            where = ", ".join(sorted(places)) or "away from home"
                            out.append({
                                "type": "ALIBI", "severity": "high",
                                "title": f"{speaker}'s alibi vs {d2.kind.lower()}",
                                "explanation": f"{speaker} says they stayed in {claimed} after {start_h % 12 or 12} PM, "
                                               f"but an entry in the {d2.kind.lower()} links them to {where} at {t:%H:%M} on {t:%d %b}.",
                                "a": _cite(doc, ch, m_alibi.group(0)), "b": _cite(d2, c2),
                                "delta": f"{t:%d %b %H:%M}"})
                if DENIAL_RE.search(ch.text):
                    others = {m.name for m in self.e.mentions[ch.chunk_id] if m.etype == "PERSON"} - {speaker}
                    for other in others:
                        hits = []
                        for d2 in self.e.docs:
                            if d2.doc_id == doc.doc_id:
                                continue
                            for c2 in d2.chunks:
                                ppl = self._chunk_people(c2)
                                if speaker in ppl and other in ppl and self._chunk_time(c2):
                                    hits.append((d2, c2))
                        per_doc: dict = {}
                        for d2, c2 in hits:
                            per_doc.setdefault(d2.doc_id, []).append((d2, c2))
                        for d2, c2 in [x for v in per_doc.values() for x in v[:2]]:
                            t = self._chunk_time(c2)
                            out.append({
                                "type": "DENIAL", "severity": "high",
                                "title": f"Denied contact: {speaker} ↔ {other}",
                                "explanation": f"{speaker} denies recent contact with {other}, but the {d2.kind.lower()} "
                                               f"shows them communicating on {t:%d %b at %H:%M}.",
                                "a": _cite(doc, ch, next(s for s in _sentences(ch.text) if DENIAL_RE.search(s))),
                                "b": _cite(d2, c2), "delta": f"{t:%d %b %H:%M}"})
        return out

    def claim_conflicts(self) -> list[dict]:
        claims = []
        for doc in self.e.docs:
            for ch in doc.chunks:
                places = self._chunk_places(ch)
                for s in _sentences(ch.text):
                    low = s.lower()
                    words = set(re.findall(r"[a-z]+", low))
                    vt = {VEHICLE_TYPES[w] for w in words if w in VEHICLE_TYPES}
                    col = {w for w in words if w in COLOURS} if vt else set()
                    ppl = None
                    m = PEOPLE_RE.search(s)
                    if m and not re.search(r"\b(other|carries|carrying|holding|holds)\b", low):
                        ppl = _num(m.group(1))
                    items = None
                    mi = ITEMS_RE.search(s)
                    if mi:
                        items = _num(mi.group(1) or mi.group(2))
                    claims.append({"doc": doc, "chunk": ch, "s": s, "places": places, "vt": vt, "col": col,
                                   "neg": bool(NEG_RE.search(s)), "ppl": ppl, "items": items,
                                   "toks": set(tokenize(s))})
        out = []
        for a, b in itertools.combinations(claims, 2):
            if a["doc"].doc_id == b["doc"].doc_id:
                continue
            shared_place = a["places"] & b["places"]
            # VEHICLE
            if a["vt"] and b["vt"] and shared_place and not (a["neg"] and b["neg"]):
                if (a["vt"] != b["vt"]) or (a["col"] and b["col"] and a["col"] != b["col"]):
                    da = " ".join(sorted(a["col"]) + sorted(a["vt"]))
                    db = " ".join(sorted(b["col"]) + sorted(b["vt"]))
                    out.append(self._pair("VEHICLE", "medium", f"Vehicle at {', '.join(sorted(shared_place))}",
                                          f"One source describes a {da}, the other a {db}.", a, b))
            # HEADCOUNT
            if a["ppl"] and b["ppl"] and a["ppl"] != b["ppl"] and shared_place:
                out.append(self._pair("HEADCOUNT", "medium", f"Number of people at {', '.join(sorted(shared_place))}",
                                      f"{a['ppl']} vs {b['ppl']} people reported.", a, b))
            # QUANTITY
            if a["items"] and b["items"] and a["items"] != b["items"]:
                out.append(self._pair("QUANTITY", "high", "Number of stolen drives",
                                      f"{a['items']} vs {b['items']} drives reported.", a, b))
            # POLARITY: the negation must sit right before the shared action verb.
            shared_actions = {t for t in (a["toks"] & b["toks"]) if t in ACTION_TERMS}
            places_ok = not (a["places"] and b["places"]) or bool(shared_place)
            if shared_actions and places_ok:
                for act in shared_actions:
                    na, nb = _negated(a["s"], act), _negated(b["s"], act)
                    topic = sorted((a["toks"] & b["toks"]) - ACTION_TERMS)
                    if na != nb and topic:
                        out.append(self._pair("POLARITY", "medium", f"Conflicting claims: {act} {' '.join(topic[:2])}",
                                              f"One source says this was {act}; the other says it was not.", a, b))
                        break
        return out

    def _pair(self, typ, sev, title, expl, a, b) -> dict:
        ta, tb = self._chunk_time(a["chunk"]), self._chunk_time(b["chunk"])
        delta = ""
        if typ in ("VEHICLE", "HEADCOUNT") and ta and tb and ta.date() == tb.date():
            mins = abs(int((ta - tb).total_seconds() // 60))
            delta = f"{mins} min apart" if mins else "same minute"
        return {"type": typ, "severity": sev, "title": title, "explanation": expl,
                "a": _cite(a["doc"], a["chunk"], a["s"]), "b": _cite(b["doc"], b["chunk"], b["s"]), "delta": delta}

    def run(self) -> list[dict]:
        found = self.alibi_and_denial() + self.claim_conflicts()
        seen, out = {}, []
        for c in found:
            key = (c["type"], c["a"]["chunk_id"], c["b"]["doc_id"])
            if key in seen:
                seen[key].setdefault("also", []).append(c["b"])
                continue
            seen[key] = c
            out.append(c)
        rank = {"high": 0, "medium": 1, "low": 2}
        out.sort(key=lambda c: (rank[c["severity"]], c["type"]))
        for i, c in enumerate(out, start=1):
            c["id"] = f"C{i:02d}"
            c["disclaimer"] = "Potential inconsistency for human review. Not proof of wrongdoing."
        return out
