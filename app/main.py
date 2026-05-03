from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.ai import router as ai_router
from app.api.database import router as database_router
from app.api.health import router as health_router
from app.api.policies import router as policies_router
from app.api.prompts import router as prompts_router
from app.api.scans import router as scans_router
from app.services.scan_store import scan_store


app = FastAPI(
    title="Agentic Policy-Aligned Compliance & Masking MVP",
    version="0.1.0",
)

app.include_router(health_router)
app.include_router(scans_router)
app.include_router(policies_router)
app.include_router(prompts_router)
app.include_router(database_router)
app.include_router(ai_router)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def mark_interrupted_scans() -> None:
    scan_store.backfill_scan_labels()
    scan_store.mark_interrupted_scans()


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
