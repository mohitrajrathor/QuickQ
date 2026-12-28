---
name: rag-chatbot-saas-coding
description: >-
  Coding standards, architecture, API contracts and implementation rules for QuickQ, the multi-tenant RAG chatbot SaaS (Groq + fallback + NVIDIA NIM last resort, agentic RAG, hybrid search, guardrails, rate limiting, admin console).
  Use this skill whenever writing, refactoring, or reviewing backend (FastAPI/Python), frontend (Vue 3/JS), background worker (Celery), or database (PostgreSQL/pgvector) code for this repository.
---

# RAG Chatbot SaaS — Coding & Implementation Skill

This skill defines the coding standards, architectural rules, and implementation practices for the **RAG-Based Chatbot SaaS Platform**. All code written or modified in this repository must strictly adhere to these guidelines.

---

## 1. Core Engineering Philosophy

- **Simple & Readable over Clever**: If a line or block of code requires a pause to understand, rewrite it flatly and clearly.
- **No Over-Engineering**: Do not build factories, generic plugin systems, or unnecessary abstraction layers. Build single, concrete implementations for current requirements (e.g., one chatbot service, one retriever).
- **Working First, Perfect Never**: Focus on clean, working functionality over gold-plating.
- **Flat Over Nested**: Avoid deep nesting. Prefer early returns, guard clauses, and flat control flow.

---

## 2. Python & FastAPI Backend Standards (`/backend` or `/app`)

### Naming Conventions
- Variables & Functions: `snake_case`
- Classes: `PascalCase`
- Constants: `UPPER_SNAKE_CASE`
- Private / Internal Helpers: `_leading_underscore`

### Type Hints & Function Structure
- Add clear type hints to all function signatures using built-ins (`list[str]`, `dict`, `str | None`). Avoid overly complex generics.
- Keep functions short (< 30 lines). Each function must perform exactly **one job**.
- Use early returns to keep logic flat.

### Classes vs Functions
- Use classes **only when managing internal state** (e.g., `EmbeddingModel` holding a loaded model in memory).
- Use plain functions for stateless logic (e.g., text validation, prompt formatting).

### Error Handling & Logging
- Wrap all external network/DB calls (LLM API, pgvector queries, file reads) in `try/except`.
- Catch specific exceptions (e.g., `groq.APIError`, `SQLAlchemyError`). Never use bare `except:`. Never log secrets (API keys, tokens, passwords).
- Log failures with context and return standard HTTP exceptions (`HTTPException`).

### FastAPI Route Handlers
- Keep route handlers **thin**: validate input, delegate business logic to `services/`, and return response models.
- Always use Pydantic models for request and response serialization.
- Use `async def` for route handlers and I/O-bound functions (database, external HTTP calls).

---

## 3. Vue 3 & JavaScript Frontend Standards (`/frontend`)

### Naming Conventions
- Variables & Functions: `camelCase`
- Components: `PascalCase` (both filename and component name, e.g., `ChatWindow.vue`)
- Constants: `UPPER_SNAKE_CASE`

### Vue Component Architecture
- Always use Vue 3 Composition API with `<script setup>`. Do NOT use Options API.
- Keep components focused (< 150 lines). Split large components into smaller, single-responsibility components.
- Always define typed props with `defineProps`.

### API & State Management
- Never call API endpoints (e.g. `axios`) directly inside Vue components. Place all HTTP calls in `services/` (e.g., `services/chatbot.js`).
- Always handle `loading` and `error` states explicitly in the UI.
- Use **Pinia stores** only for global state shared across multiple routes (e.g., user auth, active token). Use component-local `ref()` for UI state (e.g., modal visibility, form fields).

---

## 4. Architectural & Component Guidelines

