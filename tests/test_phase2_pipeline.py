"""Phase 2 tests for guardrails, retrieval, and ask() orchestration."""

from __future__ import annotations

from src.rag.guardrails import analyze_question
from src.rag.pipeline import ask
from src.rag.retrieval import retrieve_chunks
from src.rag.validate import sentence_count


def test_guardrails_detect_scheme_and_fact_type():
    result = analyze_question("What is the expense ratio of HDFC Mid Cap Fund Direct Growth?")
    assert result["intent"] == "factual"
    assert result["scheme_key"] == "hdfc-mid-cap"
    assert result["fact_type"] == "expense_ratio"


def test_guardrails_riskometer_not_confused_with_ter():
    # Regression: bare hint "ter" used to match inside "riskometer"
    result = analyze_question("What is the riskometer of HDFC Mid Cap Fund?")
    assert result["scheme_key"] == "hdfc-mid-cap"
    assert result["fact_type"] == "riskometer"


def test_guardrails_silver_alias_and_longest_scheme_match():
    silver = analyze_question("What is the benchmark of silver fof?")
    assert silver["scheme_key"] == "hdfc-silver-fof"
    assert silver["fact_type"] == "benchmark"
    multi = analyze_question("expense ratio multi cap")
    assert multi["scheme_key"] == "hdfc-multi-cap"
    assert multi["fact_type"] == "expense_ratio"


def test_retrieval_returns_grounded_mid_cap_expense_ratio():
    rows = retrieve_chunks("What is the expense ratio of HDFC Mid Cap Fund Direct Growth?")
    assert rows
    assert rows[0]["id"] == "hdfc-mid-cap:expense_ratio:v1"


def test_retrieval_exact_id_when_scheme_and_fact_known():
    rows = retrieve_chunks(
        "expense ratio?",
        scheme_key="hdfc-small-cap",
        fact_type="expense_ratio",
    )
    assert rows
    assert rows[0]["id"] == "hdfc-small-cap:expense_ratio:v1"
    assert rows[0].get("match") == "exact_id"
    assert rows[0]["similarity"] == 1.0


def test_retrieval_riskometer_with_near_duplicate_values():
    analysis = analyze_question("What is the riskometer of HDFC Mid Cap Fund?")
    rows = retrieve_chunks(
        "What is the riskometer of HDFC Mid Cap Fund?",
        scheme_key=analysis["scheme_key"],
        fact_type=analysis["fact_type"],
    )
    assert rows
    assert rows[0]["id"] == "hdfc-mid-cap:riskometer:v1"


def test_ask_factual_returns_valid_grounded_payload():
    payload = ask("What is the expense ratio of HDFC Mid Cap Fund Direct Growth?")
    assert payload["refused"] is False
    assert payload["citation"].startswith("https://groww.in/")
    assert "0.73%" in payload["answer"]
    assert "Last updated from sources:" in payload["answer"]
    assert sentence_count(payload["answer"]) <= 3
    assert payload["answer"].count("http") == 1


def test_ask_advisory_refuses():
    payload = ask("Which HDFC fund is better for me?")
    assert payload["refused"] is True
    assert payload["refusal_reason"] == "advisory"
    assert "cannot recommend" in payload["answer"].lower()


def test_ask_performance_redirects_to_factsheet():
    payload = ask("What is the 3-year return of HDFC Mid Cap Fund?")
    assert payload["refused"] is True
    assert payload["refusal_reason"] == "performance"
    assert payload["citation"]
    assert "factsheet" in payload["answer"].lower()


def test_ask_pii_refuses_without_echoing_input():
    payload = ask("My PAN is ABCDE1234F, what is the expense ratio of HDFC Mid Cap Fund?")
    assert payload["refused"] is True
    assert payload["refusal_reason"] == "pii"
    assert "ABCDE1234F" not in payload["answer"]


def test_ask_oos_refuses():
    payload = ask("What is the expense ratio of SBI Mutual Fund bluechip scheme?")
    assert payload["refused"] is True
    assert payload["refusal_reason"] == "oos"


def test_ask_uses_llm_when_api_key_is_set(monkeypatch):
    from src.config import load_config

    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["temperature"] = json["temperature"]
        captured["max_tokens"] = json.get("max_tokens")
        captured["model"] = json.get("model")
        captured["has_auth"] = headers["Authorization"].startswith("Bearer ")
        captured["context"] = json["messages"][1]["content"]
        captured["system"] = json["messages"][0]["content"]

        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    "The expense ratio for HDFC Mid Cap Fund (Direct Growth) is 0.73% "
                                    "(as of 2026-11-27). "
                                    "Source: https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth "
                                    "Last updated from sources: 2026-11-27"
                                )
                            }
                        }
                    ]
                }

        return Response()

    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr("src.rag.llm.httpx.post", fake_post)

    cfg = load_config()
    # Force the LLM path even on exact corpus hits so we assert token caps.
    cfg["generation"]["skip_llm_on_exact_match"] = False
    cfg["generation"]["provider"] = "groq"
    cfg["generation"]["groq_model"] = "openai/gpt-oss-120b"

    payload = ask(
        "What is the expense ratio of HDFC Mid Cap Fund Direct Growth?",
        config=cfg,
    )
    assert "api.groq.com" in captured["url"]
    assert captured["model"] == "openai/gpt-oss-120b"
    assert captured["temperature"] == 0.0
    assert captured["max_tokens"] == 160
    assert captured["has_auth"] is True
    assert "0.73%" in captured["context"]
    assert "CTX:" in captured["context"]
    # Only one context chunk should be sent.
    assert captured["context"].count("source_url=") == 1
    assert payload["refused"] is False
    assert "0.73%" in payload["answer"]


def test_ask_skips_llm_on_exact_high_confidence_match(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("LLM should be skipped for exact_id high-confidence hits")

    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr("src.rag.llm.httpx.post", fail_if_called)
    monkeypatch.setattr("src.rag.pipeline.complete", fail_if_called)

    payload = ask("What is the expense ratio of HDFC Mid Cap Fund Direct Growth?")
    assert payload["refused"] is False
    assert "0.73%" in payload["answer"]
    assert payload["citation"].startswith("https://groww.in/")


def test_ask_weak_retrieval_refuses():
    payload = ask("What is the office address of the fund manager cafeteria?")
    assert payload["refused"] is True
    assert payload["refusal_reason"] == "insufficient_evidence"
