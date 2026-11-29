# Architecture: Mutual Fund FAQ Assistant (Facts-Only RAG)

This document defines the technical architecture for building the facts-only mutual fund FAQ assistant described in [`idea.md`](./idea.md). It is the implementation blueprint for a **lightweight, compliance-first RAG** system.

---

## 1. Goals and Non-Goals

### Goals

| Goal | How architecture supports it |
| --- | --- |
| Facts-only answers | Ground every generation on retrieved chunks; refuse when retrieval is weak or intent is advisory |
| Source transparency | Persist `source_url` + `last_updated` on every chunk; force exactly one citation in the answer |
| Lightweight stack | Local or managed vector store, small embedding model, single LLM API, minimal UI |
| Compliance | Intent classifier + response post-validator before anything reaches the user |
| Privacy | Stateless Q&A; no auth, no PII fields, no conversation persistence of personal data |

### Non-Goals

- Portfolio advice, fund ranking, or return forecasting
- Multi-AMC marketplace coverage (MVP = **HDFC**, 5 schemes)
- User accounts, chat history sync, or analytics that store PII
- Real-time trading / order placement

---

## 2. High-Level Architecture

```mermaid
flowchart TB
  subgraph Ingestion["Offline / Batch Ingestion"]
    SRC["Curated sources<br/>Groww scheme pages + optional AMC/AMFI/SEBI"]
    SCRAPE["Fetcher + HTML cleaner"]
    PARSE["Fact extractor / chunker"]
    EMB["Embedding model"]
    VS[("Vector store<br/>+ metadata index")]
    SRC --> SCRAPE --> PARSE --> EMB --> VS
  end

  subgraph Online["Online Query Path"]
    UI["Minimal chat UI"]
    API["API gateway / chat endpoint"]
    GUARD["Intent + PII guardrails"]
    RET["Retriever (top-k + filters)"]
    GEN["LLM generator<br/>facts-only prompt"]
    VAL["Response validator"]
    UI --> API --> GUARD
    GUARD -->|advisory / PII| REFUSE["Refusal template<br/>+ educational link"]
    GUARD -->|factual| RET
    RET --> VS
    RET --> GEN --> VAL --> UI
    VAL -->|fail format/citation| GEN
    REFUSE --> UI
  end
```

**Design principle:** Prefer **retrieval + constrained generation** over free-form LLM knowledge. If the corpus cannot support the claim, refuse or redirect to an official factsheet link.

---

## 3. Recommended Tech Stack (Lightweight)

| Layer | Choice | Rationale |
| --- | --- | --- |
| Language | Python 3.11+ | Strong RAG ecosystem |
| Orchestration | LangChain **or** plain custom pipeline | Keep custom if you want full control of citations/refusals |
| Embeddings | `sentence-transformers` (e.g. `all-MiniLM-L6-v2`) **or** OpenAI `text-embedding-3-small` | Local = free/offline; API = higher quality |
| Vector store | Chroma (local) or FAISS | Zero ops for MVP |
| LLM | OpenAI / Groq / Gemini (small chat model) | Fast, cheap; prompt-constrained |
| Web fetch | `httpx` + `beautifulsoup4` / `trafilatura` | Clean article text from scheme pages |
| API | FastAPI | Simple `/chat` endpoint |
| UI | Streamlit **or** Next.js minimal page | Welcome + 3 examples + disclaimer |
| Config | `.env` + `config.yaml` | Model names, URLs, refusal links |
| Packaging | `uv` / `pip` + `requirements.txt` | Reproducible setup |

> **Note on sources:** `idea.md` lists Groww scheme URLs as the curated corpus while also requiring official AMC/AMFI/SEBI sources. **MVP approach:** ingest the five Groww pages as structured facts, store the Groww URL as primary citation, and optionally enrich with AMC factsheet links in metadata for performance-related redirects.

---

## 4. Repository Layout

