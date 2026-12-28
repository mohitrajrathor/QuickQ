# PROJECT CONTEXT: QuickQ

Facts in this file were checked on 2026-12-28 against the code, git history, result files and live endpoints.
"UNKNOWN" means it could not be verified.

## 1. One-liner

A multi-tenant RAG chatbot SaaS that turns a team's documents into a cited-answer assistant, embeddable through an API key.

## 2. Links

Each link was checked on 2026-12-28 with `curl -s -o /dev/null -L -w '%{http_code}' <url>`.

| What | URL | HTTP status |
| --- | --- | --- |
| Live app | https://quickq.vercel.app | 200 |
| Live demo chatbot | https://quickq.vercel.app/chat/9035ce51-73b6-49f1-a57c-dfc7aae632d2 | 200 |
| API health (liveness) | https://quickq-api-93498541526.asia-south1.run.app/health | 200 |
| API readiness (DB + Redis) | https://quickq-api-93498541526.asia-south1.run.app/ready | 200 |
| GitHub repo | https://github.com/mohitrajrathor/QuickQ | 200 |
| Release v1.0.0 (videos) | https://github.com/mohitrajrathor/QuickQ/releases/tag/v1.0.0 | 200 |
| Demo video A, "Show your sources" (50 s) | https://github.com/mohitrajrathor/QuickQ/releases/download/v1.0.0/quickq-a-sources.mp4 | 200 |
| Demo video B, "3 a.m. at the support desk" (51 s) | https://github.com/mohitrajrathor/QuickQ/releases/download/v1.0.0/quickq-b-support-desk.mp4 | 200 |
| Demo video C, "The numbers" (48.4 s) | https://github.com/mohitrajrathor/QuickQ/releases/download/v1.0.0/quickq-c-numbers.mp4 | 200 |

- Docs in the repo: `README.md`, `infra/README.md` (cloud setup), `eval/README.md` (evaluation).
- Interactive API docs (`/docs`) are turned off in production. They are available in local development.
- Repo visibility: PUBLIC (from `gh repo view`).
- License: MIT License.

## 3. Role and timeline

- **Solo project.** All 41 commits are authored by Mohit Raj Rathor (`git log --format='%an' | sort | uniq -c`).
- **AI-assisted.** 27 of the 41 commits carry a "Co-Authored-By: Claude" trailer. Production hardening was done by directing AI coding agents (Claude Code) and reviewing, testing and deploying their work.
- **First version (v1), by hand.** It spans 14 commits from 2026-06-27 to 2026-08-31: auth, chatbot and document CRUD, the ingestion pipeline, the Celery tasks, the first RAG query pipeline, and a prototype notebook (`notebooks/01_rag_pipeline.ipynb`).
- **Production hardening and launch.** This was the AI-assisted phase, on 2026-12-27 and 2026-12-28.
- **Timeline.** June 2026 to December 2026. The first commit is 2026-06-27 and the last is 2026-12-28.
- **Status.** Live in production. CI/CD deploys every push to `main`. The latest successful deploy was commit `083acbb`, and `/health` reports `"version":"083acbb"`.

## 4. Problem and what it does

Teams keep answers in documents, but people ask the same questions again and again. A generic LLM can answer, but it makes things up and cannot show where an answer came from. QuickQ builds a chatbot from your own documents. Every answer cites its sources, and answer quality is measured with RAGAS.

**Documents and retrieval**
- Upload PDF (with page numbers), DOCX, TXT or Markdown files, or ingest a web URL.
- Text is chunked, embedded locally and stored in PostgreSQL with pgvector. Ingestion runs in the background on Celery.
- Hybrid search combines pgvector cosine similarity with Postgres full-text search. Results are fused with Reciprocal Rank Fusion, then optionally reranked by a cross-encoder.

**Answering**
- Standard mode: one retrieval pass, then an answer with inline [n] citations.
- Agentic mode: a bounded tool-calling loop (plan -> search -> rewrite -> reflect -> answer) that runs several searches before answering.
- Answers stream to the browser over Server-Sent Events: tokens, agent steps, sources, then a done event.
- Optional conversation history. Follow-up questions are condensed into standalone queries.
- Three-tier LLM fallback with a circuit breaker: Groq `openai/gpt-oss-120b` -> Groq `openai/gpt-oss-20b` -> NVIDIA NIM `qwen/qwen4-35b-a3b`.

