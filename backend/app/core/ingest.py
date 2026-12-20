"""Load evidence files (txt / md / csv / json / log) into documents and citable chunks.

Every chunk remembers the exact line numbers it came from, so every answer can cite
'document + line' and the UI can jump to and highlight the original record.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))

DOC_KINDS = [
    ("fir", "Complaint / FIR"), ("witness", "Witness statement"), ("suspect", "Suspect statement"),
    ("cctv", "CCTV review"), ("access", "Access-control log"), ("chat", "Chat export"),
    ("call", "Call records"), ("cdr", "Call records"), ("lab", "Forensic lab report"),
    ("forensic", "Forensic lab report"), ("guard", "Security log"), ("security", "Security log"),
    ("bank", "Financial record"), ("transaction", "Financial record"), ("officer", "Officer note"),
    ("note", "Officer note"),
]


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    text: str
    start_line: int
    end_line: int
    order: int


@dataclass
class Document:
    doc_id: str
    filename: str
    title: str
    kind: str
    fmt: str
    text: str
    sha256: str
    size: int
    path: str
    uploaded: bool = False
    ingested_at: str = ""
    chunks: list[Chunk] = field(default_factory=list)

    @property
    def lines(self) -> list[str]:
        return self.text.splitlines()

    def summary(self) -> dict:
        d = asdict(self)
        d.pop("chunks")
        d.pop("text")
        d.pop("path")  # server-side only: it can reveal the machine's user name
        d["n_chunks"] = len(self.chunks)
        d["n_lines"] = len(self.lines)
        return d


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def classify(filename: str) -> str:
    low = filename.lower()
    for key, label in DOC_KINDS:
        if key in low:
            return label
    return "Other record"


def _doc_id(filename: str) -> str:
    stem = Path(filename).stem
    m = re.match(r"(\d+)", stem)
    return f"D{int(m.group(1)):02d}" if m else "U-" + re.sub(r"[^A-Za-z0-9]+", "", stem)[:10].upper()


_LOG_LINE = re.compile(r"^\s*(\d{1,2}:\d{2}\s*[-–]|\d{1,2}\s+[A-Za-z]{3}\s+\d{4})")


def _chunk_text(doc_id: str, text: str) -> list[Chunk]:
    lines = text.splitlines()
    chunks: list[Chunk] = []
    block: list[tuple[int, str]] = []

    def flush():
        if not block:
            return
        # Log books and short header blocks are split line by line for precise citations.
        if len(block) > 1 and (sum(bool(_LOG_LINE.match(t)) for _, t in block) >= len(block) - 1 or all(len(t) < 90 for _, t in block)):
            for ln, t in block:
                chunks.append(Chunk(f"{doc_id}-{len(chunks)+1}", doc_id, t.strip(), ln, ln, len(chunks)))
        else:
            chunks.append(Chunk(f"{doc_id}-{len(chunks)+1}", doc_id, " ".join(t.strip() for _, t in block),
                                block[0][0], block[-1][0], len(chunks)))
        block.clear()

    for i, line in enumerate(lines, start=1):
        if line.strip():
            block.append((i, line))
        else:
            flush()
    flush()
    return chunks


def _chunk_csv(doc_id: str, text: str) -> list[Chunk]:
    reader = csv.DictReader(io.StringIO(text))
    chunks = []
    for i, row in enumerate(reader, start=2):
        parts = [f"{k}: {v}" for k, v in row.items() if k and v not in (None, "")]
        chunks.append(Chunk(f"{doc_id}-{len(chunks)+1}", doc_id, " | ".join(parts), i, i, len(chunks)))
    return chunks


def _fmt_epoch(ts: float) -> str:
    return datetime.fromtimestamp(ts, IST).strftime("%Y-%m-%d %H:%M IST")


def _chunk_json(doc_id: str, text: str) -> list[Chunk]:
    data = json.loads(text)
    lines = text.splitlines()
    chunks: list[Chunk] = []

    def line_of(needle: str) -> int:
        for i, ln in enumerate(lines, start=1):
            if needle and needle in ln:
                return i
        return 1

    messages = data.get("messages") if isinstance(data, dict) else data if isinstance(data, list) else None
    if isinstance(data, dict):
        header = {k: v for k, v in data.items() if k != "messages"}
        for k, v in header.items():
            val = ", ".join(v) if isinstance(v, list) else str(v)
            chunks.append(Chunk(f"{doc_id}-{len(chunks)+1}", doc_id, f"{k.replace('_', ' ')}: {val}",
                                line_of(f'"{k}"'), line_of(f'"{k}"'), len(chunks)))
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        ts = msg.get("ts") or msg.get("timestamp")
        when = _fmt_epoch(ts) if isinstance(ts, (int, float)) else str(ts or "")
        body = msg.get("text") or msg.get("message") or ""
        sender = msg.get("from") or msg.get("sender") or "unknown"
        ln = line_of(body[:30]) if body else 1
        chunks.append(Chunk(f"{doc_id}-{len(chunks)+1}", doc_id, f"{when} - {sender}: {body}", ln, ln, len(chunks)))
    return chunks


def load_document(path: Path, uploaded: bool = False) -> Document:
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    ext = path.suffix.lower()
    doc_id = _doc_id(path.name)
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), path.stem)
    if ext == ".csv":
        chunks, fmt = _chunk_csv(doc_id, text), "CSV"
        title = path.stem.split("_", 1)[-1].replace("_", " ").title()
    elif ext == ".json":
        chunks, fmt = _chunk_json(doc_id, text), "JSON"
        title = path.stem.split("_", 1)[-1].replace("_", " ").title()
    else:
        chunks, fmt = _chunk_text(doc_id, text), "Text"
        title = re.sub(r"\s*\(.*?\)\s*", " ", first).strip().title()
        title = re.sub(r"\b(Of|And|The|For)\b", lambda m: m.group(0).lower(), title)
    return Document(
        doc_id=doc_id, filename=path.name, title=title, kind=classify(path.name), fmt=fmt, text=text,
        sha256=sha256_bytes(raw), size=len(raw), path=str(path), uploaded=uploaded,
        ingested_at=datetime.now(IST).isoformat(timespec="seconds"), chunks=chunks,
    )
