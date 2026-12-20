"""REST API. All routes are under /api and return JSON (the brief also as Markdown)."""
from __future__ import annotations

import hashlib
import time

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from .. import config
from ..state import get_engine

router = APIRouter(prefix="/api")


class AskBody(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    use_llm: bool = True


class BriefBody(BaseModel):
    pins: list[dict] = []
    analyst: str = "Analyst"


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/case")
def case():
    e = get_engine()
    return {"meta": {k: v for k, v in e.meta.items() if k != "entities"}, "stats": e.stats()}


@router.post("/ask")
def ask(body: AskBody):
    e = get_engine()
    t0 = time.perf_counter()
    result = e.ask(body.question.strip(), use_llm=body.use_llm)
    result["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    digest = hashlib.sha256(result["answer"].encode()).hexdigest()
    entry = e.audit.record("ASK", {"question": body.question, "status": result["status"],
                                   "confidence": result["confidence"], "answer_sha256": digest,
                                   "cited": [x["citation"] for x in result["evidence"]]})
    result["audit_seq"] = entry["seq"]
    return result


@router.get("/search")
def search(q: str, k: int = 10):
    return get_engine().search(q, k=min(k, 30))


@router.get("/documents")
def documents():
    return [d.summary() for d in get_engine().docs]


@router.get("/documents/{doc_id}")
def document(doc_id: str):
    e = get_engine()
    d = e.doc_by_id.get(doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    return {**d.summary(), "lines": d.lines,
            "chunks": [{"chunk_id": c.chunk_id, "start_line": c.start_line, "end_line": c.end_line} for c in d.chunks]}


@router.post("/documents")
async def upload(files: list[UploadFile] = File(...)):
    e = get_engine()
    saved = []
    for f in files:
        name = e.safe_filename(f.filename or "upload.txt")
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in config.SUPPORTED_EXTENSIONS:
            raise HTTPException(400, f"{name}: unsupported type. Use {', '.join(sorted(config.SUPPORTED_EXTENSIONS))}")
        data = await f.read()
        if len(data) > config.MAX_UPLOAD_BYTES:
            raise HTTPException(400, f"{name}: larger than 2 MB")
        path = config.UPLOAD_DIR / f"up_{int(time.time())}_{name}"
        path.write_bytes(data)
        saved.append({"filename": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    e.rebuild()
    for s in saved:
        e.audit.record("UPLOAD", s)
    return {"uploaded": saved, "stats": e.stats()}


@router.get("/timeline")
def timeline():
    return get_engine().timeline


@router.get("/contradictions")
def contradictions():
    return get_engine().contradictions


@router.get("/entities")
def entities():
    return get_engine().entity_index()


@router.get("/entities/{name}")
def entity(name: str):
    p = get_engine().entity_profile(name)
    if not p:
        raise HTTPException(404, "Entity not found")
    return p


@router.get("/identities")
def identities():
    return get_engine().identities


@router.get("/graph")
def graph():
    return get_engine().graph()


@router.get("/integrity")
def integrity():
    e = get_engine()
    rows = e.integrity()
    e.audit.record("VERIFY_INTEGRITY", {"documents": len(rows), "intact": sum(r["intact"] for r in rows)})
    return rows


@router.get("/audit")
def audit():
    e = get_engine()
    return {"entries": e.audit.entries()[-200:][::-1], "verify": e.audit.verify()}


@router.post("/brief", response_class=PlainTextResponse)
def brief(body: BriefBody):
    from ..core.report import build_brief
    e = get_engine()
    e.audit.record("EXPORT_BRIEF", {"pins": len(body.pins)})
    return build_brief(e, body.pins, body.analyst)
