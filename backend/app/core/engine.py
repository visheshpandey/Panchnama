"""CaseEngine: owns every index for one case and rebuilds them when evidence changes."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .. import config
from .answerer import Answerer
from .contradictions import ContradictionHunter
from .entities import EntityExtractor
from .ingest import Document, load_document, sha256_bytes
from .retriever import HybridRetriever
from .timeline import build_timeline

IST = timezone(timedelta(hours=5, minutes=30))


class CaseEngine:
    def __init__(self):
        self.meta = json.loads(config.CASE_META.read_text(encoding="utf-8"))
        self.default_date = date.fromisoformat(self.meta["default_date"]) if self.meta.get("default_date") else None
        self.extractor = EntityExtractor(self.meta.get("entities", {}))
        self.rebuild()

    # ------------------------------------------------------------------ build
    def _files(self) -> list[tuple[Path, bool]]:
        files = [(p, False) for p in sorted(config.CASE_DIR.iterdir()) if p.suffix.lower() in config.SUPPORTED_EXTENSIONS]
        files += [(p, True) for p in sorted(config.UPLOAD_DIR.iterdir()) if p.suffix.lower() in config.SUPPORTED_EXTENSIONS]
        return files

    def rebuild(self) -> None:
        self.docs: list[Document] = []
        for path, uploaded in self._files():
            try:
                self.docs.append(load_document(path, uploaded))
            except Exception as exc:  # a malformed upload must never take the case down
                print(f"[ingest] skipped {path.name}: {exc}")
        self.doc_by_id = {d.doc_id: d for d in self.docs}
        self.chunks = [c for d in self.docs for c in d.chunks]
        self.chunk_by_id = {c.chunk_id: c for c in self.chunks}
        self.mentions = {c.chunk_id: self.extractor.extract(c.text) for c in self.chunks}
        self.identities = self.extractor.resolve_identities(self.mentions, {c.chunk_id: c.text for c in self.chunks})
        self.doc_participants = self._participants()
        self.retriever = HybridRetriever().fit([(c.chunk_id, self._index_text(c)) for c in self.chunks])
        self.timeline = build_timeline(self.docs, self.extractor, self.default_date)
        self.chunk_times = {}
        for ev in self.timeline:
            if ev["category"] == "incident" or ev["chunk_id"] not in self.chunk_times:
                self.chunk_times.setdefault(ev["chunk_id"], ev["iso"])
        self.contradictions = ContradictionHunter(self).run()
        self.answerer = Answerer(self)
        self.built_at = datetime.now(IST).isoformat(timespec="seconds")

    def _index_text(self, chunk) -> str:
        """Index text = chunk + resolved identities, so 'Karan's phone' finds bare numbers."""
        extra = []
        for m in self.mentions[chunk.chunk_id]:
            if m.etype == "PHONE" and m.name in self.extractor.phone_owner:
                extra.append(self.extractor.phone_owner[m.name])
        doc = self.doc_by_id[chunk.doc_id]
        return " ".join([chunk.text, doc.kind, self._doc_subject(doc), *extra])

    def _doc_subject(self, doc) -> str:
        """Header subject ('Account Holder: Dev Rathore') is inherited by every chunk of the doc."""
        m = re.search(r"^(?:Account Holder|Person|Witness|Guard on duty|Complainant):\s*([^,\n]+)", doc.text, re.M)
        return m.group(1).strip() if m else ""

    def _participants(self) -> dict[str, set[str]]:
        out = {}
        for d in self.docs:
            if d.kind == "Chat export":
                ppl = set()
                for c in d.chunks:
                    if c.text.lower().startswith("participants"):
                        ppl |= {m.name for m in self.mentions[c.chunk_id] if m.etype == "PERSON"}
                out[d.doc_id] = ppl
        return out

    # ------------------------------------------------------------------ queries
    def ask(self, question: str, use_llm: bool = True) -> dict:
        return self.answerer.ask(question, use_llm=use_llm)

    def stats(self) -> dict:
        kinds = Counter(d.kind for d in self.docs)
        return {"documents": len(self.docs), "chunks": len(self.chunks), "events": len(self.timeline),
                "contradictions": len(self.contradictions), "entities": len(self.entity_index()),
                "identities": len(self.identities), "kinds": kinds, "built_at": self.built_at,
                "llm_enabled": bool(config.LLM_API_KEY)}

    def entity_index(self) -> list[dict]:
        agg: dict[tuple[str, str], dict] = {}
        for cid, ms in self.mentions.items():
            doc_id = self.chunk_by_id[cid].doc_id
            for m in ms:
                key = (m.name, m.etype)
                e = agg.setdefault(key, {"name": m.name, "type": m.etype, "mentions": 0, "docs": set(), "chunks": []})
                e["mentions"] += 1
                e["docs"].add(doc_id)
                if cid not in e["chunks"]:
                    e["chunks"].append(cid)
        out = []
        for e in agg.values():
            e["docs"] = sorted(e["docs"])
            e["owner"] = self.extractor.phone_owner.get(e["name"]) if e["type"] == "PHONE" else None
            out.append(e)
        out.sort(key=lambda e: (-len(e["docs"]), -e["mentions"], e["name"]))
        return out

    def entity_profile(self, name: str) -> dict | None:
        ent = next((e for e in self.entity_index() if e["name"].lower() == name.lower()), None)
        if not ent:
            return None
        phones = [p for p, o in self.extractor.phone_owner.items() if o == ent["name"]]
        chunk_ids = set(ent["chunks"])
        for p in phones:  # include records that only show this person's phone number
            pe = next((e for e in self.entity_index() if e["name"] == p), None)
            if pe:
                chunk_ids |= set(pe["chunks"])
        mentions = []
        for cid in sorted(chunk_ids, key=lambda c: (self.chunk_times.get(c, "9999"), c)):
            ch = self.chunk_by_id[cid]
            d = self.doc_by_id[ch.doc_id]
            mentions.append({"chunk_id": cid, "doc_id": d.doc_id, "doc_title": d.title, "doc_kind": d.kind,
                             "line": ch.start_line, "text": ch.text, "time": self.chunk_times.get(cid)})
        co = Counter()
        for cid in chunk_ids:
            for m in self.mentions[cid]:
                if m.name != ent["name"] and m.etype in ("PERSON", "ORG", "LOCATION", "VEHICLE", "OBJECT"):
                    co[m.name] += 1
        flags = [c for c in self.contradictions if ent["name"] in (c["title"] + c["explanation"])]
        return {**ent, "phones": phones, "records": mentions, "connections": co.most_common(8),
                "flags": [{"id": f["id"], "title": f["title"], "type": f["type"]} for f in flags]}

    def graph(self) -> dict:
        keep = {"PERSON", "ORG", "LOCATION", "VEHICLE", "OBJECT", "PHONE", "MONEY"}
        nodes, edges = {}, defaultdict(lambda: {"weight": 0, "chunks": []})
        for cid, ms in self.mentions.items():
            names = []
            for m in ms:
                if m.etype not in keep:
                    continue
                n = nodes.setdefault(m.name, {"id": m.name, "label": m.name, "type": m.etype, "count": 0})
                n["count"] += 1
                if m.name not in names:
                    names.append(m.name)
            for i, a in enumerate(names):
                for b in names[i + 1:]:
                    key = tuple(sorted((a, b)))
                    edges[key]["weight"] += 1
                    edges[key]["chunks"].append(cid)
        for phone, info in self.identities.items():
            if phone in nodes:
                key = tuple(sorted((phone, info["person"])))
                edges[key]["weight"] += 2
                edges[key]["kind"] = "owns"
                edges[key]["chunks"].extend(info["evidence"])
        flagged = set()
        for c in self.contradictions:
            for n in nodes:
                if n in c["title"] or n in c["explanation"]:
                    flagged.add(n)
        for n in nodes.values():
            n["flagged"] = n["id"] in flagged
        return {"nodes": list(nodes.values()),
                "edges": [{"from": a, "to": b, "weight": v["weight"], "kind": v.get("kind", "co-mention"),
                           "chunks": sorted(set(v["chunks"]))[:6]} for (a, b), v in edges.items()]}

    def integrity(self) -> list[dict]:
        out = []
        for d in self.docs:
            p = Path(d.path)
            current = sha256_bytes(p.read_bytes()) if p.exists() else None
            out.append({"doc_id": d.doc_id, "filename": d.filename, "kind": d.kind, "sha256": d.sha256,
                        "current_sha256": current, "intact": current == d.sha256, "size": d.size,
                        "uploaded": d.uploaded, "ingested_at": d.ingested_at})
        return out

    def search(self, q: str, k: int = 10) -> list[dict]:
        out = []
        for h in self.retriever.search(q, k=k):
            ch = self.chunk_by_id[h["chunk_id"]]
            d = self.doc_by_id[ch.doc_id]
            out.append({**h, "doc_id": d.doc_id, "doc_title": d.title, "line": ch.start_line, "text": ch.text})
        return out

    @staticmethod
    def safe_filename(name: str) -> str:
        base = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name)[:80]
        return base if not base.startswith(".") else "upload" + base