**Safety and security**
- Input and output guardrails:
  - `unitary/toxic-bert` toxicity classifier
  - heuristic prompt-injection rules
  - Llama Prompt Guard 2 classifier (on Groq)
  - system-prompt leak check
- Redis sliding-window rate limits per API key, user and IP. Daily chat and eval budgets per identity.
- JWT auth with refresh-token revocation. bcrypt password hashing. API keys stored as SHA-256 hashes and compared in constant time.
- SSRF-safe URL ingestion, upload validation by file signature (magic bytes), security headers, and strict CORS.
- Admin rights can only be granted through an audited CLI job, never by signing up.

**Platform and admin**
- Multi-tenant data isolation. Public or restricted chatbots.
- Admin console:
  - KPIs: queries, p50 and p95 latency, error rate, guardrail blocks, fallback rate, tokens, estimated cost
  - charts and system health
  - user and chatbot management, query logs, and an audit log
- Admin-editable platform settings (models, fallback, RAG mode, top-k, hybrid and rerank toggles, guardrail thresholds, rate limits, signups, maintenance mode). Every change is audited.

**Developer API**
- REST chat API authenticated with `X-API-Key`, returning JSON or an SSE stream.
- The UI shows code snippets (curl, Python, JavaScript).
- 34 route handlers (counted from `@router` decorators in `backend/app/api/routes/`).

**Evaluation**
- Real RAGAS metrics: faithfulness, answer relevancy, context precision and context recall.
- The judge can be NVIDIA NIM, Groq, or a local Ollama model.
- A 10-document demo knowledge base and a 36-question test set.
- Scripts for a production benchmark, retrieval ablation, load test and judge calibration.

## 5. Architecture

```
Browser (Vue 3 SPA on Vercel)
  -> HTTPS JSON / SSE -> FastAPI API (Google Cloud Run, asia-south1, min 1 instance)
       -> Cloud SQL PostgreSQL 16 + pgvector (unix socket via Cloud SQL connector)
       -> Redis (on VM "quickq-worker", private VPC IP) for rate limits, refresh-token denylist, Celery broker
       -> Groq API: gpt-oss-120b -> gpt-oss-20b (fallback) ; Llama Prompt Guard 2
       -> NVIDIA NIM API: qwen4-35b-a3b (last-resort fallback)
       -> local models inside the API container: bge-small-en-v1.5 embeddings, FlashRank reranker, toxic-bert
  -> enqueue ingestion / eval jobs -> Redis -> Celery worker (Docker on Compute Engine VM e2-small)
       -> Cloud SQL via Cloud SQL Auth Proxy container on the same VM

Upload a document: API -> stores upload row -> Celery task (document id only) -> extract -> chunk -> embed -> pgvector
Ask a question: API -> guardrails -> hybrid retrieve (vector + full-text, RRF, rerank) -> LLM (with fallback) -> SSE stream -> query log

Deploy: git push main -> GitHub Actions CI (lint, tests, builds) -> Deploy workflow
  -> keyless auth (Workload Identity Federation) -> build image -> Artifact Registry
  -> Cloud Run job "quickq-migrate" (alembic upgrade) -> Cloud Run service "quickq-api"
  -> worker VM update over IAP SSH -> Vercel production deploy
```

| Component | Hosted on |
| --- | --- |
| Frontend SPA (Vue 3) | Vercel (Hobby plan) |
| API (FastAPI) | Google Cloud Run service `quickq-api`, 2 vCPU / 4 GiB, region asia-south1 |
| Database | Cloud SQL PostgreSQL 16, db-f1-micro, with the pgvector extension |
| Celery worker + Redis + Cloud SQL Auth Proxy | Compute Engine VM `quickq-worker` (e2-small, no public IP; egress via Cloud NAT) |
| Migrations, seeding, admin promotion | Cloud Run jobs `quickq-migrate` and `quickq-seed` |
| Secrets | Google Secret Manager |
| Container images | Google Artifact Registry |
| Logs and metrics | Cloud Logging (JSON logs). Prometheus `/metrics` (token-protected in production). |
| LLMs | Groq API and NVIDIA NIM API (external) |
| CI/CD | GitHub Actions with Workload Identity Federation (no JSON keys) |

## 6. Tech stack

