"""Run the local demo server: python -m src.api"""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    from src.config import load_config
    from src.rag.llm import resolve_llm

    settings = resolve_llm(load_config())
    if settings:
        print(f"generation: {settings['provider']} / {settings['model']}")
    else:
        print("generation: local (add OPENAI_API_KEY or GROQ_API_KEY to .env)")
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("src.api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
