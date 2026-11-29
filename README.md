# Mutual Fund FAQ Assistant (Facts-Only RAG)

Facts-only FAQ assistant for **HDFC** mutual fund schemes. Answers are grounded in a curated corpus, with citations and no investment advice.

> **Disclaimer:** Facts-only. No investment advice.

## Selected AMC & schemes

| Key | Scheme | Source |
| --- | --- | --- |
| `hdfc-mid-cap` | HDFC Mid Cap Fund (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth) |
| `hdfc-small-cap` | HDFC Small Cap Fund (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth) |
| `hdfc-large-cap` | HDFC Large Cap Fund (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth) |
| `hdfc-silver-fof` | HDFC Silver ETF FoF (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth) |
| `hdfc-multi-cap` | HDFC Multi Cap Fund (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth) |

## Setup

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

## Phase 1 — Build the corpus

Run the full ingest pipeline (fetch → parse → chunk → index):

```bash
python -m src.ingest.cli
```

Useful flags:

```bash
python -m src.ingest.cli --skip-fetch   # reuse saved HTML
python -m src.ingest.cli --scheme hdfc-mid-cap
```

Outputs:

- `data/raw/{scheme_key}/` — HTML snapshots
- `data/processed/{scheme_key}.json` — parsed fields
- `data/processed/chunks.json` — atomic fact chunks
- `data/chroma/` — local Chroma vector index

## Architecture (overview)

See [`Docs/architecture.md`](Docs/architecture.md). Ingest builds **atomic fact chunks** (expense ratio, exit load, SIP, etc.) into a local vector store for later RAG (Phase 2+).

## Known limitations

- Corpus limited to 5 HDFC Direct Growth schemes
- Page data can lag AMC factsheets; `last_updated` reflects fetch/parse time when page date is missing
- Groww pages may be JS-heavy; parser uses embedded JSON (`__NEXT_DATA__`) when present, with HTML label fallbacks

## Docs

- [`Docs/idea.md`](Docs/idea.md) — product context
- [`Docs/architecture.md`](Docs/architecture.md) — technical design
- [`Docs/implementation-plan.md`](Docs/implementation-plan.md) — phased plan
