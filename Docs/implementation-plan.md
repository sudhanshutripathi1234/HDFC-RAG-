# Implementation Plan: Mutual Fund FAQ Assistant

Compressed, phase-wise plan for the facts-only RAG product in [`idea.md`](./idea.md). Technical detail lives in [`architecture.md`](./architecture.md).

---

## Product Constraints (non-negotiable)

| Constraint | Requirement |
| --- | --- |
| Scope | 5 HDFC Direct Growth schemes (Groww seed URLs) |
| Answers | ≤ 3 sentences + exactly 1 citation + `Last updated from sources: <date>` |
| Behavior | Facts only — refuse advice, rankings, return calculations |
| Privacy | No PAN / Aadhaar / accounts / OTPs / email / phone |
| UI | Welcome + 3 example questions + disclaimer: `Facts-only. No investment advice.` |
| Deliverable | README (setup, schemes, RAG overview, limitations) |

---

## Phase Map

| Phase | Name | Builds | Exit gate |
| --- | --- | --- | --- |
| **1** | Foundation & Corpus | Repo, config, ingest, vector index | 5 schemes indexed with citable facts |
| **2** | RAG Pipeline | Guardrails + retrieve + generate + validate | Compliant answers + correct refusals |
| **3** | Product Surface | API + minimal UI | End-to-end demo from the UI |
| **4** | Quality & Ship | Eval suite + README + polish | Golden tests pass; README complete |

```text
Phase 1 ──► Phase 2 ──► Phase 3 ──► Phase 4
 Corpus      Pipeline     API/UI      Eval/Docs
```

---

## Phase 1 — Foundation & Corpus

**Goal:** Project runs locally and the 5 schemes are stored as atomic, citable facts.

### Workstreams

| # | Workstream | Tasks |
| --- | --- | --- |
| 1.1 | Repo setup | Folder layout (`src/`, `data/`, `tests/`); `requirements.txt`; `.gitignore`; `.env.example` |
| 1.2 | Config | `config.yaml`: scheme URLs, disclaimer, AMFI/SEBI links, retrieval defaults |
| 1.3 | Fetch | Download allowlisted scheme pages; save HTML snapshots under `data/raw/{scheme_key}/` |
| 1.4 | Parser | Parse HTML → structured fields (CSS/XPath or label matching); map page sections to fact types; normalize values/dates; write `data/processed/{scheme_key}.json` |
| 1.5 | Chunking (atomic facts) | Template each parsed field into one typed chunk (`{scheme_key}:{fact_type}:v1`); target ≤~50 words from observed `data/processed/` sizes; attach citation metadata |
| 1.6 | Embed & index | Prefixed embed text → MiniLM vectors; store display `text`; upsert Chroma with metadata filters |
| 1.7 | CLI | One command to run fetch → parse → chunk → index |

### Pipeline order

```text
Fetch (HTML) → Parser (structured JSON) → Chunking (atomic facts) → Embed & index
```

### Parser outputs (per scheme)

| Field | Example |
| --- | --- |
| `expense_ratio` | Direct-plan % + as-of date (e.g. `0.73% (as of 2026-11-27)`) |
| `exit_load` | Rules / holding period text |
| `min_sip` | Minimum SIP amount |
| `lock_in` | ELSS lock-in or explicit N/A |
| `riskometer` | Risk category label |
| `benchmark` | Benchmark index name |
| `category` | Equity / Commodities / … |
| `sub_category` | Mid Cap / Large Cap / Silver / … |
| `nav` | Latest NAV + as-of date |
| `process_docs` | Statements / capital-gains process text + link |
| `factsheet_link` | Official AMC factsheet URL |

Missing labels → mark `null` / `N/A` in JSON (do not invent values).

### Chunking strategy (from `data/processed/`)

Evidence from the current corpus (5 scheme JSONs → `chunks.json`):

