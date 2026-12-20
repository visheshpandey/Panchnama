"""Entry point for Vercel, which looks for `app` in a file at the project root."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from app.main import app as panchnama  # noqa: E402

app = panchnama
