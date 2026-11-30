"""FastAPI surface for the facts-only mutual fund assistant."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from src.config import load_config, resolve_path
from src.rag.pipeline import ask
from src.rag.pii import redact_pii

STATIC_DIR = Path(__file__).resolve().parent / "static"
logger = logging.getLogger("mf_faq.api")

app = FastAPI(title="Mutual Fund FAQ Assistant", docs_url="/docs")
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


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
