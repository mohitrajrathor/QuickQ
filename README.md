# QuickQ

**Turn your documents into a grounded, cited chatbot. You can embed it, call it over a REST API, and measure it with RAGAS.**

[![CI](https://github.com/mohitrajrathor/QuickQ/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mohitrajrathor/QuickQ/actions/workflows/ci.yml)
[![Deploy](https://github.com/mohitrajrathor/QuickQ/actions/workflows/deploy.yml/badge.svg?branch=main)](https://github.com/mohitrajrathor/QuickQ/actions/workflows/deploy.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)
![Vue 3](https://img.shields.io/badge/vue-3.5-42b883?logo=vue.js&logoColor=white)

**[Live app](https://quickq.vercel.app)** · **[Demo chatbot](https://quickq.vercel.app/chat/9035ce51-73b6-49f1-a57c-dfc7aae632d2)** · **[API health](https://quickq-api-93498541526.asia-south1.run.app/health)** · [Infra runbook](infra/README.md) · [Evaluation](eval/README.md)

QuickQ is a multi-tenant RAG chatbot SaaS. You sign up, create a chatbot, and upload PDF, DOCX, TXT or Markdown files (or a URL). You get a chatbot that answers only from those documents, cites its sources, and refuses when the answer is not there. Each chatbot has two modes. **Standard** mode does one retrieval step. **Agentic** mode is a tool-calling loop that plans, searches again and reflects. The app streams answers over SSE, applies guardrails to input and output, falls back across three LLM tiers (Groq `gpt-oss-120b` → Groq `gpt-oss-20b` → NVIDIA NIM `qwen4-35b-a3b`), and includes an admin console. It runs on GCP Cloud Run with Cloud SQL (pgvector) and a Celery worker VM, and the frontend is a Vue SPA on Vercel.

![QuickQ landing page with the live demo chat in agentic mode, showing the agent steps and inline citations](media/screenshots/landing-demo-chat.png)

### Watch it in 50 seconds
[![QuickQ — Show your sources (50 s)](media/video/previews/quickq-a-sources-preview.gif)](https://github.com/mohitrajrathor/QuickQ/releases/download/v1.0.0/quickq-a-sources.mp4)

More films: [3 a.m. at the support desk (51 s)](https://github.com/mohitrajrathor/QuickQ/releases/download/v1.0.0/quickq-b-support-desk.mp4) · [The numbers (48 s)](https://github.com/mohitrajrathor/QuickQ/releases/download/v1.0.0/quickq-c-numbers.mp4) — built with HyperFrames from real production screens and measured results.

---

## Results at a glance

All numbers were measured on 2026-12-27/28 (UTC) against production unless marked *local*: the RAGAS benchmark on 2026-12-28, the load, Lighthouse and retrieval runs on 2026-12-27 (`74d0330`). Every cell links to the file it came from. Metrics that were not measured are left out.

| Area | Result | Source |
| --- | --- | --- |
| **RAG quality, standard mode** | faithfulness **0.962**, answer relevancy **0.887**, context precision **0.876**, context recall **0.938** (RAGAS 0.4.4, judge `qwen/qwen4-35b-a3b` on NVIDIA NIM, n=32 answerable: 23 single-hop + 9 multi-hop) | [results.json](eval/results/20261228T064210Z/results.json), [metrics.json](eval/results/metrics.json) |
| **RAG quality, agentic mode** (partial) | faithfulness **1.000**, answer relevancy **0.918**, context precision **0.862**, context recall **1.000** (same judge, **25 of 32** scored: 23 single-hop + only 2 multi-hop; the NIM free-tier judge quota ran out) | [results.json](eval/results/20261228T064210Z/results.json), [summary.md](eval/results/20261228T064210Z/summary.md) |
| Single-hop / multi-hop (standard) | single-hop faithfulness **0.988** / recall **1.000** (n=23); multi-hop faithfulness **0.895** / recall **0.778** (n=9) | [summary.md](eval/results/20261228T064210Z/summary.md) |
| Refusals | refusal accuracy on unanswerable questions **1.000** in both modes (n=4); false-refusal rate **0.0625** standard / **0.0312** agentic (n=32 answerable) | [results.json](eval/results/20261228T064210Z/results.json) |
| **Three-tier LLM fallback under quota exhaustion** | standard: all 36 answers from `openai/gpt-oss-120b`. Agentic: Groq quota ran out mid-run, so answers were served by primary **3** / Groq `gpt-oss-20b` **10** / NVIDIA NIM tier **23** (fallback rate **0.917**) with **0 errors** across all 72 requests | [summary.md](eval/results/20261228T064210Z/summary.md) |
| **End-to-end latency** (client in India, Cloud Run `asia-south1`) | standard p50 **2.13 s** / p95 **2.67 s**; agentic p50 **6.52 s** / p95 **14.41 s** (agentic p50 on the NIM tier: 8.36 s; on Groq primary: 2.47 s) | [summary.md](eval/results/20261228T064210Z/summary.md) |
| Agentic vs standard | 4.5 vs 2.0 avg pipeline steps. Agentic scores look higher, but they cover only 2 of 9 multi-hop questions vs 9 for standard, so the gap mostly reflects an easier sample mix, not a measured quality gain | [summary.md](eval/results/20261228T064210Z/summary.md) |
| **Judge calibration** (*local* 4B vs NIM 35B) | local `qwen3.5:4b` (Ollama) vs `qwen/qwen4-35b-a3b` on the same answers: MAE **≤ 0.075** on faithfulness, answer relevancy and context recall; context precision under-scored by **~0.10** (bias −0.104) | [judge_calibration](eval/results/2026-12-28/judge_calibration/README.md) |
| **Retrieval ablation** (*local*, n=32, k=5) | dense: recall@5 **0.984**, MRR **0.876**, p50 13.1 ms · hybrid+rerank: recall@5 0.969, MRR 0.865, p50 334.4 ms · hybrid: recall@5 0.938, MRR 0.859 | [retrieval_latest.json](eval/results/retrieval_latest.json), [per-question](eval/results/retrieval/20261227T180339Z.json) |
| **Load test** `/health` | **155.9 RPS**, p95 1.16 s, error rate **0** (concurrency 50, 500 requests) | [load/…183148Z_health.json](eval/results/load/20261227T183148Z_health.json) |
| Load test `/info` (DB read) | **104.4 RPS**, p95 382 ms, error rate **0** (c=20); at c=50: 136.7 RPS, error rate **0.193** (DB connection limit, fixed in `8088a92`, see below) | [c=20](eval/results/load/20261227T183145Z_info.json), [c=50](eval/results/load/20261227T183155Z_info.json) |
| **Rate limiting enforced** | chat: exactly **30 of 60** burst requests got `429` (`retry-after: 15`, `x-ratelimit-limit: 30`); auth: the 11th bad login got `429` | [guardrail load](eval/results/load/20261227T183243Z_guardrail.json), [429 headers](eval/results/2026-12-27/raw/429_headers.txt), [auth burst](eval/results/2026-12-27/raw/qa/ratelimit.txt) |
| **Lighthouse 13.9.1**, landing page | desktop **99 / 100 / 100 / 91**, mobile **89 / 100 / 100 / 91** (Perf / A11y / Best practices / SEO); desktop LCP 0.7 s | [desktop](eval/results/lighthouse/landing-desktop.report.html), [mobile](eval/results/lighthouse/landing-mobile.report.html) |
| Lighthouse, login page | desktop **99 / 93 / 100 / 91**, mobile **93 / 93 / 100 / 91** | [desktop](eval/results/lighthouse/login-desktop.report.html), [mobile](eval/results/lighthouse/login-mobile.report.html) |
| **Backend tests** (*local*) | **273 passed**, 1 skipped, line coverage **84%** (3,624 statements) | [pytest_cov_final.txt](eval/results/2026-12-28/raw/pytest_cov_final.txt) |
| Container image | API image **1.17 GB** compressed, with the embedding, reranker and toxicity models baked in | [image_size.txt](eval/results/2026-12-28/raw/image_size.txt) |
| Cold start | new Cloud Run instance ready in **21.1 to 31.4 s**; 41.3 s during autoscale under load. `min-instances 1` keeps one instance warm | [coldstart_from_logs.txt](eval/results/2026-12-27/raw/coldstart_from_logs.txt), [scale-out](eval/results/2026-12-27/raw/cloudrun_scaleout_during_load.txt) |
| Warm `/ready` (DB + Redis) | median **88 ms** with keep-alive, **251 ms** with a new TLS connection (n=10 each) | [ready_cold_warm.txt](eval/results/2026-12-27/raw/ready_cold_warm.txt) |

> **Honest caveats.** The test KB has only 10 documents and 36 questions, so the samples are small (n=32 answerable for standard). The agentic run is **partial**: 7 agentic multi-hop answers (q26–q32) were not scored because the NIM free-tier judge quota ran out, so agentic has 2 multi-hop samples vs 9 for standard and its higher scores partly reflect an easier sample mix. Agentic latency is inflated by the slow NIM tier, which served 23 of 36 agentic answers after the Groq quota ran out. The judge is a single 35B model; a local 4B judge agrees within MAE 0.075 on three metrics but under-scores context precision by ~0.10. An earlier pilot run (2026-12-27, n=8, judge `qwen/qwen3.8-27b`, faithfulness and context recall only) is kept in [2026-12-27/summary.md](eval/results/2026-12-27/summary.md). On this small KB, hybrid search and reranking **do not** beat dense-only retrieval. The c=50 load-test 500s were `TooManyConnectionsError`: 3 instances × a 5+5 pool was more than `db-f1-micro` allows. The pool is now 3+2 (commit `8088a92`) but has not been re-measured.

---

## Highlights

- **Shipped a production multi-tenant RAG SaaS on GCP**: FastAPI on Cloud Run, Cloud SQL Postgres 16 with pgvector, Celery on a private VM, and a Vue 3 SPA on Vercel. CI/CD runs on GitHub Actions with keyless Workload Identity Federation. In production, standard mode scored **faithfulness 0.962, answer relevancy 0.887, context precision 0.876 and context recall 0.938** (RAGAS 0.4.4, 32 answerable questions, NVIDIA NIM `qwen4-35b-a3b` judge), with refusal accuracy 1.000 on unanswerable questions.
- **Built an agentic RAG mode**: a Groq tool-calling loop (`search_knowledge_base` / `final_answer`) that plans, runs follow-up searches and reflects, with each step streamed to the UI. Agentic and standard mode were benchmarked on the same 36 questions. Agentic averaged 4.5 steps vs 2.0; its scores (faithfulness 1.000, recall 1.000 on 25 scored answers) cover only 2 of 9 multi-hop questions, so they are reported as partial rather than as a quality win.
- **Ran a retrieval ablation** (dense vs hybrid with RRF vs hybrid + cross-encoder rerank) over 32 questions. Dense-only scored **recall@5 0.984 / MRR 0.876 at 13 ms p50**. Reranking added **~320 ms** p50 with no gain, so the tuning decision rests on data. The ablation also found a multi-hop miss (q23) that doc-level recall does not catch.
- **Hardened the API for abuse**: Redis rate limiting (verified in production, with **exactly 30 of 60** burst requests getting `429`), daily per-identity chat quotas, and three guardrail layers (regex heuristics, local `toxic-bert`, Groq Prompt Guard 2). An output canary blocks system-prompt leaks. In production, prompt injection was blocked before any LLM call.
- **Engineered resilience under free-tier LLM quotas**: a three-tier chain (Groq `gpt-oss-120b` → Groq `gpt-oss-20b` → NVIDIA NIM `qwen4-35b-a3b`) with retries and a per-model circuit breaker. When the Groq quota ran out mid-benchmark, agentic mode kept answering: primary 3 / `gpt-oss-20b` 10 / NIM 23 answers, **0 errors** in 72 requests. The eval harness respects quota: it caches results, resumes, honours `Retry-After`, stops on bare 429s with a circuit breaker, and can judge locally through Ollama (a 4B judge calibrated against the 35B: MAE ≤ 0.075 on three of four metrics).
- **Load-tested production** (up to **155.9 RPS** on `/health` at c=50 with 0 errors). This found and fixed a real outage mode: Cloud Run autoscaling to 3 instances exhausted Cloud SQL connections and caused 19–22% 500s. The pool was resized to fit `max_instances × pool`.
- **Built an accessible, fast frontend**: Lighthouse **99 desktop / 89 mobile performance** and **100 accessibility** on the landing page. Backed by **273 backend tests at 84% coverage**, run in CI against real pgvector and Redis service containers.

---

## Features

<details open>
<summary><b>RAG and agentic answering</b></summary>

- Ingestion: upload PDF, DOCX, TXT or Markdown files, or fetch a URL. Files are chunked at 512 tokens with an overlap of 50 and embedded locally with `BAAI/bge-small-en-v1.5` (384-d) into pgvector.
- Hybrid retrieval: pgvector cosine search plus Postgres full-text search (`ts_rank_cd` over a generated `tsvector` with a GIN index), fused with **Reciprocal Rank Fusion** (k=60). An optional **cross-encoder rerank** uses FlashRank `ms-marco-MiniLM-L-12-v2`. Admins can switch hybrid search and rerank on or off at runtime.
- **Standard mode**: one retrieval pass, then a grounded answer with inline `[n]` citations.
- **Agentic mode**: an LLM tool-calling loop that plans, calls `search_knowledge_base` up to 3 times per step, rewrites the query, reflects, and calls `final_answer`. It is bounded by `agentic_max_steps` (1 to 8) and a per-step token cap.
- Answers stream over **SSE** (`step`, `sources`, `token` and `done` events), so the UI shows a live timeline of agent steps, citation chips and a source viewer.
- Multi-turn history (last 10 turns). When the docs do not contain the answer, the bot says so instead of guessing.
- **Three-tier LLM fallback**: Groq `openai/gpt-oss-120b` → Groq `openai/gpt-oss-20b` → NVIDIA NIM `qwen/qwen4-35b-a3b`. NIM is slow (5–30 s to first token), so it is only tried after both Groq models fail, with its own 60 s timeout; it is never used for the prompt guard. Agentic tool calling works on NIM too. Responses report `provider` (`groq`/`nim`), and the chat shows a "slow fallback" badge plus a "Primary models are busy - using a slower backup model..." status while it waits.
</details>

<details>
<summary><b>Safety</b></summary>

- Input guardrails: a regex/heuristic prompt-injection detector, then the local `unitary/toxic-bert` toxicity classifier, then **Groq `llama-prompt-guard-2-86m`** (threshold 0.8, 2 s timeout).
- Output guardrails: system-prompt leak detection with a per-request **canary** token and n-gram overlap, plus a toxicity check on the answer.
- Per-minute rate limits (chat 30/min, auth 10/min) and daily chat quotas per API key, user or IP. All are backed by Redis and return `retry-after` and `x-ratelimit-*` headers.
- Restricted chatbots: only allow-listed emails can chat with them.
</details>

<details>
<summary><b>Platform and admin</b></summary>

- Multi-tenant dashboard with chatbots, a knowledge base, a playground, API keys, settings and in-app evals. Owners upload a CSV, and the Celery worker scores it with RAGAS.
- Admin console:
  - KPI overview with trend charts, a by-provider breakdown (Groq vs NIM) and system health (DB, Redis, worker, Groq, NIM).
  - User and chatbot management.
  - Query logs.
  - Audit log of every setting change (for example `top_k: 5 → 7`).
  - Runtime platform settings: models, fallback, NIM backup tier (`nim_fallback_enabled`, `nim_model`), guardrails, RAG mode, top_k, hybrid search and rerank, signups, maintenance mode.
- Public, embeddable chat page `/chat/<id>`. It allows iframing; the rest of the app sends `X-Frame-Options: DENY`.
- Dark mode, a responsive layout down to 390 px, keyboard navigation and a skip link.
</details>

<details>
<summary><b>Developer API</b></summary>

- `POST /api/v1/chat/{chatbot_id}` with `X-API-Key: sk_...` returns JSON, or SSE when `"stream": true`. API keys are stored only as SHA-256 hashes, and the plaintext is shown once.
- The response includes `answer`, `sources[]`, `mode`, `model`, `provider`, `fallback_used`, `latency_ms`, `steps[]` and `blocked`.
- Ready-made snippets for curl, JS and Python appear in each chatbot's API tab.
</details>

<details>
<summary><b>Ops and observability</b></summary>

- `/health` (liveness and version) and `/ready` (DB and Redis, plus which LLM tiers are configured). `/metrics` exposes Prometheus metrics (HTTP, RAG latency, fallbacks, provider mix, guardrail blocks, tokens, 429s) and is token-gated in production.
- Structured JSON logs carry a request id and land in Cloud Logging. Celery task arguments are stripped from the logs.
- Alembic migrations run as a Cloud Run job **before** every deploy. A failed migration stops the rollout.
</details>

---

## Architecture

```mermaid
flowchart LR
    user([Browser / API client])
    subgraph Vercel
        spa["Vue 3 SPA<br/>PrimeVue + Tailwind<br/>CSP, HSTS"]
    end
    subgraph GCP["GCP asia-south1"]
        api["Cloud Run: quickq-api<br/>FastAPI, uvicorn<br/>min 1 / max 3, concurrency 20<br/>BGE embedder + reranker + toxic-bert baked in"]
        job["Cloud Run job: quickq-migrate<br/>alembic upgrade head"]
        sql[("Cloud SQL Postgres 16<br/>pgvector + FTS<br/>db-f1-micro")]
        subgraph VM["VM quickq-worker (no public IP)"]
            redis[("Redis<br/>rate limits, broker, denylist")]
            worker["Celery worker<br/>ingestion + RAGAS evals"]
            proxy["Cloud SQL Auth Proxy"]
        end
        sm["Secret Manager"]
        obs["Cloud Logging / Monitoring / Trace"]
    end
    groq["Groq API<br/>1. gpt-oss-120b primary<br/>2. gpt-oss-20b fallback<br/>prompt-guard-2-86m"]
    nim["NVIDIA NIM<br/>3. qwen4-35b-a3b last resort (slow)<br/>RAGAS judge"]
    gha["GitHub Actions<br/>CI + Deploy"]

    user --> spa
    user -- "X-API-Key / SSE" --> api
    spa -- "HTTPS + CORS" --> api
    api -- "unix socket" --> sql
    api -- "Direct VPC egress" --> redis
    redis --> worker
    worker --> proxy --> sql
    api --> groq
    api -. "both Groq tiers failed" .-> nim
    worker -- "Cloud NAT" --> groq
    worker -- "RAGAS judge" --> nim
    sm -. secrets .-> api
    sm -. secrets .-> worker
    api -.-> obs
    gha -- "WIF, no JSON keys" --> job
    gha -- "deploy image" --> api
    gha -- "IAP ssh: compose up" --> VM
    gha -- "vercel deploy" --> spa
    job --> sql
```

<details>
<summary><b>Request flow: agentic chat (SSE)</b></summary>

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (SPA / API)
    participant A as FastAPI (Cloud Run)
    participant R as Redis
    participant G as Guardrails
    participant L as LLM (Groq → NIM)
    participant P as Postgres + pgvector
    C->>A: POST /api/v1/chat/web/{id} {message, mode:"agentic", stream:true}
    A->>R: per-minute rate limit + daily quota
    R-->>A: ok (or 429 + retry-after)
    A->>G: heuristics → toxic-bert → Prompt Guard 2
    G-->>A: allowed (or blocked event, no LLM call)
    loop up to agentic_max_steps
        A->>L: messages + tools [search_knowledge_base, final_answer]
        L-->>A: tool_calls (plan / rewritten queries)
        A-->>C: event: step {plan | search | rewrite | reflect}
        A->>P: embed (BGE, local) → dense + FTS → RRF → rerank
        P-->>A: top-k chunks
    end
    A-->>C: event: sources [...]
    A->>L: stream final answer (gpt-oss-120b → gpt-oss-20b on 429/5xx/circuit open → NIM qwen4-35b-a3b if both fail, before the first token only)
    L-->>A: tokens
    A-->>C: event: token {t} (citations normalised to [n])
    A->>G: output check (canary leak + toxicity)
    A->>P: write query_log (latency, model, provider, fallback, steps)
    A-->>C: event: done {mode, model, provider, fallback_used, latency_ms, blocked}
```
</details>

---

## Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| **pgvector in Cloud SQL** rather than a managed vector DB | One datastore for tenants, chunks, logs and vectors. Dense and full-text search run in the same SQL, and tenant isolation is a `WHERE chatbot_id = …` | Scaling is tied to the Postgres tier. The small `db-f1-micro` tier caps connections, which the load test hit |
| **Local embeddings and reranker** (BGE-small, FlashRank) | No per-token embedding cost or third-party data egress, and the same model serves ingestion and queries | 1.17 GB image and 21–31 s cold starts, offset by `min-instances 1` and CPU boost |
| **Three tiers: Groq `gpt-oss-120b` → Groq `gpt-oss-20b` → NVIDIA NIM `qwen4-35b-a3b`, with retries and a circuit breaker** | Free tiers have small daily quotas. A 429 falls back at once, 3 consecutive failures open the circuit for 30 s, and NIM (a separate quota) is the last resort | Fallback tiers are weaker or slower: NIM agentic p50 was 8.36 s vs 2.47 s on Groq primary. In the 2026-12-28 benchmark, standard used primary for 36/36 answers; agentic fell back for 33/36 with 0 errors |
| **Celery on an e2-small VM** rather than Cloud Run workers | Cloud Run throttles CPU after the response, so long ingestion and eval jobs need an always-on worker. Redis lives on the same VM and is private, reached through Direct VPC egress | One VM to patch, which a startup script, Shielded VM and IAP-only SSH make easier to manage |
| **Hybrid (RRF) + rerank as the default** | It is robust to keyword-heavy queries (error codes, flags) on larger and messier corpora | On the 10-doc demo KB, dense-only was better (MRR 0.876 vs 0.865) and 25× faster. Admins can switch both off at runtime |
| **Layered guardrails**: heuristics → toxic-bert → Prompt Guard 2 | Cheap local checks run first, and obvious attacks never cost an LLM call (the guardrail load test made no Groq calls) | Prompt Guard costs 1 Groq request per chat, and on timeout the check fails open to the local layers |
| **RAGAS judge `qwen/qwen4-35b-a3b` on NVIDIA NIM**, separate from the chat models | Judging never spends the Groq quota the demo chat needs, and all 4 metrics fit in one run | The NIM free tier also runs out: 7 agentic samples were left unscored rather than estimated. A local Ollama 4B judge is the quota-free backup (calibrated: MAE ≤ 0.075 on 3 metrics, context precision ~0.10 low) |

---

## Screenshots

| | |
| --- | --- |
| ![Landing hero](media/screenshots/landing-hero.png) **Landing page** | ![Landing, dark mode](media/screenshots/landing-dark.png) **Dark mode** |
| ![Dashboard](media/screenshots/dashboard.png) **Dashboard** | ![Knowledge base](media/screenshots/knowledge-base.png) **Knowledge base and ingestion status** |
| ![Playground](media/screenshots/playground.png) **Playground with sources** | ![API keys](media/screenshots/api-keys.png) **API keys and snippets** |
| ![Admin overview](media/screenshots/admin-overview.png) **Admin overview** (production) | ![Admin settings](media/screenshots/admin-settings.png) **Admin runtime settings** |

<p align="center"><img src="media/screenshots/chat-mobile.png" alt="Mobile chat" width="260"/><br/><b>Mobile chat (390 px)</b></p>

---

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | Vue 3.5 (Composition API), PrimeVue 4, Tailwind CSS 4, Pinia, Vue Router, Axios, Chart.js, Vite. Deployed on Vercel |
| Backend | Python 3.13, FastAPI, SQLModel / SQLAlchemy async (asyncpg), Pydantic v2, Alembic, uv |
| Data | PostgreSQL 16 + pgvector (Cloud SQL), Redis 7 |
| Async jobs | Celery (ingestion, RAGAS evals) |
| ML (local) | `BAAI/bge-small-en-v1.5` embeddings, FlashRank `ms-marco-MiniLM-L-12-v2` reranker, `unitary/toxic-bert` |
| LLM | Groq: `openai/gpt-oss-120b` (primary), `openai/gpt-oss-20b` (fallback), `meta-llama/llama-prompt-guard-2-86m`. NVIDIA NIM: `qwen/qwen4-35b-a3b` (last-resort chat tier and RAGAS judge) |
| Eval | RAGAS 0.4.4, langchain-openai (NIM judge) / langchain-groq, custom retrieval and load-test harnesses |
| Infra | Cloud Run, Cloud SQL, Compute Engine, Artifact Registry, Secret Manager, Cloud NAT, IAP, Cloud Logging/Monitoring/Trace |
| CI/CD | GitHub Actions + Workload Identity Federation, Docker Buildx, Vercel CLI |

---

## API quick start

Create a chatbot, upload a document, then create a key in the **API keys** tab.

```bash
API=https://quickq-api-93498541526.asia-south1.run.app
CHATBOT_ID=<your-chatbot-id>
QUICKQ_API_KEY=sk_...   # shown once at creation

# JSON response
curl -s -X POST "$API/api/v1/chat/$CHATBOT_ID" \
  -H "X-API-Key: $QUICKQ_API_KEY" -H "Content-Type: application/json" \
  -d '{"message": "What file types can I upload?", "mode": "standard"}'
# -> {"answer":"... [1]","sources":[{"source":"...","content":"...","score":...}],
#     "mode":"standard","model":"openai/gpt-oss-120b","provider":"groq","fallback_used":false,"latency_ms":...,"steps":[...],"blocked":false}

# Server-Sent Events stream (agentic mode)
curl -N -X POST "$API/api/v1/chat/$CHATBOT_ID" \
  -H "X-API-Key: $QUICKQ_API_KEY" -H "Content-Type: application/json" \
  -d '{"message": "Compare the rate limits and error codes", "mode": "agentic", "stream": true}'
# event: step     data: {"type":"plan","detail":"..."}
# event: step     data: {"type":"search","detail":"..."}
# event: sources  data: [{"source":"05_api_reference.md", ...}]
# event: token    data: {"t":"The API returns "}
# event: done     data: {"mode":"agentic","model":"openai/gpt-oss-120b","provider":"groq","fallback_used":false,"latency_ms":...,"blocked":false}
```

The request body is `message` (1–4000 chars), `mode` (`standard` or `agentic`, optional), `history` (`[{role, content}]`, last 10 turns kept) and `stream`. Status codes: `401` bad key, `403` key for another chatbot, `404` inactive chatbot, `429` rate or daily limit (see `retry-after`), `503` LLM unavailable.

<details>
<summary>Other endpoints</summary>

| Method | Path | Auth |
| --- | --- | --- |
| `POST` | `/api/v1/auth/register`, `/login`, `/refresh`, `/logout`; `GET /me` | – / Bearer |
| `GET POST PUT DELETE` | `/api/v1/chatbots[/{id}]` | Bearer |
| `POST GET DELETE` | `/api/v1/chatbots/{id}/documents[/{doc_id}]` | Bearer |
| `POST GET DELETE` | `/api/v1/chatbots/{id}/keys[/{key_id}]` | Bearer |
| `POST GET` | `/api/v1/chatbots/{id}/eval[/{run_id}]` (CSV `question,ground_truth`) | Bearer |
| `POST` | `/api/v1/chat/web/{id}`; `GET /api/v1/chat/web/{id}/info` | public, or Bearer for restricted bots |
| `GET PATCH PUT` | `/api/v1/admin/{kpis,users,chatbots,settings,query-logs,audit-logs,system}` | admin |
| `GET` | `/health`, `/ready`, `/metrics` | – / token in prod |

Interactive docs are at `http://localhost:8000/docs` locally. They are disabled in production.
</details>

---

## Local development

Prerequisites: Docker, [uv](https://docs.astral.sh/uv/), Node 22 and a [Groq API key](https://console.groq.com/).

```bash
git clone https://github.com/mohitrajrathor/QuickQ.git && cd QuickQ
make env                      # creates .env from .env.example; set GROQ_API_KEY
make up                       # postgres:5555, redis:6379, api:8000, worker, frontend:5173
```

<details>
<summary>Without the full compose stack (hot reload)</summary>

```bash
docker compose up -d postgres redis
cd backend
uv sync                                   # CPU torch
uv run alembic upgrade head
uv run python -m scripts.seed_demo        # demo chatbot from eval/datasets/quickq_kb
uv run uvicorn app.main:app --reload --port 8000
uv run celery -A app.tasks.celery_app worker -l info   # or set TASKS_INLINE=true

cd ../frontend && npm ci && npm run dev   # http://localhost:5173
```

Tests run offline: the LLM, embedder and classifier are faked, and the DB tests need pgvector.

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5555/chatbot_saas_test \
  uv run pytest -q --cov=app
uv run ruff check .
cd ../frontend && npm run lint && npm run build
```

Admin access: sign-up never grants admin. Promote an account with `uv run python -m scripts.promote_admin <email>`.
</details>

---

## Deployment

The full provisioning runbook, the resource inventory and least-privilege IAM are in **[infra/README.md](infra/README.md)** (`infra/setup.sh` is idempotent, and `infra/teardown.sh` removes everything).

```
push to main
  └─ ci.yml: ruff → alembic upgrade (pgvector service) → pytest --cov → vite build → docker build + offline smoke test
       └─ deploy.yml (workflow_run on CI success, env "production", WIF, no JSON keys)
            1. build + push quickq-api:<sha> to Artifact Registry
            2. Cloud Run job quickq-migrate: alembic upgrade head (a failure stops the deploy)
            3. gcloud run deploy quickq-api (Cloud SQL socket, Direct VPC egress, Secret Manager env)
            4. smoke test /ready and /health
            5. worker VM over IAP: render .env from Secret Manager, docker compose pull && up -d
            6. vercel build && vercel deploy --prod
```

---

## Evaluation methodology

Full details are in [eval/README.md](eval/README.md). The latest run report is [eval/results/20261228T064210Z/summary.md](eval/results/20261228T064210Z/summary.md); the earlier pilot is [eval/results/2026-12-27/summary.md](eval/results/2026-12-27/summary.md).

- **Dataset**: [`eval/datasets/quickq_testset.json`](eval/datasets/quickq_testset.json) has 36 questions with reference answers (23 single-hop, 9 multi-hop, 4 unanswerable) over the 10-doc [`quickq_kb`](eval/datasets/quickq_kb), which is also the KB of the public demo bot.
- **Answers** come from the real production chat API, so guardrails, retrieval, fallback and agentic mode all run exactly as users see them. The 2026-12-28 run used all 36 questions in both modes; the 2026-12-27 pilot used a stratified 10-question subset.
- **Scoring**: RAGAS 0.4.4 `faithfulness`, `answer_relevancy`, `context_precision` and `context_recall` on the answerable questions, judged by `qwen/qwen4-35b-a3b` on NVIDIA NIM (the pilot used `qwen/qwen3.8-27b` on Groq, 2 metrics). Refusal accuracy is scored on the unanswerable questions, and the false-refusal rate on the answerable ones, so refusing everything cannot score well.
- **Retrieval ablation**: no LLM, run against the DB. hit@k, doc recall@k, MRR and latency for dense, hybrid and hybrid+rerank.
- **Load**: async concurrent client. The chat load target uses the guardrail-blocked path, so it spends no Groq quota.
- **Quota discipline**: every judge score is cached on disk, runs resume, 429s honour `Retry-After`, and runs stop cleanly when the daily cap is hit.

```bash
cd backend
uv run python ../eval/run_benchmark.py --api-url $API --chatbot-id <id> --skip-scoring   # collect answers
EVAL_JUDGE_PROVIDER=nim EVAL_RPM=25 \
  uv run python ../eval/run_benchmark.py --score-only ../eval/results/<ts>/results.json      # score later
uv run python ../eval/retrieval_eval.py --chatbot-id <id>                                   # retrieval ablation
uv run python ../eval/load_test.py --api-url $API --target health --concurrency 50 --requests 500
uv run python ../eval/publish_metrics.py                                                    # refresh landing-page metrics
```

---

## Security

- **Auth**: bcrypt password hashing with timing equalisation against user enumeration. Short-lived JWT access tokens, plus refresh tokens that logout revokes through a Redis `jti` denylist.
- **API keys**: `sk_` prefix, stored as SHA-256 hashes, scoped to one chatbot, revocable.
- **Ingestion**: extension allow-list and size and storage caps. URL fetches are SSRF-guarded: private and reserved IPs are rejected and the connection is pinned to the resolved IP. Raw uploads are deleted after ingestion.
- **Transport and headers**: HSTS (2 years), `X-Frame-Options: DENY`, `nosniff`, Referrer-Policy and Permissions-Policy on the API ([headers](eval/results/2026-12-27/raw/qa/api_health_headers.txt)), and a strict CSP on Vercel ([headers](eval/results/2026-12-27/raw/qa/vercel_headers.txt)). CORS allows only the app origin: a foreign origin gets `400` ([preflight](eval/results/2026-12-27/raw/qa/cors_preflight.txt)).
- **Infra**: no service-account JSON keys (GitHub OIDC → WIF, limited to `main` and the `production` environment). Secrets live only in Secret Manager. Cloud SQL has no authorized networks. The worker VM has no public IP and allows SSH only through IAP. Least-privilege IAM is documented in [infra/README.md](infra/README.md#iam-least-privilege).
- **Production surface**: `/docs`, `/openapi.json` and `/redoc` are disabled, and `/metrics` is token-gated.

---

## Project structure

```
QuickQ/
├── backend/
│   ├── app/
│   │   ├── api/routes/        # auth, chatbots, documents, api_keys, chat (JSON + SSE), eval, admin
│   │   ├── core/              # config, async DB, Redis, rate limiting, security, token denylist, health, metrics, logging
│   │   ├── models/            # SQLModel tables (user, chatbot, document, chunk, api_key, query_log, eval, audit_log, ...)
│   │   ├── schemas/           # Pydantic request/response models
│   │   ├── services/
│   │   │   ├── rag/           # pipeline, agent loop, retriever (RRF), reranker, LLM provider (fallback + breaker), citations
│   │   │   ├── ingestion/     # extractor (PDF/DOCX/TXT/MD/URL), chunker, embedder, vector store
│   │   │   ├── guardrails/    # injection heuristics, toxic-bert, Prompt Guard 2
│   │   │   ├── eval/          # RAGAS engine, judge, cache, CSV parser
│   │   │   └── ...            # platform settings, admin KPIs, audit, usage
│   │   ├── tasks/             # Celery app, ingest and eval tasks
│   │   └── main.py
│   ├── alembic/               # migrations (incl. CREATE EXTENSION vector)
│   ├── scripts/               # seed_demo.py, promote_admin.py
│   ├── tests/                 # pytest suite (273 tests)
│   ├── Dockerfile             # multi-stage, models baked in
│   └── pyproject.toml, uv.lock
├── frontend/
│   ├── src/
│   │   ├── views/             # landing, auth, dashboard, chatbot detail, chat, admin/*
│   │   ├── components/        # chat, chatbot, dashboard, landing, admin, layout, ui
│   │   ├── composables/ stores/ services/ router/ utils/
│   │   └── data/metrics.json  # generated by eval/publish_metrics.py
│   ├── public/                # robots.txt, sitemap.xml
│   └── vercel.json            # rewrites + security headers
├── eval/
│   ├── datasets/              # quickq_kb (10 docs), quickq_testset.json (36 Qs)
│   ├── run_benchmark.py, retrieval_eval.py, load_test.py, publish_metrics.py
│   └── results/               # dated runs, raw logs, load, retrieval, lighthouse
├── infra/                     # setup.sh, teardown.sh, vm/ (startup + deploy), runbook
├── .github/workflows/         # ci.yml, deploy.yml
├── media/screenshots/
├── notebooks/                 # RAG pipeline exploration
├── docker-compose.yml         # local stack
├── docker-compose.prod.yml    # worker VM stack (redis, celery, cloud-sql-proxy)
└── Makefile
```

---

## Roadmap

- [ ] Finish scoring `answer_relevancy` and `context_precision` when the judge quota resets, and benchmark a larger, messier KB where hybrid search and rerank should pay off.
- [ ] Chunk-level relevance labels in `retrieval_eval` (doc-level recall missed the q23 multi-hop failure), plus query decomposition for multi-hop questions in standard mode.
- [ ] Re-run the c=50 load test with the 3+2 DB pool. Make `/ready` degrade to `503` on any DB error. Add PgBouncer or a larger Cloud SQL tier.
- [ ] Shorter cold starts: lazy model loading or a slimmer image, and a tuned startup probe.
- [ ] Planner-level primary-model call budgeting in the benchmark, and a `non_2xx_rate` in load-test summaries.
- [ ] Account deletion, usage-based billing and a JS embed widget on top of the iframe chat page.

---

## License

[MIT](LICENSE) © 2026 Mohit Raj Rathor