- **Languages:** Python 3.13, JavaScript, SQL, Bash.
- **Backend frameworks:** FastAPI (async), SQLModel / SQLAlchemy 2, Pydantic v2, Alembic, Celery.
- **Frontend frameworks:** Vue 3 (Composition API), PrimeVue 4, Tailwind CSS v4, Pinia, Vue Router, Chart.js, marked + DOMPurify, Vite.
- **AI / ML models and providers:**
  - Groq: `openai/gpt-oss-120b` and `openai/gpt-oss-20b`, plus `meta-llama/llama-prompt-guard-2-86m` for injection checks.
  - NVIDIA NIM: `qwen/qwen4-35b-a3b`, as the last-resort chat model and the RAGAS judge.
  - Local (in the API container): `BAAI/bge-small-en-v1.5` embeddings (384 dimensions), FlashRank reranker, `unitary/toxic-bert`.
  - Local judge option: Ollama `qwen3.5:4b`.
- **AI / ML tools:** pgvector (vector DB) and RAGAS 0.4.4 (evaluation).
- **Data and storage:** PostgreSQL 16 + pgvector (HNSW index) + full-text search (tsvector + GIN), Redis.
- **Infra and deploy:** Google Cloud (Cloud Run, Cloud SQL, Compute Engine, Artifact Registry, Secret Manager, Cloud NAT, IAP), Docker multi-stage images, Docker Compose, GitHub Actions, Workload Identity Federation, Vercel.
- **Testing:** pytest (async), pytest-cov, ruff, ESLint, Playwright (browser QA), Lighthouse, custom load-test and benchmark scripts.

## 7. Measured results

Key: "prod" means the live production system, and "local" means this developer machine. Source files are in the repo.

