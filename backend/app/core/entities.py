"""Entity extraction + identity resolution.

* Case roster (people, organisations, places, objects) from case_meta.json, alias-aware.
* Pattern entities: phone numbers, vehicle plates, money, towers, cameras, account refs.
* Identity resolution: links phone numbers / badges to the person they belong to,
  so a bare number in call records becomes 'Karan Mehta's phone'.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

PATTERN_TYPES = {
    "PHONE": re.compile(r"\+91-\d{5}-\d{5}"),
    "VEHICLE": re.compile(r"\b[A-Z]{2}-\d{2}-[A-Z]{1,2}-\d{4}\b"),
    "MONEY": re.compile(r"\bRs\.?\s?\d[\d,]*(?:\.\d+)?"),
    "TOWER": re.compile(r"\bHC-TWR-\d+\b"),
    "CAMERA": re.compile(r"\bCAM-\d+\b"),
    "ACCOUNT": re.compile(r"\bDUMMY-ACC-\d+\b"),
}


@dataclass
class Mention:
    name: str
    etype: str
    start: int
    end: int
    surface: str


class EntityExtractor:
    def __init__(self, roster: dict[str, dict[str, list[str]]]):
        self.alias_index: list[tuple[str, str, str]] = []  # (alias, canonical, type)
        for etype, items in roster.items():
            for canonical, aliases in items.items():
                for alias in set(aliases + [canonical]):
                    self.alias_index.append((alias, canonical, etype))
        self.alias_index.sort(key=lambda a: -len(a[0]))  # longest alias wins
        self._compiled = [
            (re.compile(r"(?<![A-Za-z0-9])" + re.escape(a) + r"(?![A-Za-z0-9])",
                        0 if a[0].isupper() else re.I), c, t)
            for a, c, t in self.alias_index
        ]
        self.phone_owner: dict[str, str] = {}

    def extract(self, text: str) -> list[Mention]:
        mentions: list[Mention] = []
        taken: list[tuple[int, int]] = []

        def free(a, b):
            return all(b <= s or a >= e for s, e in taken)

        for etype, pat in PATTERN_TYPES.items():
            for m in pat.finditer(text):
                if free(m.start(), m.end()):
                    name = m.group(0).replace(" ", "") if etype == "MONEY" else m.group(0)
                    mentions.append(Mention(name, etype, m.start(), m.end(), m.group(0)))
                    taken.append((m.start(), m.end()))
        for pat, canonical, etype in self._compiled:
            for m in pat.finditer(text):
                if free(m.start(), m.end()):
                    mentions.append(Mention(canonical, etype, m.start(), m.end(), m.group(0)))
                    taken.append((m.start(), m.end()))
        mentions.sort(key=lambda x: x.start)
        return mentions

    # ---- identity resolution -------------------------------------------------
    def resolve_identities(self, chunk_mentions: dict[str, list[Mention]], chunk_text: dict[str, str]) -> dict:
        """Link each phone number to exactly one person when the evidence is unambiguous."""
        votes: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        for cid, ms in chunk_mentions.items():
            text = chunk_text[cid]
            people = [m for m in ms if m.etype == "PERSON"]
            for ph in (m for m in ms if m.etype == "PHONE"):
                # Pattern 1: "Name (+91-...)"
                for p in people:
                    between = text[p.end: ph.start]
                    if 0 <= ph.start - p.end <= 3 and "(" in between:
                        votes[ph.name][p.name].append(cid)
                # Pattern 2: "My phone number is +91-..." inside a person's own statement
                if re.search(r"\bmy (phone|mobile) number\b", text, re.I):
                    votes[ph.name]["__speaker__"].append(cid)
                # Pattern 3: "+91-... is registered to Name"
                after = text[ph.end: ph.end + 40]
                if re.search(r"registered to", after, re.I):
                    for p in people:
                        if p.start > ph.end:
                            votes[ph.name][p.name].append(cid)
                            break
        resolved = {}
        for phone, cand in votes.items():
            named = {k: v for k, v in cand.items() if k != "__speaker__"}
            if len(named) == 1:
                person, cids = next(iter(named.items()))
                resolved[phone] = {"person": person, "evidence": sorted(set(cids + cand.get("__speaker__", [])))}
        self.phone_owner = {k: v["person"] for k, v in resolved.items()}
        return resolved