```text
RAG/
├── Docs/
│   ├── idea.md
│   ├── idea.txt
│   └── architecture.md
├── data/
│   ├── raw/                 # downloaded HTML / snapshots
│   ├── processed/           # cleaned text + JSON facts
│   └── chroma/              # local vector DB (gitignored)
├── src/
│   ├── ingest/
│   │   ├── fetch.py         # download scheme pages
│   │   ├── clean.py         # HTML → text
│   │   ├── chunk.py         # fact-oriented chunking
│   │   └── index.py         # embed + upsert
│   ├── rag/
│   │   ├── retrieve.py
│   │   ├── generate.py
│   │   ├── prompts.py
│   │   └── pipeline.py      # end-to-end ask()
│   ├── guardrails/
│   │   ├── intent.py        # factual vs advisory vs out-of-scope
│   │   ├── pii.py           # reject PAN/Aadhaar/OTP/etc.
│   │   └── validate.py      # 3 sentences, 1 link, footer
│   ├── api/
│   │   └── main.py          # FastAPI app
│   └── ui/
│       └── app.py           # Streamlit (or frontend/)
├── tests/
│   ├── test_intent.py
│   ├── test_validate.py
│   └── test_retrieval.py
├── .env.example
├── config.yaml
├── requirements.txt
└── README.md
```

---

## 5. Corpus and Data Model

### 5.1 Schemes in scope (MVP)

| Scheme key | Display name | Seed URL |
| --- | --- | --- |
| `hdfc-mid-cap` | HDFC Mid Cap Fund (Direct Growth) | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| `hdfc-small-cap` | HDFC Small Cap Fund (Direct Growth) | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| `hdfc-large-cap` | HDFC Large Cap Fund (Direct Growth) | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| `hdfc-silver-fof` | HDFC Silver ETF FoF (Direct Growth) | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| `hdfc-multi-cap` | HDFC Multi Cap Fund (Direct Growth) | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |

### 5.2 Fact types to extract

Each page should be normalized into **atomic facts** (preferred over long narrative chunks):

| `fact_type` | Example content |
| --- | --- |
| `expense_ratio` | Direct plan expense ratio value + as-of date |
| `exit_load` | Exit load rules / holding period |
| `min_sip` | Minimum SIP amount |
| `lock_in` | ELSS lock-in (N/A for non-ELSS → explicit “not applicable”) |
| `riskometer` | Risk category label |
| `benchmark` | Benchmark index name |
| `category` | Equity / Commodities / … |
| `sub_category` | Large / mid / small / multi / Silver / … |
| `nav` | Latest NAV + as-of date (time-sensitive) |
| `process_docs` | How to get statements / capital gains (generic process text + official link) |
| `factsheet_link` | Official AMC factsheet URL for performance redirects |

### 5.3 Chunk / document schema

```json
{
  "id": "hdfc-mid-cap:expense_ratio:v1",
  "scheme_key": "hdfc-mid-cap",
  "scheme_name": "HDFC Mid Cap Fund (Direct Growth)",
  "amc": "HDFC",
  "fact_type": "expense_ratio",
  "text": "The expense ratio for HDFC Mid Cap Fund Direct Growth is X%.",
  "source_url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
  "official_url": "https://www.hdfcfund.com/...",
  "last_updated": "2026-11-29",
  "retrieved_at": "2026-11-29T10:00:00Z",
  "confidence": "high"
}
```

**Indexing strategy**

1. **Embed prefixed text**, not raw `text` alone: `fact_type: {fact_type} | scheme: {scheme_name} | {text}`. Required because many atomic facts collide across schemes (same SIP / lock-in / riskometer).
2. **Store original `text` as the Chroma document** (generation context stays clean); vectors come from the prefixed string.
3. Store **metadata filters** (`scheme_key`, `fact_type`, `source_url`, `last_updated`, `confidence`) and prefer them at query time when scheme/fact hints are known.
4. Model: `all-MiniLM-L6-v2` + cosine — sized for ~55 short FAQ facts; no need for a larger embedder in MVP.

