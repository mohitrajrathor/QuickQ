# QuickQ evaluation

Everything needed to reproduce QuickQ's quality and performance numbers. Every number we publish is
produced by these scripts against a running deployment and is stored here with the date it was measured.

| Path | What it is |
| --- | --- |
| `datasets/quickq_kb/*.md` | Knowledge base for the public **QuickQ Assistant** demo chatbot (10 docs about QuickQ itself) |
| `datasets/quickq_testset.json` | 36 questions with reference answers: 23 single-hop, 9 multi-hop (need 2+ docs), 4 unanswerable |
| `run_benchmark.py` | Runs the test set through the real chat API and scores it with real RAGAS |
| `retrieval_eval.py` | Retrieval-only eval (no LLM): hit@k, doc recall@k, MRR and latency for dense / hybrid / hybrid+rerank |
| `load_test.py` | Small concurrent load test (throughput, p50/p95/p99, error rate, 429s) |
| `results/<timestamp>/` | `results.json` (every answer, context, latency, score) and `summary.md` per run |
| `results/latest.json` | Summary of the most recent benchmark |
| `results/retrieval_latest.json` | Summary of the latest retrieval-only eval (`results/retrieval/<ts>.json` has per-question rows) |
| `results/metrics.json` | Compact per-mode summary read by the frontend and the README (null until the first real run) |

## How scoring works

- **Answers** come from the production pipeline over HTTP (`POST /api/v1/chat/web/{id}` or the API-key endpoint),
  so retrieval, guardrails, LLM fallback and agentic mode are all exercised exactly as users see them.
- **RAGAS 0.4** metrics (`backend/app/services/eval/`): `faithfulness`, `answer_relevancy` (ResponseRelevancy),
  `context_precision` (LLMContextPrecisionWithReference) and `context_recall` (LLMContextRecall).
  Judge LLM: Groq via `langchain-groq` (`EVAL_JUDGE_MODEL`, default `qwen/qwen3.8-27b`).
  Embeddings for answer relevancy: the same local `BAAI/bge-small-en-v1.5` used for retrieval.
- RAGAS scores cover **answerable** questions. The 4 unanswerable questions are scored with
  **refusal accuracy** (did the bot say the docs do not cover it). We also report the false-refusal rate on
  answerable questions so a bot cannot score well by refusing everything.
- **Latency** is client-side wall clock per request (includes network), reported as p50/p95; the server-side
  `latency_ms` is recorded too.

## Running

Run from `backend/` so the backend environment (ragas, langchain-groq, `.env` with `GROQ_API_KEY`) is used.

```bash
cd backend
uv run python -m scripts.seed_demo                      # idempotent; prints VITE_DEMO_CHATBOT_ID=...
uv run python ../eval/run_benchmark.py --dry-run         # validate inputs, no network
uv run python ../eval/run_benchmark.py --api-url http://localhost:8000 --chatbot-id <id>

# Retrieval ablation (needs an admin account; settings are restored afterwards)
ADMIN_PASSWORD=... uv run python ../eval/run_benchmark.py --api-url https://<api> --chatbot-id <id> \
    --variants standard,agentic,standard_dense,standard_hybrid_norerank --admin-email you@example.com

# Retrieval only: talks to DATABASE_URL directly, no LLM calls, no quota
uv run python ../eval/retrieval_eval.py --chatbot-id <id>

# Load test: default target is the guardrail path (blocked before any LLM call, so no Groq quota is used)
uv run python ../eval/load_test.py --api-url https://<api> --chatbot-id <id> --concurrency 20 --requests 60
uv run python ../eval/load_test.py --api-url https://<api> --target health --concurrency 50 --requests 500
```

Variants: `standard`, `agentic`, `standard_dense` (hybrid search and rerank off), `standard_hybrid_norerank`.

## Staying inside the Groq free tier

The chat model and the judge share one Groq key. Free-tier limits are per model (requests per minute and
tokens per day), and one RAGAS sample costs several judge calls (faithfulness 2, answer relevancy 1 per
`EVAL_ANSWER_RELEVANCY_STRICTNESS`, context precision 1 per retrieved chunk, context recall 1).

- Chat calls are paced with `--chat-rpm` (default 8/min); 429s are retried after `Retry-After`.
- Judge calls are throttled to `EVAL_RPM` (default 25/min), retried on 429 honoring `Retry-After`, and run
  with `EVAL_MAX_WORKERS` (default 2) samples in flight.
- If the provider asks to wait longer than `EVAL_MAX_RETRY_WAIT_SECONDS` (default 90s, typically the daily
  token cap) the run stops cleanly and keeps partial results.
- Every metric score is cached on disk (`eval/.cache/ragas` for the benchmark, `EVAL_CACHE_DIR` for the
  worker), so re-running resumes without paying for finished samples.
- Two-phase run: `--skip-scoring` collects answers now, `--score-only results/<ts>/results.json` scores later.
- Use `--limit N` for a quick smoke run, or point `EVAL_JUDGE_MODEL` at a different Groq model so the judge
  does not consume the chat model's daily quota.

| Env var | Default | Meaning |
| --- | --- | --- |
| `EVAL_JUDGE_MODEL` | `qwen/qwen3.8-27b` | Groq judge model |
| `EVAL_RPM` | 25 | Judge requests per minute |
| `EVAL_MAX_WORKERS` | 2 | Samples scored concurrently |
| `EVAL_MAX_RETRIES` | 5 | Retries per metric |
| `EVAL_MAX_RETRY_WAIT_SECONDS` | 90 | Longer Retry-After stops the run (quota exhausted) |
| `EVAL_ANSWER_RELEVANCY_STRICTNESS` | 1 | Questions generated per answer for answer relevancy |
| `EVAL_CACHE_DIR` | `.eval_cache` | Per-sample score cache |
| `EVAL_MAX_QUESTIONS` | 100 | Max rows per CSV uploaded through the eval API |

## In-app evaluations

Chatbot owners can upload a CSV (`question,ground_truth`) at `POST /api/v1/chatbots/{id}/eval` (optional form
field `mode=standard|agentic`). A Celery task runs each question through the pipeline (without counting it as
user traffic), scores it with the same engine and stores per-question scores. Runs are resumable: re-dispatching
a run skips questions that already have scores.