| Metric | Observed |
| --- | --- |
| Schemes × fact types | 5 × 11 = **55 chunks** |
| Field coverage | **100%** of the 11 `fields` present on current Groww pages |
| Chunk size | typically **≤ ~50 words** / **≤ ~350 chars** (`process_docs` is the long outlier) |
| Typical shape | **1 template sentence** wrapping `raw_value` |
| Dated facts | `expense_ratio` and `nav` include `(as of YYYY-MM-DD)` in the value |
| Confidence | `high` when `raw_value` present; `low` + “not available” text when missing |

| Rule | Detail |
| --- | --- |
| Input | Parsed scheme JSON (`data/processed/{scheme_key}.json`) — **not** raw HTML |
| Style | **Atomic fact chunking** (one typed fact = one chunk). Do **not** use sliding-window / fixed-token splits — values are short scalars or 1–2 sentence rules |
| Unit | One chunk per `(scheme_key, fact_type)` via stable ID `{scheme_key}:{fact_type}:v1` (upsert in place on re-ingest) |
| Text | Sentence template + `raw_value` (keeps scheme name in the embedding text for recall) |
| Size target | Prefer **≤ ~50 words / ≤ ~350 chars**. Cap at 3 sentences to align with answer format |
| Metadata | Required: `scheme_key`, `scheme_name`, `fact_type`, `source_url`, `last_updated`, `confidence`, `raw_value`. Optional: `official_url`, `retrieved_at` |
| Missing fields | If parser leaves a field empty → emit explicit “not available” chunk with `confidence: low` (do not drop silently) |

**Why this works for this corpus:** Groww-parsed fields are already atomic (e.g. `0.73% (as of …)`, `₹100`, `Very High`). Token/overlap chunking would split nothing useful and would hurt citation precision.

### Embedding strategy (from `data/processed/chunks.json`)

Evidence from the current **55** chunks:

| Observation | Implication |
| --- | --- |
| Very short texts (~12–47 words, avg ~18) | Keep **`all-MiniLM-L6-v2`** — larger embedders add little for this corpus |
| Many near-duplicates across schemes (`min_sip`, `lock_in`, `riskometer`, `factsheet_link` share the same `raw_value`) | Vectors alone cannot separate schemes reliably → **prefix + metadata filters** |
| `process_docs` was identical across schemes | Chunk text must include `scheme_name`; embed prefix reinforces scheme/fact type |
| Distinct values for `expense_ratio`, `nav`, `benchmark`, `sub_category` | Semantic search works well for those FAQ intents |
| Stable IDs `{scheme_key}:{fact_type}:v1` | Idempotent **upsert** on re-ingest |

| Rule | Detail |
| --- | --- |
| Model | `sentence-transformers/all-MiniLM-L6-v2` |
| Distance | Cosine (`hnsw:space: cosine`) |
| What is embedded | `fact_type: {fact_type} \| scheme: {scheme_name} \| {text}` |
| What is stored as document | Original chunk `text` (clean context for generation / citations) |
| Metadata filters | `scheme_key`, `fact_type`, `source_url`, `last_updated`, `confidence` (use at query time in Phase 2) |
| Batch upsert | Idempotent by chunk `id` |

### Done when

- [x] Deps install; config loads all 5 schemes
- [x] Pages fetched for all 5 schemes
- [x] Parser emits structured JSON per scheme (core fields present or explicit null/N/A)
- [x] Atomic fact chunks created with stable IDs + citation metadata
- [x] Index built; re-ingest is idempotent

---

## Phase 2 — RAG Pipeline

**Goal:** One `ask(question)` path that either returns a compliant factual answer or a proper refusal.

### Workstreams

| # | Workstream | Tasks |
| --- | --- | --- |
| 2.1 | Pre-guardrails | PII detect; intent labels: `factual \| advisory \| performance \| oos` |
| 2.2 | Retrieval | Scheme/fact hints; top-k search; `min_score` → insufficient evidence |
| 2.3 | Generation | Context-only LLM; temperature 0; citation + footer in prompt |
| 2.4 | Post-validate | ≤3 sentences; exactly 1 URL; footer; ban advisory phrases; 1 repair retry |
| 2.5 | Orchestration | `precheck → retrieve → generate → validate → response` |

