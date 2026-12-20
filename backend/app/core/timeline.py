"""Build one unified, normalised chronology from every record in the case."""
from __future__ import annotations

import re
from datetime import date

from .timeparse import find_context_date, find_times

ADMIN_HINT = re.compile(r"\b(recorded (by|on)|date of (report|examination)|review date|reviewed by|date:|"
                        r"requested by|shift date)\b", re.I)


def build_timeline(docs, extractor, default_date: date | None) -> list[dict]:
    events = []
    for doc in docs:
        doc_date = find_context_date(doc.text[:600], None)
        # Narratives about 'the night of 14 November' anchor bare times to that night.
        night = re.search(r"\b(?:night of|on)\s+(\d{1,2})(?:st|nd|rd|th)?\s+(?:nov|november)\b", doc.text, re.I)
        anchor = date(default_date.year, 11, int(night.group(1))) if (night and default_date) else None
        shift = re.search(r"shift date:\s*(.+)", doc.text, re.I)
        if shift:
            anchor = find_context_date(shift.group(1), default_date) or anchor
        for ch in doc.chunks:
            own = find_context_date(ch.text, None)
            ctx = own or anchor or doc_date or default_date
            # Only 'night of X' narratives roll times after midnight into the next day.
            for tm in find_times(ch.text, ctx, night_mode=bool(anchor) and not own):
                ents = sorted({m.name for m in extractor.extract(ch.text) if m.etype in
                               ("PERSON", "ORG", "LOCATION", "VEHICLE", "OBJECT", "PHONE")})
                events.append({
                    "id": f"{ch.chunk_id}@{tm.start}",
                    "iso": tm.dt.isoformat(),
                    "date": tm.dt.strftime("%d %b %Y"),
                    "time": tm.dt.strftime("%H:%M"),
                    "raw": tm.raw,
                    "source_format": tm.fmt,
                    "date_inferred": tm.date_inferred,
                    "approximate": tm.approximate,
                    "category": "admin" if ADMIN_HINT.search(ch.text) else "incident",
                    "doc_id": doc.doc_id,
                    "doc_title": doc.title,
                    "doc_kind": doc.kind,
                    "chunk_id": ch.chunk_id,
                    "line": ch.start_line,
                    "text": ch.text,
                    "entities": ents,
                })
    events.sort(key=lambda e: (e["iso"], e["doc_id"]))
    # Collapse duplicates: same chunk, same minute.
    seen, out = set(), []
    for e in events:
        key = (e["chunk_id"], e["iso"][:16])
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out
