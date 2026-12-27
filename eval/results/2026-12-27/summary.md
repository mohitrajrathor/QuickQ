# QuickQ production benchmark - 2026-12-27 (UTC)

Target: production API `https://quickq-api-93498541526.asia-south1.run.app` (Cloud Run, asia-south1),
public demo chatbot `9035ce51-73b6-49f1-a57c-dfc7aae632d2` ("QuickQ Assistant", 10 KB docs from
`eval/datasets/quickq_kb`). Every number below comes from a file in this repo; raw outputs are in `raw/`.

## 1. Groq quota (the constraint that sized this run)

Measured with one `max_tokens=1` request per model (`raw/quota_probe.py`), reading
`x-ratelimit-*` headers. Limits per model: 100 requests/day, 8,000 tokens/min (prompt guard: 15,000 TPM).

| When (UTC) | gpt-oss-120b (primary) | gpt-oss-20b (fallback) | qwen3.8-27b (judge) | prompt-guard-2-86m | Source |
| --- | --- | --- | --- | --- | --- |
| 18:01 before run | 70 | 99 | 76 | 99 (18:02) | `raw/groq_quota_before.json`, `raw/groq_quota_promptguard_before.json` |
| 18:30 after answer collection | 8 | - | 69 | 69 | `raw/groq_quota_after_collection.json` |
| 18:44 before scoring pass 2 | not probed (saved 1 call) | 98 | 43 | - | `raw/groq_quota_before_scoring.json` |
| 18:59 after scoring | not probed | - | 12 | - | `raw/groq_quota_after_scoring.json` |

Plan: 10 questions stratified 5 single-hop / 3 multi-hop / 2 unanswerable (`q01,q05,q10,q14,q19,q23,q26,q29,q33,q35`),
both modes on the same questions = 20 prod chat calls, paced at 0.75 chat/min. The primary model's remaining requests fell by 62
(70 -> 8) between 18:01 and 18:30, which covers the 20 benchmark chats plus any other traffic in that window
(at most ~3.1 Groq calls per chat on average) (standard 2 steps, agentic 4.4 steps avg).
**This left 8% of the primary model's daily quota, below the 15% reserve the plan targeted** (see findings).

Judge: `qwen/qwen3.8-27b` only (no second judge used). Only `faithfulness` and `context_recall` were scored
(`EVAL_METRICS=faithfulness,context_recall`); the judge consumed ~3 calls per sample and has 12 requests left,
which is not enough for `answer_relevancy` (>=16 calls) or `context_precision` (~5 calls/sample, ~80 calls).
gpt-oss-20b was not used as a judge so the demo keeps its fallback capacity.

## 2. RAGAS + end-to-end latency on prod (ragas 0.4.4, judge qwen/qwen3.8-27b)

Source: `eval/results/20261227T182913Z/results.json` (summary also in `results/latest.json`, `results/metrics.json`).
n = 10 questions per mode; RAGAS covers the 8 answerable ones, refusal accuracy the 2 unanswerable ones.
Latency is client-side wall clock from India to asia-south1 (includes network); server = API-reported `latency_ms`.

| Metric | standard | agentic |
| --- | --- | --- |
| Faithfulness (n=8) | 0.986 | 0.975 |
| Context recall (n=8) | 0.938 | 0.938 |
| Single-hop faithfulness / recall (n=5) | 1.000 / 1.000 | 1.000 / 1.000 |
| Multi-hop faithfulness / recall (n=3) | 0.963 / 0.833 | 0.933 / 0.833 |
| Answer relevancy | not measured (quota) | not measured (quota) |
| Context precision | not measured (quota) | not measured (quota) |
| Refusal accuracy, unanswerable (n=2) | 1.000 | 1.000 |
| False-refusal rate, answerable (n=8) | 0.125 (q23, partial) | 0.125 (q23, partial) |
| Fallback rate (fallback_used) | 0.000 | 0.000 |
| Errors / 429 retries | 0 / 0 | 0 / 0 |
| Avg pipeline steps | 2.0 | 4.4 |
| p50 / p95 wall ms | 2,243 / 5,627 | 3,078 / 3,681 |
| p50 / p95 server ms | 2,071 / 5,394 | 2,868 / 3,467 |

Notes: the standard p95 is driven by the first request of the run (7,677 ms, `raw/collect_stdout.txt`).
q23 (multi-hop 403 + 429) was answered half: both modes said the docs do not give the rate-limit status code,
although `05_api_reference.md` documents HTTP 429; context recall 0.5 on that sample in both modes.
All 20 answers came from `openai/gpt-oss-120b`.

## 3. Retrieval ablation (no LLM) - ran LOCALLY

`retrieval_eval.py` against the local docker Postgres (`localhost:5555`, demo KB seeded with `seed_demo.py`),
local BGE embeddings/reranker on this machine; 32 answerable questions, top_k=5.
Source: `eval/results/retrieval/20261227T180339Z.json` (summary `eval/results/retrieval_latest.json`, log `raw/retrieval_stdout.txt`).

