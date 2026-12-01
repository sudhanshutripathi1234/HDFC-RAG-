# Mutual Fund FAQ Assistant (Facts-Only RAG)

Facts-only FAQ assistant for **5 HDFC Direct Growth** schemes. Answers are grounded in a curated corpus, with exactly one citation and a last-updated footer — never investment advice.

> **Disclaimer:** Facts-only. No investment advice.

---

## Selected AMC & schemes

| Key | Scheme | Source |
| --- | --- | --- |
| `hdfc-mid-cap` | HDFC Mid Cap Fund (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth) |
| `hdfc-small-cap` | HDFC Small Cap Fund (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth) |
| `hdfc-large-cap` | HDFC Large Cap Fund (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth) |
| `hdfc-silver-fof` | HDFC Silver ETF FoF (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth) |
| `hdfc-multi-cap` | HDFC Multi Cap Fund (Direct Growth) | [Groww](https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth) |

MVP scope is frozen at these five schemes.

---

## Deploy (hybrid: UI on Vercel, API on Railway)

| Layer | Host | URL |
| --- | --- | --- |
| **API** (FastAPI + Chroma) | Railway | https://hdfc-rag-production.up.railway.app |
| **UI** (Next.js `frontend/`) | Vercel | https://hdfc-rag-ui.vercel.app |

### Railway (API)

1. Service linked to `sudhanshutripathi1234/HDFC-RAG-`  
2. Set `GROQ_API_KEY` (optional but recommended)  
3. Domain target port must match `$PORT` (currently **8080** on production)  
4. Health: `GET /health` · Chat: `POST /chat`  
5. CORS allows `*.vercel.app` (override with `CORS_ORIGINS`)  
6. Prefer **Dockerfile** builder if Railpack fails  

### Vercel (UI)

1. Root directory: `frontend` · Framework: Next.js  
2. Optional env `API_BASE` (defaults to the Railway production URL)  
3. The page calls same-origin `POST /api/chat`, which proxies to Railway `POST /chat`  
4. Local UI: `cd frontend && npm install && npm run dev`  

The previous static files in `web/` remain for reference. `python -m src.api` still serves the bundled static page for local API checks.

---

## Quick start (install → ingest → API → UI)

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # optional LLM keys; local templates work without keys

# 1) Build / refresh the corpus
python -m src.ingest.cli

# 2) Start the demo API + UI
python -m src.api
```

Open **http://127.0.0.1:8000**.

- `GET /health` — service status and corpus timestamp  
- `POST /chat` — `{ "question": "..." }` → answer, citation, footer, or refusal  
- Requests are **stateless**: questions are not stored

Optional CLI ask (no server):

```bash
python -m src.rag.cli "What is the expense ratio of HDFC Mid Cap Fund Direct Growth?"
```

### LLM keys (optional)

Copy `.env.example` → `.env` and set `GROQ_API_KEY` (preferred: `openai/gpt-oss-120b`) or `OPENAI_API_KEY`. Exact scheme+fact hits use a local template (0 LLM tokens). Without a key, factual answers stay local.

---

## RAG overview

```text
Fetch (HTML) → Parse (JSON facts) → Atomic chunks → Embed (MiniLM) → Chroma
                                      │
