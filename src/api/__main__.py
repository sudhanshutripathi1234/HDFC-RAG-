"""Run the local demo server: python -m src.api"""

from __future__ import annotations

import uvicorn


def main() -> None:
    from src.config import load_config
    from src.rag.llm import resolve_llm

    settings = resolve_llm(load_config())
    if settings:
        print(f"generation: {settings['provider']} / {settings['model']}")
    else:
        print("generation: local (add OPENAI_API_KEY or GROQ_API_KEY to .env)")
    uvicorn.run("src.api.app:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