| Config | Hit@5 | Doc recall@5 | MRR | Multi-hop doc recall (n=9) | p50 ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- |
| dense (vector only) | 1.000 | 0.984 | 0.876 | 0.944 | 13.1 | 15.8 |
| hybrid (dense + FTS, RRF) | 0.969 | 0.938 | 0.859 | 0.889 | 18.0 | 23.0 |
| hybrid + rerank | 1.000 | 0.969 | 0.865 | 0.889 | 334.4 | 547.4 |

On this 10-doc KB, hybrid and rerank do not beat dense-only; rerank adds ~320 ms p50. An earlier run
(`results/retrieval/20261227T165130Z.json`) gave slightly different hybrid / rerank numbers on the same data.

## 4. Load test on prod (no LLM quota used)

Source files in `eval/results/load/`, stdout in `raw/load_stdout.txt`. Prod: Cloud Run min 1 / max 3 instances,
concurrency 20, 1 uvicorn worker, DB pool 5+5 per process, Cloud SQL `db-f1-micro`.

| Target | Concurrency | Requests | RPS | p50 ms | p95 ms | p99 ms | Error rate | 429s | Status | File |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| /ready | 20 | 200 | 4.8 | 83.9 | 10,959.6 | 30,581.1 | 0.035 | 0 | 200x193, 500x7 | `load/20261227T183142Z_ready.json` |
| /info | 20 | 200 | 104.38 | 154.9 | 381.8 | 746.6 | 0.000 | 0 | 200x200 | `load/20261227T183145Z_info.json` |
| /health | 50 | 500 | 155.87 | 109.0 | 1,157.7 | 1,866.1 | 0.000 | 0 | 200x500 | `load/20261227T183148Z_health.json` |
| /ready | 50 | 300 | 103.96 | 287.2 | 1,186.4 | 1,350.1 | 0.217 | 0 | 200x235, 500x65 | `load/20261227T183152Z_ready.json` |
| /info | 50 | 300 | 136.7 | 242.4 | 740.4 | 1,108.8 | 0.193 | 0 | 200x242, 500x58 | `load/20261227T183155Z_info.json` |
| chat, guardrail-blocked | 20 | 60 | 83.43 | 235.8 | 396.1 | 405.7 | 0.000* | 30 | 200x30, 429x30 | `load/20261227T183243Z_guardrail.json` |

\* `load_test.py` does not count 429 as an error. The guardrail run proves the prod rate limiter: exactly 30 of 60
requests passed and 30 got `429` with `retry-after: 15`, `x-ratelimit-limit: 30`, `x-ratelimit-remaining: 0`
(`raw/429_headers.txt`); guardrail block rate 1.0 (heuristic block, no Groq call).

The 500s are `asyncpg.exceptions.TooManyConnectionsError: remaining connection slots are reserved for roles with
the SUPERUSER attribute` (`raw/cloudrun_500_unhandled_error.txt`), after Cloud Run autoscaled from 1 to 3 instances
at 18:31:01 (`raw/cloudrun_scaleout_during_load.txt`).

## 5. Cold vs warm

- Cloud Run instance cold start (`Starting new instance` -> `STARTUP HTTP probe succeeded`, from logs):
  21.1 s (rev 00002, rollout), 31.3 s and 31.4 s (revs 00003/00004, min instance) - `raw/coldstart_from_logs.txt`;
  41.3 s for the two autoscaled instances during the load test (18:31:01 -> 18:31:42) - `raw/cloudrun_scaleout_during_load.txt`.
  With min-instances 1 normal users hit a warm instance; the /ready c=20 p95/p99 (11.0 s / 30.6 s) is requests queued
  behind that scale-out.
- `/ready` from this client (`raw/ready_cold_warm.txt`): new TCP+TLS connection per request median 251 ms
  (max 269 ms, n=10); keep-alive median 88 ms after a 287 ms first request (n=10).

## 6. Not measured / resume

- `answer_relevancy` and `context_precision` for the same 16 samples. Resume after the qwen quota resets
  (`x-ratelimit-reset-requests` was 21h7m at 18:59 UTC), from `backend/`, cache keeps the finished metrics:

```bash
EVAL_JUDGE_MODEL=qwen/qwen3.8-27b EVAL_METRICS=faithfulness,answer_relevancy,context_recall EVAL_RPM=8 EVAL_MAX_WORKERS=1 \
  uv run python ../eval/run_benchmark.py --score-only ../eval/results/20261227T182913Z/results.json
# next day (needs ~80 judge calls):
EVAL_JUDGE_MODEL=qwen/qwen3.8-27b EVAL_METRICS=faithfulness,answer_relevancy,context_precision,context_recall EVAL_RPM=8 EVAL_MAX_WORKERS=1 \
  uv run python ../eval/run_benchmark.py --score-only ../eval/results/20261227T182913Z/results.json
```

- Published: `eval/results/latest.json`, `eval/results/metrics.json`, `frontend/src/data/metrics.json`
  (written by `run_benchmark.py` -> `publish_metrics.main_write()`; unmeasured metrics are null).
