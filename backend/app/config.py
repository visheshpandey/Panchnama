"""Central configuration. Everything can be overridden with environment variables."""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("PANCHNAMA_DATA_DIR", ROOT_DIR / "data"))
CASE_DIR = DATA_DIR / "case_files"
UPLOAD_DIR = DATA_DIR / "uploads"
CASE_META = DATA_DIR / "case_meta.json"
AUDIT_FILE = Path(os.getenv("PANCHNAMA_AUDIT_FILE", DATA_DIR / "audit_log.jsonl"))
FRONTEND_DIR = ROOT_DIR / "frontend"

SUPPORTED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".log"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB per file

# Retrieval / answering knobs
TOP_K_CHUNKS = 8
MAX_EVIDENCE = 4
ABSTAIN_COVERAGE = 0.5      # share of key question terms that must appear in evidence
ABSTAIN_MIN_SCORE = 0.12    # minimum evidence relevance score

# Optional LLM synthesis (any OpenAI-compatible endpoint, e.g. Groq, OpenAI, Together)
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