| Metric | Value | How measured | Sample size | Date |
| --- | --- | --- | --- | --- |
| RAGAS faithfulness, standard mode | 0.962 | `eval/run_benchmark.py` against prod. RAGAS 0.4.4, judge qwen/qwen4-35b-a3b on NIM. Source: `eval/results/20261228T064210Z/summary.md` | 32 answerable questions (23 single-hop, 9 multi-hop) | 2026-12-28 |
| RAGAS answer relevancy, standard | 0.887 | same run | 32 | 2026-12-28 |
| RAGAS context precision, standard | 0.876 | same run | 32 | 2026-12-28 |
| RAGAS context recall, standard | 0.938 | same run | 32 | 2026-12-28 |
| RAGAS, agentic mode (partial) | faithfulness 1.000, answer relevancy 0.918, context precision 0.862, context recall 1.000 | same run. The NIM judge quota ran out, so 7 multi-hop samples were not scored. | 25 of 32 (23 single-hop, 2 multi-hop) | 2026-12-28 |
| Correct refusals on unanswerable questions | 1.000 in both modes | same run | 4 questions per mode | 2026-12-28 |
| False-refusal rate on answerable questions | 0.0625 standard, 0.0312 agentic | same run (`results.json`) | 32 per mode | 2026-12-28 |
| Errors during the benchmark | 0 | same run | 72 prod chat requests (36 x 2 modes) | 2026-12-28 |
| Fallback under quota exhaustion | Agentic answers served by primary 3, Groq gpt-oss-20b 10, NIM tier 23 (fallback rate 0.917) | same run. Groq's daily quota ran out mid-run. | 36 agentic answers | 2026-12-28 |
| End-to-end chat latency, standard | p50 2.13 s, p95 2.67 s | same run. Wall clock from a client in India to Cloud Run asia-south1, network included. | 36 | 2026-12-28 |
| End-to-end chat latency, agentic | p50 6.52 s, p95 14.41 s | same run. Mixed serving tiers (NIM tier p50 8.36 s). | 36 | 2026-12-28 |
| Judge calibration, local 4B vs NIM 35B | MAE 0.047 faithfulness, 0.052 answer relevancy, 0.075 context recall, 0.113 context precision (bias -0.104) | Both judges scored the same prod answers. Source: `eval/results/2026-12-28/judge_calibration/README.md` | 49 to 59 pairs per metric | 2026-12-28 |
| Retrieval, dense only (local) | recall@5 0.984, MRR 0.876, p50 13.1 ms | `eval/retrieval_eval.py` on a local DB. Source: `eval/results/retrieval_latest.json` | 32 questions, k=5 | 2026-12-27 |
| Retrieval, hybrid + rerank (local) | recall@5 0.969, MRR 0.865, p50 334.4 ms | same | 32 questions, k=5 | 2026-12-27 |
| Load test, `/health` (prod) | 155.9 requests/s, p95 1.16 s, error rate 0 | `eval/load_test.py`. Source: `eval/results/load/20261227T183148Z_health.json` | 500 requests, concurrency 50 | 2026-12-27 |
| Load test, chatbot info endpoint, a DB read (prod) | 104.4 requests/s, p95 382 ms, error rate 0 | same tool. Source: `eval/results/load/20261227T183145Z_info.json` | concurrency 20 | 2026-12-27 |
| Load test, same endpoint at concurrency 50 (prod) | 136.7 requests/s, error rate 0.193 | Source: `eval/results/load/20261227T183155Z_info.json`. The errors were DB connection-limit errors. The pool was reduced afterwards, but this was not re-measured. | concurrency 50 | 2026-12-27 |
| Rate limiting enforced (prod) | 30 of 60 burst chat requests got HTTP 429 (limit 30/min, Retry-After 15) | Source: `eval/results/load/20261227T183243Z_guardrail.json`, `eval/results/2026-12-27/raw/429_headers.txt` | 60 requests | 2026-12-27 |
| Lighthouse, landing page desktop | 99 / 100 / 100 / 91 (Performance / Accessibility / Best practices / SEO) | Lighthouse 13.9.1 on prod. Source: `eval/results/lighthouse/landing-desktop.report.html` | 1 run | 2026-12-27 |
| Lighthouse, landing page mobile | 89 / 100 / 100 / 91 | same. Source: `eval/results/lighthouse/landing-mobile.report.html` | 1 run | 2026-12-27 |
| Backend tests (local) | 273 passed, 1 skipped, 84% line coverage (3,624 statements, 565 missed) | Command below, run for this file | full suite | 2026-12-28 |
| `/ready` latency (prod) | p50 204 ms, p95 384 ms | 30 sequential HTTPS requests, new TLS connection each, from a client in India. Run for this file. | 30 | 2026-12-28 |
| Chatbot info endpoint latency (prod) | p50 202 ms, p95 210 ms | same method | 30 | 2026-12-28 |
| Frontend production build | 2.8 MB `dist/`; 455.2 KB of JS+CSS gzipped; main bundle 283.67 kB (66.35 kB gzip) | `npm run build`, `du -sh dist`. Run for this file. | 1 build | 2026-12-28 |
| API container image | 1.17 GB compressed, with ML models baked in | Source: `eval/results/2026-12-28/raw/image_size.txt` | 1 image | 2026-12-28 |
| Cloud Run cold start | 21.1 to 31.4 s per new instance | Cloud Run logs. Source: `eval/results/2026-12-27/raw/coldstart_from_logs.txt` | instances in the logs | 2026-12-27 |
| Security review + live QA | 47 findings: 33 fixed, 3 partly fixed, 8 skipped, 3 not real | Agent-run code review and Playwright QA, then fixes (commits 045eb4f to b9f709a) | 47 findings | 2026-12-28 |
| Code size | 6,057 lines of Python app code (70 files), 3,627 lines of tests (22 files), 7,225 lines of Vue/JS (91 .vue files), 6 Alembic migrations | `wc -l` over the source folders | - | 2026-12-28 |

Commands run for this file:

```
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5555/quickq_it_test uv run pytest --cov=app -q
  -> TOTAL 3624 565 84% ; 273 passed, 1 skipped in 30.28s
python3 latency script (30 x GET /ready and 30 x GET /api/v1/chat/web/<demo id>/info on prod)
  -> /ready: p50 204 ms, p95 384 ms, min 107, max 414, all 200
  -> /info: p50 202 ms, p95 210 ms, min 102, max 210, all 200
cd frontend && npm run build && du -sh dist
  -> built in 648ms ; 2.8M dist ; gzip total js+css 455.2 KB
```

## 8. Hard problems solved

