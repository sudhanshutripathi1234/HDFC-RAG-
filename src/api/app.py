"""FastAPI surface for the facts-only mutual fund assistant."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from src.config import load_config, resolve_path
from src.rag.pipeline import ask
from src.rag.pii import redact_pii
from src.scheduler.refresh import chunks_fingerprint

STATIC_DIR = Path(__file__).resolve().parent / "static"
logger = logging.getLogger("mf_faq.api")


def _cors_origins() -> List[str]:
    """Allow Vercel UI origins; override with comma-separated CORS_ORIGINS."""
    raw = (os.getenv("CORS_ORIGINS") or "").strip()
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    return [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
        "https://*.vercel.app",
    ]


def _ensure_vector_index() -> None:
    """Build/refresh Chroma from chunks.json (Railway disk is ephemeral or may be stale)."""
    from src.ingest.index import get_collection, index_chunks

    cfg = load_config()
    chunks_path = resolve_path(cfg["paths"]["chunks_path"])
    if not chunks_path.exists():
        raise RuntimeError(f"Missing corpus chunks at {chunks_path}")

    chroma_dir = resolve_path(cfg["paths"]["chroma_dir"])
    marker = chroma_dir / ".chunks_sha256"
    fingerprint = chunks_fingerprint(chunks_path)

    _, collection = get_collection(cfg)
    count = collection.count()
    expected = len(cfg.get("schemes", [])) * 11
    marker_ok = marker.exists() and marker.read_text(encoding="utf-8").strip() == fingerprint
    if count < expected or not marker_ok:
        reason = "empty/incomplete" if count < expected else "corpus fingerprint changed"
        logger.info("chroma %s (%s/%s) — indexing from chunks.json", reason, count, expected)
        index_chunks(config=cfg)
        chroma_dir.mkdir(parents=True, exist_ok=True)
        marker.write_text(fingerprint, encoding="utf-8")
    else:
        logger.info("chroma ready (%s vectors, fingerprint match)", count)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ensure_vector_index()
    yield


app = FastAPI(title="Mutual Fund FAQ Assistant", docs_url="/docs", lifespan=lifespan)
# Starlette matches exact origins; wildcard Vercel previews use regex allowlist below.
_origins = [o for o in _cors_origins() if "*" not in o]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins or ["*"],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question is required.")
        return cleaned


class ChatResponse(BaseModel):
    answer: str
    refused: bool
    refusal_reason: Optional[str] = None
    citation: Optional[str] = None
    last_updated: Optional[str] = None


def _corpus_updated() -> Optional[str]:
    cfg = load_config()
    path = resolve_path(cfg["paths"]["chunks_path"])
    if not path.exists():
        return None
    stamp = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return stamp.isoformat()


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "corpus_updated": _corpus_updated(),
    }


@app.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest) -> ChatResponse:
    # Stateless: never persist questions. Default logs omit the question body;
    # set CHAT_LOG_QUESTIONS=1 only for local debug (always redacted).
    payload = ask(body.question)
    if os.getenv("CHAT_LOG_QUESTIONS") == "1":
        logger.info(
            "chat redacted_q=%r refused=%s reason=%s",
            redact_pii(body.question)[:200],
            payload["refused"],
            payload.get("refusal_reason"),
        )
    else:
        logger.info(
            "chat q_len=%d refused=%s reason=%s",
            len(body.question),
            payload["refused"],
            payload.get("refusal_reason"),
        )
    return ChatResponse(**payload)


@app.get("/config.js")
def config_js() -> FileResponse:
    return FileResponse(STATIC_DIR / "config.js", media_type="application/javascript")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
