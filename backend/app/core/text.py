"""Shared text utilities: tokenising, stemming, synonyms, sentence splitting."""
from __future__ import annotations

import re

STOPWORDS = set(
    """a an the and or but if then of to in on at by for from with without into onto over under
    is are was were be been being am do does did done have has had having i me my we our you your
    he him his she her it its they them their this that these those there here what which who whom
    whose when where why how all any both each few more most other some such no nor not only own
    same so than too very can will just should now about around also as up out off again further
    once while during before after above below between through until any per via any
    tell show give find list please case report statement according many much now pm am hrs""".split()
)

# Words that describe the case in general; they do not make a question specific.
GENERIC_TERMS = set(
    """burglary theft crime incident happen happened night used use case event investigation
    evidence suspect involve involved know known source sources say said""".split()
)

QUESTION_WORDS = {"who", "what", "when", "where", "why", "how", "which", "whose", "whom", "was", "were", "did"}

SYNONYMS: dict[str, list[str]] = {
    "vehicle": ["car", "van", "sedan", "truck", "bike"],
    "car": ["vehicle", "sedan"],
    "van": ["vehicle"],
    "steal": ["stole", "stolen", "missing", "theft"],
    "stolen": ["missing", "theft", "stole"],
    "drive": ["drives", "nx-9"],
    "paid": ["credit", "payment", "pay", "transferred"],
    "pay": ["paid", "credit", "payment"],
    "money": ["rs", "credit", "payment", "paid"],
    "phone": ["call", "tower", "number"],
    "location": ["tower", "where", "at"],
    "door": ["r2", "rear"],
    "open": ["opened", "access", "granted", "forced"],
    "opened": ["access", "granted", "forced", "badge"],
    "alarm": ["silenced", "console", "beep"],
    "silenced": ["silence", "alarm", "reset"],
    "weapon": ["knife", "gun", "pistol", "firearm", "rod"],
    "fingerprint": ["print", "prints", "fingerprints"],
    "guard": ["security", "suresh"],
    "time": ["pm", "am", "hrs"],
    "contact": ["spoken", "call", "message", "messages"],
    "people": ["person", "persons", "men", "man"],
    "person": ["people", "men", "man"],
    "seen": ["saw", "see", "visible", "exit"],
    "saw": ["seen", "see", "visible"],
    "own": ["owner", "registered", "belonging"],
    "owns": ["owner", "registered", "belonging"],
    "belong": ["registered", "owner", "belonging"],
    "much": ["rs", "amount"],
}

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-:][a-z0-9]+)*")
_SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def stem(tok: str) -> str:
    """Tiny, predictable stemmer (good enough for short forensic records)."""
    if len(tok) <= 4 or any(c.isdigit() for c in tok):
        return tok
    for suf in ("ings", "ing", "edly", "ed", "ies", "es", "s"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            base = tok[: -len(suf)]
            return base + "y" if suf == "ies" else base
    return tok


def tokenize(text: str, keep_stopwords: bool = False) -> list[str]:
    toks = _TOKEN_RE.findall(text.lower())
    out = []
    for t in toks:
        if not keep_stopwords and t in STOPWORDS:
            continue
        out.append(stem(t))
    return out


def key_terms(question: str) -> list[str]:
    """Content terms that the evidence must cover for an answer to count as grounded."""
    terms = []
    for t in tokenize(question):
        if t in QUESTION_WORDS or t in GENERIC_TERMS or len(t) < 2 or re.fullmatch(r"\d{1,2}(:\d{2})?", t):
            continue
        if t not in terms:
            terms.append(t)
    return terms


def expand(term: str) -> list[str]:
    return [term] + [stem(s) for s in SYNONYMS.get(term, [])]


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    return [s.strip() for s in _SENT_RE.split(text) if s.strip()]