1. **The LLM models disappeared.**
   - Problem: the original Groq models (`llama-3.3-70b-versatile`, `llama-3.1-8b-instant`) started returning 404. Groq had retired them, and the NIM model was end-of-life too.
   - What I tried: I listed the models still available and tested each live for chat, tool calling and latency.
   - What worked: a chain of `gpt-oss-120b` -> `gpt-oss-20b` on Groq, then NVIDIA NIM `qwen4-35b-a3b` as a slow last resort, with a circuit breaker.
   - Result: during the prod benchmark, Groq's daily quota ran out mid-run, and the fallback tiers served 33 of 36 agentic answers. There were 0 errors across all 72 requests.

2. **The evaluator was fake.**
   - Problem: the original "RAGAS" code only counted word overlap.
   - What I tried: real RAGAS with a Groq judge, but the free tier allows about 100 requests a day per model.
   - What worked: per-sample score caching and resume, two-phase runs (collect answers, then score), moving the judge to NVIDIA NIM, and a circuit breaker. The breaker fixed a 2.5-hour stall, where bare 429 errors were retried about 2 minutes per metric.
   - Result: all 4 RAGAS metrics measured on 32 prod answers in standard mode (faithfulness 0.962).

3. **Could a small local model judge instead?**
   - Problem: the judge's API quota kept running out.
   - What I tried: I scored the same prod answers with a local 4B model on a 4 GB laptop GPU and compared it with the 35B NIM judge.
   - What worked: it is close for 3 metrics (MAE 0.047 to 0.075), but it under-scores context precision by about 0.10. It is now a validated free option, and the official numbers use the 35B.
   - Result: the judge choice is backed by data, not a guess.

4. **An admin-takeover hole.**
   - Problem: a security review found that anyone registering the configured admin email first would become admin, because emails were not verified.
   - What I did: the hole was closed on prod within minutes by removing that setting. A database check confirmed 0 admins had been created.
   - What worked: admin rights now come only from an audited CLI job that needs cloud access.
   - Result: part of 33 fixes from 47 review and QA findings.

5. **The database ran out of connections under load.**
   - Problem: at concurrency 50, the chatbot info endpoint had an error rate of 0.193, caused by "too many connections" errors.
   - Cause: 3 Cloud Run instances x a 5+5 connection pool exceeded db-f1-micro's limit.
   - What I changed: the pool is now 3+2. This was not re-measured.
   - Result: at concurrency 20, the same endpoint served 104.4 requests/s with 0 errors.

6. **Hybrid search did not help.**
   - Problem: I expected hybrid search plus reranking to beat dense-only retrieval.
   - What I measured: on the 10-document knowledge base, dense-only had recall@5 0.984, against 0.969 for hybrid + rerank, and reranking added about 320 ms at p50.
   - What I did: I kept it as an admin-configurable setting and reported the result honestly.

## 9. Resume bullets

- Built and deployed QuickQ, a multi-tenant RAG SaaS (FastAPI, pgvector, Vue 3) on Google Cloud Run, scoring 0.962 RAGAS faithfulness on 32 production questions.
- Engineered a three-tier LLM fallback with a circuit breaker; when Groq quota ran out mid-benchmark, 72 production requests completed with 0 errors.
- Replaced a fake word-overlap evaluator with real RAGAS scoring, adding quota-aware caching and resume; measured all four metrics on production answers.
- Hardened auth, rate limiting, SSRF-safe ingestion and guardrails; fixed 33 of 47 security-review and QA findings, including an admin-takeover bug.
- Automated keyless CI/CD with GitHub Actions and Workload Identity Federation, deploying API, worker and frontend on every push; backend has 273 tests, 84% coverage.

## 10. Portfolio copy

- Headline: Docs in, cited answers out
- Blurb: QuickQ turns your documents into a chatbot that cites its sources. It has agentic retrieval, guardrails, rate limits, an admin console, and answer quality measured with RAGAS.
- Top 3 metrics:
  - 0.962 RAGAS faithfulness score (standard mode)
  - 0 errors in 72 production requests
  - 84% backend test coverage
- Stack line: FastAPI, PostgreSQL + pgvector, Vue 3, Google Cloud Run, Groq + NVIDIA NIM, RAGAS

## 11. Visual assets

