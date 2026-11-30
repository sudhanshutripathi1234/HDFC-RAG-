"""Phase 3 API tests: health, chat contract, and UI shell."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.app import app

client = TestClient(app)


def test_health_returns_status_and_corpus_timestamp():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["corpus_updated"]


def test_ui_shows_disclaimer_welcome_and_examples():
    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert "Facts-only. No investment advice." in html
    assert "HDFC MF Facts" in html
    assert "exit load for HDFC Mid Cap Fund Direct Growth" in html
    assert "benchmark of HDFC Silver ETF FoF Direct Growth" in html
    assert "minimum SIP for HDFC Large Cap Fund Direct Growth" in html
    assert "/chat" in html


def test_chat_factual_contract():
    response = client.post(
        "/chat",
        json={"question": "What is the expense ratio of HDFC Mid Cap Fund Direct Growth?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["refused"] is False
    assert body["refusal_reason"] is None
    assert "0.73%" in body["answer"]
    assert body["citation"].startswith("https://")
    assert body["last_updated"]


def test_chat_advisory_refuses():
    response = client.post("/chat", json={"question": "Which HDFC fund is better for me?"})
    assert response.status_code == 200
    body = response.json()
    assert body["refused"] is True
    assert body["refusal_reason"] == "advisory"
    assert "cannot recommend" in body["answer"].lower()


def test_chat_rejects_empty_question():
    response = client.post("/chat", json={"question": "   "})
    assert response.status_code == 422