### Behavior matrix

| Input type | Expected output |
| --- | --- |
| Factual (expense, SIP, exit load, …) | Short grounded answer + 1 source + footer |
| Advisory / “which is better?” | Polite refuse + AMFI/SEBI link |
| Performance / returns | Factsheet link only — no calculations |
| PII in query | Hard refuse; no log/echo of PII |
| Outside corpus | Out-of-scope / insufficient-data message |

### Done when

- [x] Factual answers meet format + citation rules
- [x] Advisory / ranking / returns / PII cases all refuse correctly
- [x] Weak retrieval does not hallucinate numbers

---

## Phase 3 — Product Surface (API + UI)

**Goal:** A demoable product: chat API + minimal facts-only UI.

### Workstreams

| # | Workstream | Tasks |
| --- | --- | --- |
| 3.1 | API | FastAPI `POST /chat`, `GET /health`; stateless; no PII storage |
| 3.2 | UI | Welcome message; 3 example questions; always-visible disclaimer |
| 3.3 | Wire-up | UI → `/chat` (or in-process `ask`); clear citation + footer display |

### API contract

```json
{
  "answer": "...",
  "refused": false,
  "refusal_reason": null,
  "citation": "https://...",
  "last_updated": "YYYY-MM-DD"
}
```

### UI checklist

- [x] Disclaimer visible: `Facts-only. No investment advice.`
- [x] Three examples (e.g. expense ratio, exit load, riskometer)
- [x] Advisory path visibly refuses in the UI

### Done when

- [x] Health + chat work over HTTP
- [x] Full ask → answer flow works from the UI
- [x] No login, chat DB, or PII collection surfaces

---

## Phase 4 — Quality & Ship

**Goal:** Prove `idea.md` success criteria and hand off a complete README.

### Workstreams

| # | Workstream | Tasks |
| --- | --- | --- |
| 4.1 | Golden eval | Factual Qs per scheme × fact type; full refusal suite; citation/footer asserts |
| 4.2 | README | Setup; AMC/schemes; RAG overview; limitations; disclaimer |
| 4.3 | Hardening | Refresh/re-ingest notes; redact logs; final compliance pass |

### Success criteria → proof

| Criterion (`idea.md`) | Proof |
| --- | --- |
| Accurate factual retrieval | Golden eval pass |
| Facts-only adherence | Refusal suite 100% |
| Valid source citations | Validator + tests |
| Proper advisory refusal | Refusal suite + UI check |
| Clean minimal UI | Manual UX checklist |

### Done when

- [x] Golden tests green
- [x] README alone can run the demo (install → ingest → API → UI)
- [x] Known limitations documented; MVP scope frozen (5 schemes)

---

## Timeline (indicative)

| Phase | Focus | Rough effort |
| --- | --- | --- |
| 1 | Foundation & Corpus | ~2–3 days |
| 2 | RAG Pipeline | ~3–4 days |
| 3 | API + UI | ~1–2 days |
| 4 | Quality & Ship | ~1–2 days |

**Total:** ~1.5–2 weeks for a focused MVP.

---

## Risks (keep visible)

| Risk | Mitigation |
| --- | --- |
| Hard/fragile page parsing | HTML snapshots + manual JSON fallback |
| LLM hallucination | Context-only prompt + post-validator + refuse on weak retrieval |
| Stale ratios / NAV | Honest `last_updated` + documented refresh |
| Scope creep | Freeze at 5 HDFC schemes; no auth/history/ranking |

---

## Out of Scope

Multi-AMC · user accounts · chat history · return calculators · fund ranking · native apps

---

## Next Action

**Phase 4 complete.** Run `pytest tests/test_phase4_golden.py -q`, then `python -m src.api` for the demo. Re-ingest with `python -m src.scheduler.refresh` before demos so `last_updated` stays honest.
