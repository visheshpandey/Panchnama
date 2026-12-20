"""Core behaviour tests: run with `pytest -q` from the project root."""
import pytest

from app.core.audit import AuditTrail
from app.core.engine import CaseEngine
from app.core.timeparse import find_times


@pytest.fixture(scope="module")
def engine():
    return CaseEngine()


def test_loads_all_formats(engine):
    fmts = {d.fmt for d in engine.docs}
    assert {"Text", "CSV", "JSON"} <= fmts
    assert len(engine.docs) == 12


def test_answer_is_cited(engine):
    r = engine.ask("Who owns the white van?", use_llm=False)
    assert r["status"] == "answered"
    assert any("Orion Traders" in e["sentence"] for e in r["evidence"])
    assert all(e["citation"].startswith("D") for e in r["evidence"])


def test_time_question_finds_tower_record(engine):
    r = engine.ask("Where was Karan Mehta at 11:47 PM on 14 November?", use_llm=False)
    assert r["evidence"][0]["doc_id"] == "D08"  # call record at 23:47
    assert r["conflicts"], "alibi conflict should be surfaced with the answer"


def test_abstains_when_evidence_missing(engine):
    r = engine.ask("Was a weapon used during the burglary?", use_llm=False)
    assert r["status"] == "abstained"
    assert "weapon" in r["missing_terms"]
    assert r["confidence"] == 0


def test_identity_resolution(engine):
    owners = engine.extractor.phone_owner
    assert owners["+91-90000-11223"] == "Karan Mehta"
    assert owners["+91-90000-77889"] == "Imran Sheikh"


def test_contradictions_found(engine):
    types = {c["type"] for c in engine.contradictions}
    assert {"ALIBI", "DENIAL", "QUANTITY", "VEHICLE", "HEADCOUNT"} <= types


def test_timestamp_normalisation():
    cases = {
        "16-Nov-2026 1015 hrs": "2026-11-16T10:15:00",
        "Nov 15, 2026 at 11:05 am": "2026-11-15T11:05:00",
        "14/11/2026 23:47": "2026-11-14T23:47:00",
        "2026-11-16T15:00:00+05:30": "2026-11-16T15:00:00",
    }
    for text, iso in cases.items():
        assert find_times(text)[0].dt.isoformat() == iso


def test_audit_chain_detects_tampering(tmp_path):
    trail = AuditTrail(tmp_path / "audit.jsonl")
    for i in range(3):
        trail.record("ASK", {"q": f"question {i}"})
    assert trail.verify()["valid"]
    lines = (tmp_path / "audit.jsonl").read_text().splitlines()
    lines[1] = lines[1].replace("question 1", "edited")
    (tmp_path / "audit.jsonl").write_text("\n".join(lines) + "\n")
    v = trail.verify()
    assert not v["valid"] and v["broken_at"] == 2


def test_integrity_hashes(engine):
    assert all(r["intact"] for r in engine.integrity())
