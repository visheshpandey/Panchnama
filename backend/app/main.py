"""Panchnama - FastAPI entry point. Serves the API and the static frontend.

Run:  uvicorn app.main:app --reload --app-dir backend
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .api.routes import router
from .state import get_engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_engine()  # read the case files before the first request
    yield


app = FastAPI(title="Panchnama", version="1.0.0", lifespan=lifespan,
              description="Ask questions across case evidence. Every answer cited, or abstained.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


class FreshStaticFiles(StaticFiles):
    """Make browsers check for a newer file each time, so an update never mixes old and new scripts."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/assets", FreshStaticFiles(directory=config.FRONTEND_DIR / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(config.FRONTEND_DIR / "index.html", headers={"Cache-Control": "no-cache"})
