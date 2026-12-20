"""Hash-chained, append-only audit trail.

Each entry stores the SHA-256 of the previous entry, so editing or deleting any past
record breaks the chain and `verify()` reports exactly where.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
GENESIS = "0" * 64


def _digest(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class AuditTrail:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def entries(self) -> list[dict]:
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    out.append({"corrupt": line})
        return out

    def record(self, action: str, detail: dict) -> dict:
        with self.lock:
            entries = self.entries()
            prev = entries[-1].get("hash", GENESIS) if entries else GENESIS
            entry = {"seq": len(entries) + 1, "ts": datetime.now(IST).isoformat(timespec="seconds"),
                     "action": action, "detail": detail, "prev_hash": prev}
            entry["hash"] = _digest(entry)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            return entry

    def verify(self) -> dict:
        prev = GENESIS
        entries = self.entries()
        for i, e in enumerate(entries, start=1):
            if "corrupt" in e or e.get("prev_hash") != prev or _digest(e) != e.get("hash"):
                return {"valid": False, "entries": len(entries), "broken_at": i}
            prev = e["hash"]
        return {"valid": True, "entries": len(entries), "head": prev}