User question → Guardrails → Retrieve → Generate / template → Validate → Answer
```

| Stage | What it does |
| --- | --- |
| **Ingest** | Allowlisted Groww pages → structured fields → one chunk per `(scheme, fact_type)` with citation metadata |
| **Guardrails** | Detect PII, advisory, performance, and out-of-scope intents before retrieval |
| **Retrieve** | Exact ID when scheme+fact are known; otherwise prefixed MiniLM search + metadata filters |
| **Generate** | Context-only answer (template or LLM @ temperature 0) |
| **Validate** | ≤3 sentences, exactly 1 URL, `Last updated from sources: <date>`, no advisory phrases |

Supported fact types: expense ratio, exit load, min SIP, lock-in, riskometer, benchmark, category, sub-category, NAV, statement/capital-gains process, factsheet link.

See [`Docs/architecture.md`](Docs/architecture.md) for full design.

---

## Refresh / re-ingest

NAV and expense ratios are time-sensitive.

### GitHub Actions (daily 10:30 AM IST)

Workflow: [`.github/workflows/corpus-refresh.yml`](.github/workflows/corpus-refresh.yml)

| | |
| --- | --- |
| Schedule | **10:30 Asia/Kolkata** → cron `0 5 * * *` (UTC) |
| Steps | fetch → parse → chunk → validate → commit `data/processed/` → push `main` |
| Deploys | Push to `main` triggers **Vercel** (UI) and **Railway** (API). Railway reindexes Chroma from `chunks.json` when the corpus fingerprint changes. |
| Manual run | Actions → **Corpus refresh** → **Run workflow** |

CI skips Chroma (gitignored / local-only). After pulling refreshed processed files locally:

```bash
python -m src.ingest.cli --skip-fetch
```

Requires the repo on GitHub with Actions enabled and write access for `GITHUB_TOKEN` (default on `contents: write`). Keep Vercel and Railway connected to this GitHub repo so scheduled corpus commits auto-redeploy.

### Local refresh

```bash
# Full refresh (re-download HTML → parse → chunk → index)
python -m src.scheduler.refresh

# CI-equivalent locally (no Chroma)
python -m src.scheduler.refresh --ci

# Reuse saved HTML under data/raw/
python -m src.scheduler.refresh --skip-fetch

# Single scheme
python -m src.scheduler.refresh --scheme hdfc-mid-cap

# Freshness / validation only
python -m src.scheduler.refresh --status-only
python -m src.scheduler.refresh --validate-only
```

Equivalent ingest entrypoint: `python -m src.ingest.cli` (same pipeline; refresh adds a freshness summary).

Outputs:

- `data/raw/{scheme_key}/` — HTML snapshots  
- `data/processed/{scheme_key}.json` — parsed fields  
- `data/processed/chunks.json` — 55 atomic fact chunks (5 × 11)  
- `data/processed/refresh_report.json` — CI/local `--ci` validation report (gitignored; uploaded as a workflow artifact)  
- `data/chroma/` — local Chroma vector index 

---

## Quality / golden eval

```bash
pytest tests/test_phase4_golden.py -q
# Full suite
pytest -q
```

The golden suite covers:

- Factual Qs for every scheme × fact type (retrieval Hit@1 + grounded answer format)
- Refusal suite: advisory, performance, PII, out-of-scope, insufficient evidence
- Citation URL + `Last updated from sources:` footer asserts

---

## Privacy & logging

- No login, chat history, or PII collection in the UI/API  
- API does **not** store questions; default logs only length + refusal metadata  
- Optional debug: `CHAT_LOG_QUESTIONS=1` logs a **redacted** question preview (`src/rag/pii.py`)  
- Queries containing PAN / Aadhaar / OTP / email / phone / account refs are refused without echoing identifiers  

---

## Known limitations

- Corpus limited to **5 HDFC Direct Growth** schemes (no multi-AMC, ranking, or return calculators)
- Groww pages may lag AMC factsheets; treat `last_updated` as the corpus as-of date
- NAV and expense ratios go stale without refresh
- No live holdings or portfolio personalization
- LLM path can still drift without validation — the post-validator is mandatory; weak retrieval refuses instead of inventing numbers
- Statement-download answers are generic process text unless a richer official process page is ingested
- Groww pages may be JS-heavy; parser prefers embedded JSON (`__NEXT_DATA__`) with HTML label fallbacks

---

## Docs

- [`Docs/idea.md`](Docs/idea.md) — product context & success criteria  
- [`Docs/architecture.md`](Docs/architecture.md) — technical design  
- [`Docs/implementation-plan.md`](Docs/implementation-plan.md) — phased plan  
