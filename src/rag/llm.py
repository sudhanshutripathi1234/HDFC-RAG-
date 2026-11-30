"""OpenAI-compatible chat completion for facts-only answers."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv

from src.config import ROOT

PROVIDERS = {
    "openai": {
        "env": "OPENAI_API_KEY",
        "base_url": "https://api.openai.com/v1",
        "model_key": "openai_model",
        "default_model": "gpt-4o-mini",
    },
    "groq": {
        "env": "GROQ_API_KEY",
        "base_url": "https://api.groq.com/openai/v1",
        "model_key": "groq_model",
        # Free-tier friendly default; override via config generation.groq_model
        "default_model": "openai/gpt-oss-120b",
    },
}


def _key(name: str) -> str:
    return (os.getenv(name) or "").strip()


def resolve_llm(config: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, str]]:
    """Return provider settings when an API key is present, else None."""
    load_dotenv(ROOT / ".env")
    generation = (config or {}).get("generation") or {}
    provider = (generation.get("provider") or "auto").strip().lower()
    openai_key = _key("OPENAI_API_KEY")
    groq_key = _key("GROQ_API_KEY")

    if provider == "auto":
        # Prefer Groq for this project (gpt-oss-120b + free-tier limits).
        if groq_key:
            provider = "groq"
        elif openai_key:
            provider = "openai"
        else:
            return None

    spec = PROVIDERS.get(provider)
    if not spec:
        raise ValueError(f"Unknown generation provider: {provider}")

    api_key = _key(spec["env"])
    if not api_key:
        raise RuntimeError(
            f"Set {spec['env']} in .env to run generation with the {provider} API."
        )

    return {
        "provider": provider,
        "api_key": api_key,
        "base_url": spec["base_url"],
        "model": generation.get(spec["model_key"]) or spec["default_model"],
    }


def complete(
    messages: List[Dict[str, str]],
    config: Optional[Dict[str, Any]] = None,
) -> str:
    settings = resolve_llm(config)
    if not settings:
        raise RuntimeError("No API key configured. Add OPENAI_API_KEY or GROQ_API_KEY to .env.")

    generation = (config or {}).get("generation") or {}
    temperature = float(generation.get("temperature", 0.0))
    # Keep completions tiny: ≤3 sentences + 1 URL + footer (~120–160 tokens).
    max_tokens = int(generation.get("max_tokens", 160))

    url = settings["base_url"].rstrip("/") + "/chat/completions"
    response = httpx.post(
        url,
        headers={"Authorization": f"Bearer {settings['api_key']}"},
        json={
            "model": settings["model"],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": messages,
        },
        timeout=45.0,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return (content or "").strip()