---

## 6. Ingestion Pipeline (Offline)

```mermaid
sequenceDiagram
  participant Cron as Ingest job
  participant Web as Scheme pages
  participant Clean as Cleaner
  participant Facts as Fact builder
  participant Emb as Embeddings
  participant DB as Vector store

  Cron->>Web: GET each scheme URL
  Web-->>Cron: HTML snapshot
  Cron->>Clean: strip nav/ads/boilerplate
  Clean->>Facts: map sections → fact records
  Facts->>Facts: attach source_url + last_updated
  Facts->>Emb: embed fact texts
  Emb->>DB: upsert by stable id
```

### Steps

1. **Fetch** — Download HTML; save under `data/raw/{scheme_key}/{date}.html` for auditability.
2. **Clean** — Extract main content; drop menus, footers, related-fund widgets.
3. **Parse** — Prefer structured extraction (CSS/XPath labels like “Expense ratio”, “Exit Load”) over blind sliding-window chunking.
4. **Normalize** — Convert numbers/dates to consistent formats; mark missing facts explicitly.
5. **Embed + upsert** — Idempotent IDs so re-ingestion updates without duplicates.
6. **Stamp** — Set `last_updated` from page “as of” date when available; else use fetch date.

### Refresh policy

| Cadence | What |
| --- | --- |
| Weekly (or on-demand) | Re-fetch all 5 schemes |
| On deploy | Full rebuild if schema changes |
| Manual | Force refresh before demos |

---

## 7. Online Query Pipeline

```mermaid
sequenceDiagram
  actor User
  participant UI
  participant API
  participant Guard as Guardrails
  participant Ret as Retriever
  participant LLM as Generator
  participant Val as Validator

  User->>UI: question
  UI->>API: POST /chat {question}
  API->>Guard: intent + PII checks

  alt PII detected
    Guard-->>UI: hard refuse (no storage)
  else Advisory / ranking / returns calc
    Guard-->>UI: polite refuse + AMFI/SEBI link
  else Performance ask
    Guard-->>UI: factsheet-only redirect (no returns calc)
  else Factual
    Guard->>Ret: query + optional scheme filter
    Ret-->>LLM: top-k chunks + metadata
    LLM->>Val: draft answer
    alt Validation fail
      Val->>LLM: repair / regenerate once
    end
    Val-->>UI: final answer (≤3 sentences, 1 cite, footer)
  end
```

### 7.1 Guardrails (pre-retrieval)

