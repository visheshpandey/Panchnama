"""Find and normalise timestamps written in many different formats.

Handles ISO-8601, dd/mm/yyyy, 'Nov 15, 2026 at 11:05 am', '16-Nov-2026 1015 hrs',
'15 Nov 2026, 09:30', bare clock times ('11:40 PM', '23:30 -'), 'around midnight',
and unix epochs (converted during ingest).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_MON = r"(?P<mon>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_AMPM = r"\s*(?P<ampm>[ap]\.?m\.?)"

PATTERNS: list[tuple[str, re.Pattern]] = [
    ("ISO-8601", re.compile(
        r"(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})[ T](?P<H>\d{2}):(?P<M>\d{2})(?::(?P<S>\d{2}))?"
        r"(?P<tz>Z|[+-]\d{2}:\d{2})?(?:\s*IST)?")),
    ("dd/mm/yyyy hh:mm", re.compile(
        r"(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>\d{4})[ ,]+(?P<H>\d{1,2}):(?P<M>\d{2})(?:" + _AMPM + r")?", re.I)),
    ("hh:mm on dd/mm/yyyy", re.compile(
        r"(?P<H>\d{1,2}):(?P<M>\d{2})(?:" + _AMPM + r")?\s+on\s+(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>\d{4})", re.I)),
    ("hh:mm on dd Mon yyyy", re.compile(
        r"(?P<H>\d{1,2}):(?P<M>\d{2})(?:" + _AMPM + r")?\s+on\s+(?P<d>\d{1,2})\s+" + _MON + r"\s+(?P<y>\d{4})", re.I)),
    ("Mon dd, yyyy at hh:mm", re.compile(
        _MON + r"\s+(?P<d>\d{1,2}),?\s+(?P<y>\d{4})\s+(?:at\s+)?(?P<H>\d{1,2}):(?P<M>\d{2})(?:" + _AMPM + r")?", re.I)),
    ("dd-Mon-yyyy hhmm hrs", re.compile(
        r"(?P<d>\d{1,2})-" + _MON + r"-(?P<y>\d{4})\s+(?P<HM>\d{4})\s*hrs", re.I)),
    ("dd Mon yyyy, hh:mm", re.compile(
        r"(?P<d>\d{1,2})\s+" + _MON + r"\s+(?P<y>\d{4}),?\s+(?P<H>\d{1,2}):(?P<M>\d{2})(?:" + _AMPM + r")?", re.I)),
]

TIME_ONLY = re.compile(
    r"(?<![\d:/.-])(?P<H>\d{1,2})(?::(?P<M>\d{2}))?(?:" + _AMPM + r")(?![a-z])"
    r"|(?<![\d:/.,-])(?P<H24>[01]?\d|2[0-3]):(?P<M24>[0-5]\d)(?::[0-5]\d)?(?![\d:])", re.I)
MIDNIGHT = re.compile(r"\b(?:around|about|at)\s+midnight\b", re.I)
APPROX = re.compile(r"\b(around|about|approximately|maybe|roughly|nearly|approx)\b", re.I)
DATE_ONLY = re.compile(
    r"(?P<d>\d{1,2})(?:st|nd|rd|th)?\s+" + _MON + r"(?:\s+(?P<y>\d{4}))?"
    r"|(?P<d2>\d{1,2})/(?P<m2>\d{1,2})/(?P<y2>\d{4})"
    r"|(?P<y3>\d{4})-(?P<m3>\d{2})-(?P<d3>\d{2})", re.I)


@dataclass
class TimeMention:
    dt: datetime
    raw: str
    fmt: str
    start: int
    end: int
    date_inferred: bool = False
    approximate: bool = False


def _hour(h: int, ampm: str | None) -> int:
    if not ampm:
        return h
    pm = ampm.lower().startswith("p")
    if h == 12:
        return 12 if pm else 0
    return h + 12 if pm else h


def find_context_date(text: str, fallback: date | None) -> date | None:
    """The first explicit calendar date in a text, used to anchor bare clock times."""
    m = DATE_ONLY.search(text)
    if not m:
        return fallback
    try:
        if m.group("d"):
            y = int(m.group("y")) if m.group("y") else (fallback.year if fallback else 2026)
            return date(y, MONTHS[m.group("mon")[:3].lower()], int(m.group("d")))
        if m.group("d2"):
            return date(int(m.group("y2")), int(m.group("m2")), int(m.group("d2")))
        return date(int(m.group("y3")), int(m.group("m3")), int(m.group("d3")))
    except (ValueError, KeyError):
        return fallback


def find_times(text: str, context_date: date | None = None, night_mode: bool = True) -> list[TimeMention]:
    found: list[TimeMention] = []
    taken: list[tuple[int, int]] = []

    def free(a: int, b: int) -> bool:
        return all(b <= s or a >= e for s, e in taken)

    for fmt, pat in PATTERNS:
        for m in pat.finditer(text):
            if not free(m.start(), m.end()):
                continue
            g = m.groupdict()
            try:
                if g.get("mon"):
                    month = MONTHS[g["mon"][:3].lower()]
                else:
                    month = int(g["m"])
                if g.get("HM"):
                    hh, mm = int(g["HM"][:2]), int(g["HM"][2:])
                else:
                    hh, mm = int(g["H"]), int(g["M"])
                hh = _hour(hh, g.get("ampm"))
                dt = datetime(int(g["y"]), month, int(g["d"]), hh, mm, int(g.get("S") or 0))
            except (ValueError, KeyError, TypeError):
                continue
            found.append(TimeMention(dt, m.group(0).strip(), fmt, m.start(), m.end()))
            taken.append((m.start(), m.end()))

    # Bare clock times only make sense with a context date and when no full timestamp is present.
    if context_date and not found:
        for m in TIME_ONLY.finditer(text):
            if not free(m.start(), m.end()):
                continue
            g = m.groupdict()
            try:
                if g.get("H") is not None:
                    hh = _hour(int(g["H"]), g.get("ampm"))
                    mm = int(g.get("M") or 0)
                else:
                    hh, mm = int(g["H24"]), int(g["M24"])
                d = context_date
                if night_mode and hh < 7:  # 'night of the 14th' events after midnight roll over
                    d = d + timedelta(days=1)
                dt = datetime(d.year, d.month, d.day, hh, mm)
            except (ValueError, TypeError):
                continue
            window = text[max(0, m.start() - 25): m.start()]
            found.append(TimeMention(dt, m.group(0).strip(), "clock time (date inferred)", m.start(), m.end(),
                                     date_inferred=True, approximate=bool(APPROX.search(window))))
            taken.append((m.start(), m.end()))
        for m in MIDNIGHT.finditer(text):
            if free(m.start(), m.end()) and not found:
                d = context_date + timedelta(days=1)
                found.append(TimeMention(datetime(d.year, d.month, d.day, 0, 0), m.group(0), "phrase 'midnight'",
                                         m.start(), m.end(), date_inferred=True, approximate=True))
    found.sort(key=lambda t: t.start)
    return found


def time_tokens(text: str) -> list[str]:
    """Normalised clock tokens ('t2347') so '11:47 PM' matches '23:47' during retrieval."""
    toks = []
    for m in TIME_ONLY.finditer(text):
        g = m.groupdict()
        try:
            if g.get("H") is not None:
                hh, mm = _hour(int(g["H"]), g.get("ampm")), int(g.get("M") or 0)
            else:
                hh, mm = int(g["H24"]), int(g["M24"])
        except (TypeError, ValueError):
            continue
        toks.append(f"t{hh:02d}{mm:02d}")
        toks.append(f"h{hh:02d}")
    return toks
