"""Single shared CaseEngine instance (built once at startup)."""
from __future__ import annotations

from functools import lru_cache

from . import config
from .core.audit import AuditTrail
from .core.engine import CaseEngine


@lru_cache(maxsize=1)
def get_engine() -> CaseEngine:
    engine = CaseEngine()
    engine.audit = AuditTrail(config.AUDIT_FILE)
    engine.audit.record("CASE_LOADED", {"documents": len(engine.docs), "chunks": len(engine.chunks)})
    return engine