### Module map (backend/app)
| Area | Module(s) | Notes |
| --- | --- | --- |
| Settings | `core/config.py` | Pydantic settings from env. RAG-specific knobs live in the `# --- RAG settings ---` block. Production refuses to start with a weak `SECRET_KEY` or `DEBUG=true`. |
| Runtime-tunable settings | `services/platform_settings.py` | `get_platform_settings(db)` returns `PlatformSettings` (single DB row, ~30s cache, admin-editable via `PUT /admin/settings`, validated partial updates + audit log). Read per-request knobs (models, top_k, guardrails, rate limit, agentic caps, maintenance) from here, not from env. |
| DB | `core/database.py`, `models/`, `alembic/` | Async SQLModel + asyncpg. **Alembic owns the schema** (no `create_all`). Every model change needs a migration in the single linear chain; verify with `alembic upgrade head` + `alembic check`. |
| Auth / access | `api/deps.py` | `get_current_user`, `get_optional_user`, `get_current_admin` (403), `get_owned_chatbot`, `get_chatbot_from_api_key` (X-API-Key or `Bearer sk_...`, SHA-256 + `hmac.compare_digest`), `maintenance_guard` (applied per router in `main.py`). |
| Rate limiting | `core/rate_limit.py` | `Depends(rate_limit("chat"))`: Redis sliding window keyed by a *verified* API key (only with `by_api_key=True` on API-key routes), then user, then IP. `daily_chat_quota()` / `consume_daily()` cap per-identity daily LLM spend. 429 + `Retry-After`/`X-RateLimit-*`. Limit from platform settings. **Fails open** if Redis is down. Auth routes have their own per-IP limit. |
| Observability | `core/metrics.py`, `core/middleware.py`, `core/logging_config.py`, `core/health.py` | JSON logs with `request_id` (X-Request-ID), Prometheus `/metrics`, `/health` (liveness), `/ready` (DB + Redis). Define new metrics only in `core/metrics.py` with the `quickq_` prefix. |
| Usage / KPIs | `services/usage.py`, `services/admin_kpis.py`, `services/audit.py` | Every chat outcome calls `record_query(...)` (never raises) -> `query_logs`, which feeds `/admin/kpis`. Admin mutations call `add_audit_log` in the same transaction. |
| Ingestion | `services/ingestion/{extractor,chunker,embedder,vector_store}.py`, `tasks/ingest_task.py` | `extract_pages()` keeps PDF page numbers -> `chunks.page`. URL fetch is SSRF-protected (public IPs only, pinned IP, re-validated redirects). Re-ingestion replaces a document's chunks in one transaction. |
| Retrieval | `services/rag/{retriever,reranker}.py` | Dense pgvector cosine (HNSW) + Postgres full-text (`chunks.content_tsv`, GIN) fused with reciprocal rank fusion; optional flashrank rerank. BGE query prefix on queries. Toggles: `hybrid_search_enabled`, `rerank_enabled`, `top_k`. |
| Generation | `services/rag/{pipeline,prompt_builder,llm_provider}.py` | `run_chat(db, chatbot, ChatRequest, ...)` is the single entry point (routes and eval use it). Numbered sources, inline `[n]` citations, per-request canary. Follow-ups are rewritten to standalone questions with the small model using client-sent `history` (max 10 turns). |
| Agentic mode | `services/rag/agent.py` | Bounded tool-calling loop (Groq, or NIM when both Groq models fail) (`search_knowledge_base`, `final_answer`) capped by `agentic_max_steps`; emits `plan/search/rewrite/reflect/answer` steps; final answer reuses the standard generator so citations, streaming and output guardrails are shared. |
| Guardrails | `services/guardrails/{classifier,injection,guard}.py` | Input: toxic-bert (all labels, `toxicity_threshold`) + prompt-injection patterns over message and history. Output: canary / system-prompt leak check. Streaming releases text sentence-by-sentence only after checks pass. |
| Eval | `services/eval/*`, `tasks/eval_task.py`, `eval/` | Real RAGAS (>=0.4.4): Faithfulness, ResponseRelevancy, LLMContextPrecisionWithReference, LLMContextRecall with an NVIDIA NIM judge (`EVAL_JUDGE_PROVIDER=nim`, default `qwen/qwen4-35b-a3b`; `groq` also supported), throttled + disk-cached + resumable. `eval/run_benchmark.py` and `eval/retrieval_eval.py` produce the only numbers allowed in README/landing (`eval/publish_metrics.py`). |

### LLM: Groq first, NVIDIA NIM as a slow last resort
- Chain (`LLMClient` in `llm_provider.py`): Groq primary `openai/gpt-oss-120b` -> Groq fallback `openai/gpt-oss-20b` -> NVIDIA NIM `qwen/qwen4-35b-a3b` (OpenAI-compatible, `NIM_BASE_URL`, `openai` SDK). Models overridable in platform settings (`llm_primary_model`, `llm_fallback_model`, `nim_model`); NIM tier needs `fallback_enabled`, `nim_fallback_enabled` and `NIM_API_KEY` (env alias `NVIDIA_NIM_KEY`).
- **NIM is never first** (TTFT 5-30s) and never used for the prompt guard or follow-up condensation. It gets one attempt, no retries, its own `NIM_TIMEOUT_SECONDS` (60), thinking disabled (`chat_template_kwargs.enable_thinking=false`), `stream_options.include_usage`. Any NIM API/timeout error ends in `LLMError` (clean 503 / error event).
- Groq failover: 429, 413 (TPM) and model-unavailable 404/400 -> next tier immediately; 5xx/timeout/connection -> bounded jittered retries, then next tier; a circuit breaker on the primary routes to the fallback (then NIM) for a cool-down after repeated primary failures. Streaming only fails over before the first token. Groq 400/401 are surfaced, not masked (NIM is not tried).
- Chat UI: `done.provider == "nim"` shows a "slow fallback" badge; no event for >4s before the first token shows "Primary models are busy - using a slower backup model...".
- Results always report `model`, `provider` (`groq`|`nim`; `nim` if any call of the request used NIM), `fallback_used` and token usage; `provider` is in the JSON response, the SSE `done` event and `query_logs.provider` (admin KPIs `by_provider`). Metrics `LLM_FALLBACK_TOTAL` / `LLM_PROVIDER_TOTAL` / `LLM_TOKENS_TOTAL` via `services/rag/telemetry.py`.
- Without `GROQ_API_KEY` the chat API returns a clean 503 (`"The language model is not configured on this server."`) and still writes a `query_logs` row (NIM alone is not enough). Tests must mock the LLM (`tests/test_rag_fakes.py`, inject `nim_client=`); never call Groq or NIM from tests.