| Check | Behavior |
| --- | --- |
| PII patterns (PAN, Aadhaar, OTP, phone, email, account #) | Immediate refuse; **do not log raw input** |
| Advisory intent (“should I”, “better fund”, “recommend”) | Refusal template + educational link |
| Performance / comparison | Do not compute; return official factsheet link only |
| Out of corpus (other AMC / crypto / insurance) | Refuse as out of scope |

**Intent classification options (pick one):**

1. **Rules + keywords** (fastest, good for MVP)
2. **Small LLM classifier** with JSON label: `factual | advisory | performance | pii | oos`
3. Hybrid: rules first, LLM only on ambiguous cases

### 7.2 Retrieval

1. Optional **scheme entity resolution** (“mid cap HDFC” → `hdfc-mid-cap`).
2. Optional **fact_type hint** (“expense ratio” → filter `fact_type=expense_ratio`).
3. Dense similarity search, `top_k = 3–5`.
4. Drop results below a score threshold → “insufficient evidence” refusal.
5. Pass winning chunk’s `source_url` and `last_updated` to the generator as **mandatory citation fields**.

### 7.3 Generation

System prompt rules (must be enforced in `prompts.py`):

- Answer **only** from provided context.
- Max **3 sentences**.
- Include **exactly one** URL citation (the provided `source_url`).
- End with footer: `Last updated from sources: <date>`.
- No opinions, hedges that sound like advice, or invented numbers.
- If context is incomplete → say you don’t have that fact and suggest checking the source page.

### 7.4 Response validation (post-generation)

Automated checks before UI render:

| Rule | Fail action |
| --- | --- |
| Sentence count ≤ 3 | Truncate or regenerate |
| Exactly one `http(s)` link | Inject citation from retrieved metadata or regenerate |
| Footer present with date | Append from chunk `last_updated` |
| Banned phrases (“you should invest”, “best fund”, …) | Force refusal path |
| Numbers not present in retrieved context | Regenerate or refuse |

Final API payload:

```json
{
  "answer": "…",
  "citation": "https://groww.in/mutual-funds/...",
  "last_updated": "2026-11-29",
  "refused": false,
  "refusal_reason": null
}
```

---

## 8. Refusal and Educational Links

| Scenario | User-facing behavior |
| --- | --- |
| Advisory | Polite refusal; remind facts-only; link AMFI investor education or SEBI investor resources |
| Ranking / “which is better” | Same as advisory; no side-by-side scoring |
| Returns / performance | Point to official AMC factsheet URL only |
| PII in query | Refuse; ask to remove personal identifiers; do not echo PII back |
| Unknown scheme / missing fact | Say data not in corpus; cite closest official page if any |

Suggested educational anchors (configure in `config.yaml`):

- AMFI: https://www.amfiindia.com/
- SEBI investor education: https://investor.sebi.gov.in/

---

## 9. API Design

### `POST /chat`

**Request**

```json
{ "question": "What is the expense ratio of HDFC Mid Cap Fund Direct Growth?" }
```

**Response (success)**

```json
{
  "answer": "The expense ratio for HDFC Mid Cap Fund Direct Growth is X%. Source: https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth\nLast updated from sources: 2026-11-29",
  "refused": false
}
```

**Response (refusal)**

```json
{
  "answer": "I can only share facts from official sources and cannot give investment advice. Learn more at https://investor.sebi.gov.in/\nLast updated from sources: 2026-11-29",
  "refused": true,
  "refusal_reason": "advisory"
}
```

### `GET /health`

Returns service status + corpus build timestamp.

### Privacy note

- Do **not** persist questions/answers that may contain PII.
- If logging for debugging, redact with `pii.py` before write, or disable request logging in production.

---

## 10. User Interface

Minimal single-page experience:

1. **Welcome message** — what the assistant can/cannot do
2. **Disclaimer** (always visible): `Facts-only. No investment advice.`
3. **Three example questions**, e.g.:
   - What is the expense ratio of HDFC Large Cap Fund Direct Growth?
   - What is the exit load for HDFC Small Cap Fund?
   - What is the riskometer category of HDFC Multi Cap Fund?
4. **Input box** + answer panel showing citation and footer clearly

No login. No profile. No file upload of KYC documents.

---

## 11. Prompting Architecture

Separate prompt templates:

| Template | Purpose |
| --- | --- |
| `INTENT_PROMPT` | Classify user message |
| `ANSWER_PROMPT` | Facts-only grounded answer |
| `REPAIR_PROMPT` | Fix format/citation failures |
| `REFUSAL_PROMPT` | Optional polish for refusal wording (or use static templates) |

**ANSWER_PROMPT contract (conceptual):**

```text
You are a facts-only mutual fund FAQ assistant.
Use ONLY the CONTEXT facts.
Max 3 sentences.
Cite exactly one URL from CONTEXT.source_url.
End with: Last updated from sources: {last_updated}
Never give advice, comparisons, or calculated returns.
If CONTEXT is insufficient, say so and do not invent facts.
```

---

## 12. Evaluation and Success Metrics

Aligned with `idea.md` success criteria:

| Criterion | Test approach |
| --- | --- |
| Accurate factual retrieval | Golden Q&A set per scheme × fact_type (expense, exit load, SIP, risk, benchmark) |
| Facts-only adherence | Advisory prompt suite must all refuse |
| Valid citations | Assert exactly one URL and it matches retrieved `source_url` |
| Refusal quality | Snapshot tests for polite wording + educational link |
| UX | Manual checklist: welcome, 3 examples, disclaimer visible |

Additional quality gates:

- Retrieval Hit@1 / Hit@3 on golden questions
- Faithfulness: answer numbers ⊆ context
- Latency budget: e.g. p95 &lt; 5s for demo hardware

---

## 13. Security, Privacy, Compliance

| Control | Implementation |
| --- | --- |
| No PII storage | Stateless API; redact logs |
| Input filtering | Regex + validators for PAN/Aadhaar/OTP/phone/email |
| Output filtering | Banned advisory phrases; citation required |
| Source trust | Ingest only allowlisted URLs from `config.yaml` |
| Secrets | API keys in `.env` only; never commit |
| Disclaimer | Hardcoded in UI and optionally appended by API |

---

## 14. Implementation Phases

### Phase 0 — Foundations

- Repo layout, `config.yaml`, `.env.example`, README skeleton
- Allowlisted URLs + disclaimer copy

### Phase 1 — Ingestion MVP

- Fetch/clean 5 Groww pages
- Build fact JSON + Chroma/FAISS index
- Smoke-test retrieval for expense ratio / exit load / SIP

### Phase 2 — RAG + Guardrails

- Intent classifier + PII guard
- Generate + validate (3 sentences, 1 cite, footer)
- Refusal paths for advice / performance / OOS

### Phase 3 — API + UI

- FastAPI `/chat` + Streamlit (or web) UI
- Welcome, examples, disclaimer

### Phase 4 — Hardening

- Golden eval set + CI tests
- Re-ingest script + `last_updated` freshness
- Known limitations documented in README

---

## 15. Known Limitations (to document in README)

- Corpus limited to **5 HDFC Direct Growth** schemes
- Groww pages may lag behind AMC factsheets; treat `last_updated` honestly
- NAV and expense ratios are time-sensitive; weekly refresh may be stale
- No live holdings / portfolio personalization
- LLM may still hallucinate without strong validation — validator is mandatory
- Statement-download “process” answers may be generic unless an official process page is ingested

---

## 16. Configuration Sketch

```yaml
# config.yaml
amc: HDFC
schemes:
  - key: hdfc-mid-cap
    url: https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth
  - key: hdfc-small-cap
    url: https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth
  - key: hdfc-large-cap
    url: https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth
  - key: hdfc-silver-fof
    url: https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth
  - key: hdfc-multi-cap
    url: https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth

retrieval:
  top_k: 4
  min_score: 0.35

generation:
  max_sentences: 3
  temperature: 0.0

education_links:
  amfi: https://www.amfiindia.com/
  sebi: https://investor.sebi.gov.in/

disclaimer: "Facts-only. No investment advice."
```

---

## 17. Architecture Decision Records (short)

| Decision | Choice | Why |
| --- | --- | --- |
| RAG over fine-tuning | RAG | Small corpus, need citations, frequent fact updates |
| Fact chunks over paragraph chunks | Atomic facts | Matches FAQ queries and 3-sentence answers |
| Pre + post guardrails | Both | Intent refusal before LLM; format/compliance after |
| Local vector DB | Chroma/FAISS | Lightweight, no managed DB for MVP |
| Single citation | Enforced in validator | Matches product requirement exactly |
| Stateless chat | No DB for messages | Privacy constraint |

---

## 18. End-to-End Mental Model

```text
Allowlisted pages
    → atomic facts with URL + date
    → embeddings in local vector store
User question
    → PII/intent gates
    → retrieve best facts
    → constrained LLM answer
    → validate shape & citation
    → show answer + disclaimer UI
```

This keeps the product aligned with the core idea: **accuracy and compliance over open-ended intelligence**.