**New screenshots, saved to `portfolio_assets/`**
- Captured from the live site on 2026-12-28 with Playwright. Desktop is 1440x900 at 2x, mobile is 390x844 at 3x. No chat messages were sent, and no personal data appears.
- `portfolio_assets/desktop-landing-hero.png`: hero headline plus the live demo chat panel with suggested questions.
- `portfolio_assets/desktop-landing-dark.png`: the same hero in dark mode.
- `portfolio_assets/desktop-features.png`: features section.
- `portfolio_assets/desktop-how-it-works.png`: "how it works" section.
- `portfolio_assets/desktop-metrics.png`: the landing page metrics section (RAGAS, latency, retrieval cards).
- `portfolio_assets/desktop-chat-widget.png`: standalone embeddable chat page for the demo bot.
- `portfolio_assets/mobile-landing.png`: landing page on mobile.
- `portfolio_assets/mobile-chat-widget.png`: chat widget on mobile.

**Copied from `media/screenshots/` (earlier captures)**
- `portfolio_assets/landing-demo-chat.png`: an agentic answer with the agent-steps timeline and citation chips. This was captured before the chat-layout fix, so the hero area looks shifted.
- `portfolio_assets/playground.png`: the chatbot playground.
- `portfolio_assets/knowledge-base.png`: the knowledge-base upload page.
- `portfolio_assets/admin-overview.png`: the real prod admin console. The KPIs reflect test and benchmark traffic, and a test admin account name shows at the bottom left.

**Elsewhere in the repo**
- `media/screenshots/`: dashboard, api-keys, admin-settings, chat-mobile, landing-dark, landing-hero (10 files).
- `media/video/previews/quickq-a-sources-preview.gif`, `quickq-b-support-desk-preview.gif` and `quickq-c-numbers-preview.gif`: 960 px, 12 s highlights of the three films.
- Full films (MP4, 1920x1080): on release v1.0.0 (links in section 2). They were built with HyperFrames from real prod screen captures and measured numbers.
- Architecture diagram: a Mermaid flowchart and an agentic sequence diagram inside `README.md`. There is no image file; the old PNG was removed as outdated.

A demo clip storyboard is not needed, because three demo videos already exist.

## 12. Skills demonstrated

RAG, Agentic RAG, LLM evaluation (RAGAS), Vector search (pgvector), Hybrid search and reranking, LLM fallback and resilience, Guardrails and prompt-injection defense, FastAPI, Async Python, PostgreSQL, Celery and Redis, Vue 3, Google Cloud Run, CI/CD (GitHub Actions + Workload Identity Federation), Docker, Security hardening.

## 13. Things NOT to claim

- **No real users.**
  - Production has 4 user accounts: the demo bot owner, a QA account, a test account and a temporary admin used for screenshots.
  - All production traffic so far is QA, benchmark and test traffic.
  - Do not claim customers, adoption or revenue. There is no billing.
- **Small evaluation set.**
  - The knowledge base has 10 documents written for the project.
  - The test set has 36 questions: RAGAS covers 32 answerable ones, and 4 are unanswerable.
  - Do not present the scores as general-purpose accuracy.
- **Agentic mode is not proven better.**
  - Its scores look higher, but only 25 of 32 samples were scored, including just 2 of 9 multi-hop questions.
  - It is also slower: p50 6.52 s against 2.13 s for standard.
- **Hybrid search and reranking did not improve retrieval** on this small knowledge base (local measurement).
- **Local-only numbers:** the retrieval ablation, the judge calibration, test count and coverage, and code size. Say "local" when you quote them.
- **Lighthouse scores are from before the later SEO and accessibility fixes.** They were not re-measured. Do not claim a 100 SEO score.
- **The DB connection-pool fix was not re-measured** at concurrency 50.
- **Load tests covered only `/health` and the chatbot info endpoint**, not the chat endpoint. Do not claim chat throughput.
- **Latency was measured from one client location** (India, near the asia-south1 region).
- **Estimated LLM cost** in the admin console comes from token counts and list prices. It is not a bill.
- **Unmeasured landing-page copy:** "Ready in about two minutes" and "Free forever" are marketing lines, not measurements.
- **Known gap (SEC-2):** restricted-chatbot access trusts unverified sign-up emails until email verification is added.
- **Do not claim every line was hand-written.**
  - The first version (Jun to Aug 2026) was written by hand.
  - The production hardening, tests, infrastructure, UI redesign, evaluation tooling and videos (Dec 2026) were built with AI coding agents that I directed and reviewed. 27 of 41 commits carry an AI co-author trailer.
- **The three-tier fallback was exercised by real quota exhaustion during the benchmark,** not by a dedicated chaos test.