### Chat API contract
- `POST /api/v1/chat/{id}` (API key) and `POST /api/v1/chat/web/{id}` (public, or Bearer for restricted bots; owner always allowed). Body `{message (1..4000), mode?: standard|agentic, history?: [{role, content}] (<=10), stream?: bool}`.
- JSON response `{answer, sources:[{id, content, source, page, score}], mode, model, provider, fallback_used, latency_ms, steps, blocked}`. SSE (`text/event-stream`) events: `step`, `sources`, `token {t}`, `done {mode, model, provider, fallback_used, latency_ms, blocked, message?}`, `error {message}` (no `done` after `error`). When `done.blocked` is true the client replaces streamed text with `done.message`.
- `GET /api/v1/chat/web/{id}/info` -> `{id, name, access_type, agentic_enabled, default_mode, welcome_message}`.

### Admin API (`/api/v1/admin`, `get_current_admin`)
`kpis?range=24h|7d|30d`, `users` (+PATCH, no self-demote/deactivate), `chatbots` (+PATCH), `settings` (GET/PUT), `query-logs`, `audit-logs`, `system`. Sign-up never grants admin (emails are unverified); promote with `scripts/promote_admin.py`. Lists accept `page` (1-based) and `page_size` (<=100) and return `{items, total}`.

### Async Background Tasks
- Celery + Redis for ingestion (`tasks.ingest_document`) and RAGAS eval (`tasks.run_eval`); tasks register via `include=` in `celery_app.py`. Workers use `NullPool` because each task runs its own event loop.
- `TASKS_INLINE=true` runs them in-process (tests, single-container deploys). Frontend polls status endpoints.

### Security & Access Controls
- bcrypt password hashes (8..72 bytes), identical error + timing for unknown email vs wrong password.
- API keys: SHA-256 hash stored, `key_prefix` for display, plaintext shown once.
- Strict tenant isolation in every query (owner checks via `get_owned_chatbot`).
- Uploads: size cap (413), extension + magic-byte check (pdf/docx/txt/md), per-chatbot doc limit, per-user storage cap.
- Security headers + strict CORS allowlist (`BACKEND_CORS_ORIGINS`, `CORS_ORIGIN_REGEX`); `/docs` off in production unless `DOCS_ENABLED`.

### Deployment
- Backend: Docker image (CPU-only torch, models baked in, non-root) -> Artifact Registry -> Cloud Run `quickq-api` (project `quickq-519015`, region `asia-south1`) with Cloud SQL Postgres 16 + pgvector. Migrations run as Cloud Run job `quickq-migrate` before each deploy. LLM keys come from Secret Manager (`quickq-groq-api-key`, `quickq-nim-api-key`), added to Cloud Run / the worker `.env` only when a version exists. Celery worker + Redis run on VM `quickq-worker`. See `infra/README.md`.
- Frontend: Vercel (`frontend/vercel.json`, SPA rewrites, strict CSP: keep scripts external, no inline `<script>`).
- CI (`.github/workflows/ci.yml`): ruff, alembic upgrade, pytest with coverage, frontend lint + build, Docker build + smoke. Deploy (`deploy.yml`) runs after CI on `main` via Workload Identity Federation.
- Dependencies: Python via `uv` (`uv lock`, then regenerate `requirements.txt` with `uv export`); frontend lockfile must be generated with Node 22 / npm 10 (`npm ci` in CI fails otherwise).

---

## 5. Project-Wide Strict Rules

1. **Zero Hardcoding**: Secrets, URLs and infra config come from env (`core/config.py`); runtime-tunable knobs (models, thresholds, limits, feature toggles) come from `PlatformSettings`.
2. **Tests**: Every change keeps `uv run pytest` and `uv run ruff check .` green. DB tests run when `TEST_DATABASE_URL` is set (conftest runs `alembic upgrade head`). Mock the LLM.
3. **No invented metrics**: README/landing numbers come only from committed result files produced by `eval/` scripts.
4. **Clean Debugging**: Remove all `print()` statements and `console.log()` before committing code.
5. **Modular File Structure**: One file per logical unit (e.g., `extractor.py`, `chunker.py`, `embedder.py`).
6. **No Dead Code**: Remove unused functions or draft code immediately.
7. **Forbidden Anti-Patterns**:
   - Do NOT implement repository patterns over SQLAlchemy for v1.
   - Do NOT create factory-of-factories, metaclasses, or custom decorator protocols.
   - Do NOT add redundant docstrings or `__repr__` methods to every class.
