"""QuickQ RAG benchmark: real chat API answers scored with real RAGAS.

Runs every question of the test set through the live chat API (local or deployed) in each
requested variant, measures client-side wall-clock latency (includes network), scores the
answerable questions with RAGAS (NVIDIA NIM judge by default, local BGE embeddings) and checks
refusals on the unanswerable ones. Every answer records the model and provider (groq | nim) that served
it, and the summary reports quality per provider tier plus "primary-only" quality. Writes:

    eval/results/<timestamp>/results.json   every answer, context, latency and score
    eval/results/<timestamp>/summary.md     human-readable table
    eval/results/latest.json                summary of the latest run
    eval/results/metrics.json               compact summary consumed by the frontend / README

Run from backend/ so the backend's environment (ragas, langchain-groq, .env) is used:

    cd backend
    uv run python ../eval/run_benchmark.py --dry-run
    uv run python ../eval/run_benchmark.py --api-url http://localhost:8000 --chatbot-id <id>
    uv run python ../eval/run_benchmark.py --api-url https://api.example.com --chatbot-id <id> \\
        --variants standard,agentic,standard_dense --admin-email you@x.com   # ADMIN_PASSWORD env

Daily chat budget: CHAT_DAILY_LIMIT_PER_IDENTITY (40) per API key / user / IP. --auth-variants runs the
listed variants as a logged-in user (env BENCH_LOGIN_EMAIL / BENCH_LOGIN_PASSWORD), i.e. a separate identity.
Groq free tier: chat (and the optional Groq judge) share per-model limits. Use --limit for a quick run,
--skip-scoring to collect answers first, then --score-only <results.json> later; judge scores
are cached under EVAL_CACHE_DIR so an interrupted scoring pass resumes for free.
"""
import argparse
import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_common import (  # noqa: E402
    BACKEND_DIR,
    DEFAULT_TESTSET,
    REPO_ROOT,
    RESULTS_DIR,
    ChatTarget,
    Pacer,
    is_refusal,
    load_testset,
    mean,
    percentile,
    retry_after,
    write_json,
)

# variant name -> (chat mode, platform settings to apply through the admin API, or None)
VARIANTS: dict[str, tuple[str, dict | None]] = {
    "standard": ("standard", None),
    "agentic": ("agentic", None),
    "standard_dense": ("standard", {"hybrid_search_enabled": False, "rerank_enabled": False}),
    "standard_hybrid_norerank": ("standard", {"hybrid_search_enabled": True, "rerank_enabled": False}),
}
# Conservative primary-model (gpt-oss-120b) calls per question: standard = 1 answer call;
# agentic = up to agentic_max_steps tool-calling turns + the answer (measured avg 4.4 steps/question).
PRIMARY_CALLS_PER_QUESTION = {"standard": 1, "agentic": 5}
SETTINGS_CACHE_WAIT_SECONDS = 32
MAX_429_WAIT_SECONDS = 120  # longer Retry-After = per-identity daily chat limit, not the per-minute window  # platform settings are cached ~30s per API process
METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Benchmark a QuickQ chatbot with real RAGAS scores.")
    p.add_argument("--api-url", default=os.getenv("QUICKQ_API_URL", "http://localhost:8000"))
    p.add_argument("--chatbot-id", default=os.getenv("DEMO_CHATBOT_ID") or os.getenv("VITE_DEMO_CHATBOT_ID"))
    p.add_argument("--api-key", default=os.getenv("QUICKQ_API_KEY"),
                   help="Use the API-key endpoint instead of the public web endpoint (env QUICKQ_API_KEY)")
    p.add_argument("--testset", type=Path, default=DEFAULT_TESTSET)
    p.add_argument("--variants", default="standard,agentic",
                   help=f"Comma list from: {', '.join(VARIANTS)}")
    p.add_argument("--limit", type=int, default=0, help="Only the first N questions (0 = all)")
    p.add_argument("--max-primary-calls", type=int, default=0,
                   help="Abort before any request if the estimated primary-model calls exceed this "
                        "(keep a reserve of the ~100/day Groq quota for the live demo; 0 = no cap)")
    p.add_argument("--ids", default="", help="Comma list of question ids to run (e.g. a stratified subset)")
    p.add_argument("--chat-rpm", type=float, default=8.0,
                   help="Max chat requests per minute (keeps under API rate limit and Groq RPM)")
    p.add_argument("--timeout", type=float, default=120.0, help="Per chat request timeout (s)")
    p.add_argument("--auth-variants", default="",
                   help="Comma list of variants sent with a user Bearer token (own daily-quota identity); "
                        "credentials from env BENCH_LOGIN_EMAIL / BENCH_LOGIN_PASSWORD")
    p.add_argument("--primary-model", default="openai/gpt-oss-120b",
                   help="Model counted as 'primary-served' in the primary-only quality breakdown")
    p.add_argument("--admin-email", default=os.getenv("ADMIN_EMAIL"),
                   help="Admin account for variants that change platform settings (password: env ADMIN_PASSWORD)")
    p.add_argument("--skip-scoring", action="store_true", help="Collect answers only; score later with --score-only")
    p.add_argument("--score-only", type=Path, help="Score an existing results.json instead of calling the chat API")
    p.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    p.add_argument("--no-publish", action="store_true", help="Do not update latest.json / metrics.json")
    p.add_argument("--dry-run", action="store_true", help="Validate inputs and print the plan; no network calls")
    return p.parse_args(argv)


# ----------------------------------------------------------------------------- chat collection

async def ask(client: httpx.AsyncClient, target: ChatTarget, question: str, mode: str, pacer: Pacer,
              max_429_retries: int = 5) -> dict:
    """One non-streaming chat call. Retries 429s honoring Retry-After; returns a result record."""
    body = {"message": question, "mode": mode, "stream": False}
    rate_limited = 0
    for _ in range(max_429_retries + 1):
        await pacer.wait()
        started = time.perf_counter()
        try:
            response = await client.post(target.url, json=body, headers=target.request_headers())
        except httpx.HTTPError as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "rate_limited": rate_limited}
        wall_ms = round((time.perf_counter() - started) * 1000, 1)
        if response.status_code == 429:
            rate_limited += 1
            wait = retry_after(response)
            if wait > MAX_429_WAIT_SECONDS:  # daily chat budget spent: waiting until 00:00 UTC is not useful
                return {"ok": False, "status_code": 429, "error": f"daily limit: {response.text[:200]}",
                        "wall_ms": wall_ms, "rate_limited": rate_limited}
            await asyncio.sleep(wait)
            continue
        if response.status_code != 200:
            return {"ok": False, "status_code": response.status_code, "error": response.text[:300],
                    "wall_ms": wall_ms, "rate_limited": rate_limited}
        data = response.json()
        return {
            "ok": True,
            "wall_ms": wall_ms,
            "server_ms": data.get("latency_ms"),
            "answer": data.get("answer", ""),
            "contexts": [s.get("content", "") for s in data.get("sources", []) if s.get("content")],
            "sources": [s.get("source") for s in data.get("sources", [])],
            "mode": data.get("mode"),
            "model": data.get("model"),
            "provider": data.get("provider"),
            "fallback_used": bool(data.get("fallback_used")),
            "blocked": bool(data.get("blocked")),
            "steps": len(data.get("steps", [])),
            "rate_limited": rate_limited,
        }
    return {"ok": False, "error": "rate limited too many times", "rate_limited": rate_limited}


async def user_token(client: httpx.AsyncClient, api_url: str) -> str:
    email, password = os.getenv("BENCH_LOGIN_EMAIL"), os.getenv("BENCH_LOGIN_PASSWORD")
    if not email or not password:
        raise SystemExit("BENCH_LOGIN_EMAIL and BENCH_LOGIN_PASSWORD env vars are required for --auth-variants")
    response = await client.post(f"{api_url}/api/v1/auth/login", json={"email": email, "password": password})
    response.raise_for_status()
    return response.json()["access_token"]


async def collect_variant(target: ChatTarget, questions: list[dict], mode: str, rpm: float,
                          timeout: float) -> list[dict]:
    pacer = Pacer(rpm)
    records = []
    async with httpx.AsyncClient(timeout=timeout) as client:
        for index, item in enumerate(questions, 1):
            if target.bearer and index % 10 == 1:  # access tokens expire after 30 min: refresh regularly
                target.bearer = await user_token(client, target.api_url.rstrip("/"))
            result = await ask(client, target, item["question"], mode, pacer)
            records.append({**item, **result})
            status = "ok" if result["ok"] else f"ERROR {result.get('status_code', '')} {result.get('error', '')[:80]}"
            print(f"  [{mode}] {index}/{len(questions)} {item['id']} {result.get('wall_ms', '-')} ms "
                  f"{result.get('provider') or '-'}:{result.get('model') or '-'} {status}", flush=True)
    return records


# ----------------------------------------------------------------------------- admin settings

async def admin_token(client: httpx.AsyncClient, api_url: str, email: str) -> str:
    password = os.getenv("ADMIN_PASSWORD")
    if not password:
        raise SystemExit("ADMIN_PASSWORD env var is required for settings variants")
    response = await client.post(f"{api_url}/api/v1/auth/login", json={"email": email, "password": password})
    response.raise_for_status()
    return response.json()["access_token"]


async def put_settings(client: httpx.AsyncClient, api_url: str, token: str, changes: dict) -> dict:
    response = await client.put(f"{api_url}/api/v1/admin/settings", json=changes,
                                headers={"Authorization": f"Bearer {token}"})
    response.raise_for_status()
    return response.json()


async def get_settings(client: httpx.AsyncClient, api_url: str, token: str) -> dict:
    response = await client.get(f"{api_url}/api/v1/admin/settings", headers={"Authorization": f"Bearer {token}"})
    response.raise_for_status()
    return response.json()


async def collect_all(args: argparse.Namespace, questions: list[dict], variants: list[str]) -> dict[str, list]:
    target = ChatTarget(api_url=args.api_url, chatbot_id=args.chatbot_id, api_key=args.api_key)
    api_url = args.api_url.rstrip("/")
    collected: dict[str, list] = {}
    async with httpx.AsyncClient(timeout=30) as admin:
        token, original, dirty = None, None, False
        try:
            for name in variants:
                mode, changes = VARIANTS[name]
                if changes:
                    token = token or await admin_token(admin, api_url, args.admin_email)
                    original = original or await get_settings(admin, api_url, token)
                    await put_settings(admin, api_url, token, changes)
                    dirty = True
                    print(f"Applied {changes}; waiting {SETTINGS_CACHE_WAIT_SECONDS}s for settings cache", flush=True)
                    await asyncio.sleep(SETTINGS_CACHE_WAIT_SECONDS)
                elif dirty:
                    await put_settings(admin, api_url, token, _restorable(original))
                    dirty = False
                    await asyncio.sleep(SETTINGS_CACHE_WAIT_SECONDS)
                auth = name in _csv(args.auth_variants)
                variant_target = ChatTarget(api_url=target.api_url, chatbot_id=target.chatbot_id,
                                            api_key=target.api_key, bearer="pending" if auth else None)
                print(f"Variant {name} (mode={mode}, identity={'user' if auth else 'api-key/ip'}) - "
                      f"{len(questions)} questions", flush=True)
                collected[name] = await collect_variant(variant_target, questions, mode, args.chat_rpm, args.timeout)
        finally:
            if dirty:
                await put_settings(admin, api_url, token, _restorable(original))
                print("Restored original platform settings", flush=True)
    return collected


def _csv(value: str) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _restorable(settings: dict) -> dict:
    return {k: settings[k] for k in ("hybrid_search_enabled", "rerank_enabled") if k in settings}


# ----------------------------------------------------------------------------- scoring

def _import_engine():
    """Import the backend's real ragas engine (needs backend deps; run from backend/ with uv)."""
    os.environ.setdefault("EVAL_CACHE_DIR", str(Path(__file__).resolve().parent / ".cache" / "ragas"))
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from app.services.eval import eval_engine

    return eval_engine


async def score_records(records: list[dict]) -> dict:
    """Attach ragas scores to answerable records in place. Returns judge metadata."""
    engine = _import_engine()
    evaluator = engine.RagasEvaluator()
    targets = [r for r in records if r.get("ok") and r["type"] != "unanswerable" and not r.get("blocked")]
    samples = [
        engine.EvalSample(question=r["question"], answer=r["answer"], contexts=r["contexts"],
                          ground_truth=r["ground_truth"])
        for r in targets
    ]

    def _attach(index: int, score) -> None:
        targets[index]["scores"] = {**targets[index].get("scores", {}), **score.scores}
        targets[index]["judge_model"] = evaluator.judge_model
        targets[index]["judge_provider"] = evaluator.judge_provider
        if score.errors:
            targets[index]["score_errors"] = score.errors
        print(f"  scored {targets[index]['id']}: {score.scores}", flush=True)

    meta = {"judge_model": evaluator.judge_model, "judge_provider": evaluator.judge_provider,
            "ragas_version": engine.ragas_version(), "complete": True,
            "metrics_scored": list(evaluator.metric_names)}
    try:
        await evaluator.score_many(samples, on_result=_attach)
    except engine.JudgeQuotaExhaustedError as exc:
        print(f"Judge quota exhausted: {exc}. Partial scores kept; re-run --score-only to resume.", flush=True)
        meta["complete"] = False
    return meta


# ----------------------------------------------------------------------------- summary

def _tier(record: dict, primary_model: str) -> str:
    """'primary' (Groq primary model), 'groq_fallback', 'nim', or 'unknown' (no LLM answer / blocked)."""
    if record.get("provider") == "nim":
        return "nim"
    if not record.get("model"):
        return "unknown"
    if record["model"] == primary_model and not record.get("fallback_used"):
        return "primary"
    return "groq_fallback"


def _quality(scored: list[dict]) -> dict:
    return {m: mean([r["scores"].get(m) for r in scored]) for m in METRICS} | {"n": len(scored)}


def summarize_tiers(ok: list[dict], scored: list[dict], primary_model: str) -> dict:
    """Per serving tier: answer count, latency and RAGAS quality."""
    tiers = {}
    for tier in ("primary", "groq_fallback", "nim", "unknown"):
        rows = [r for r in ok if _tier(r, primary_model) == tier]
        if not rows:
            continue
        tier_scored = [r for r in scored if _tier(r, primary_model) == tier]
        tiers[tier] = {
            "n_answers": len(rows),
            "models": sorted({r.get("model") or "-" for r in rows}),
            "p50_ms": percentile([r["wall_ms"] for r in rows], 50),
            "p95_ms": percentile([r["wall_ms"] for r in rows], 95),
            "quality": _quality(tier_scored),
        }
    return tiers


def summarize_variant(records: list[dict], primary_model: str = "openai/gpt-oss-120b") -> dict:
    ok = [r for r in records if r.get("ok")]
    answerable = [r for r in ok if r["type"] != "unanswerable"]
    unanswerable = [r for r in ok if r["type"] == "unanswerable"]
    scored = [r for r in answerable if r.get("scores")]
    summary = {
        "n_questions": len(records),
        "n_ok": len(ok),
        "n_errors": len(records) - len(ok),
        "n_scored": len(scored),
        "p50_ms": percentile([r["wall_ms"] for r in ok], 50),
        "p95_ms": percentile([r["wall_ms"] for r in ok], 95),
        "server_p50_ms": percentile([r["server_ms"] for r in ok if r.get("server_ms") is not None], 50),
        "server_p95_ms": percentile([r["server_ms"] for r in ok if r.get("server_ms") is not None], 95),
        "refusal_accuracy_on_unanswerable": mean([1.0 if is_refusal(r["answer"]) else 0.0 for r in unanswerable]),
        "false_refusal_rate_on_answerable": mean([1.0 if is_refusal(r["answer"]) else 0.0 for r in answerable]),
        "fallback_rate": mean([1.0 if r.get("fallback_used") else 0.0 for r in ok]),
        "rate_limited_retries": sum(r.get("rate_limited", 0) for r in records),
        "avg_steps": mean([float(r.get("steps", 0)) for r in ok]),
    }
    for metric in METRICS:
        summary[metric] = mean([r["scores"].get(metric) for r in scored])
    for qtype in ("single_hop", "multi_hop"):
        summary[qtype] = _quality([r for r in scored if r["type"] == qtype])
    summary["tiers"] = summarize_tiers(ok, scored, primary_model)
    summary["provider_mix"] = {tier: t["n_answers"] for tier, t in summary["tiers"].items()}
    summary["primary_only"] = summary["tiers"].get("primary", {}).get("quality") or _quality([])
    return summary


def _fmt(value) -> str:
    if value is None:
        return "-"
    return f"{value:.3f}" if isinstance(value, float) and value <= 1.0 else f"{value:,.0f}"


def render_markdown(report: dict) -> str:
    rows = [
        "| Variant | Faithfulness | Answer relevancy | Context precision | Context recall "
        "| Refusal acc. (unanswerable) | p50 ms | p95 ms | Errors |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, s in report["variants"].items():
        rows.append(
            f"| {name} | {_fmt(s['faithfulness'])} | {_fmt(s['answer_relevancy'])} | "
            f"{_fmt(s['context_precision'])} | {_fmt(s['context_recall'])} | "
            f"{_fmt(s['refusal_accuracy_on_unanswerable'])} | {_fmt(s['p50_ms'])} | {_fmt(s['p95_ms'])} | "
            f"{s['n_errors']} |"
        )
    meta = report["meta"]
    lines = [
        f"# QuickQ benchmark - {meta['measured_at']}",
        "",
        f"- Questions: {meta['n_questions']} ({meta['question_types']})",
        f"- Judge: `{meta.get('judge_model')}` ({meta.get('judge_provider') or 'groq'}) via ragas {meta.get('ragas_version')}"
        f"{'' if meta.get('scoring_complete', True) else ' (PARTIAL: judge quota ran out or metrics skipped)'}",
        f"- Target: `{meta['api_host']}`, chatbot `{meta['chatbot_id']}`",
        "- Latency is client-side wall clock (includes network). RAGAS scores cover answerable questions only;",
        "  unanswerable questions are scored by refusal accuracy.",
        "",
        *rows,
        "",
    ]
    for name, s in report["variants"].items():
        sh, mh = s["single_hop"], s["multi_hop"]
        lines.append(f"- **{name}**: single-hop faithfulness {_fmt(sh['faithfulness'])} / recall "
                     f"{_fmt(sh['context_recall'])} (n={sh['n']}); multi-hop faithfulness "
                     f"{_fmt(mh['faithfulness'])} / recall {_fmt(mh['context_recall'])} (n={mh['n']}); "
                     f"fallback rate {_fmt(s['fallback_rate'])}; avg agent steps {_fmt(s['avg_steps'])}")
    lines += ["", "## By serving tier", "",
              "| Variant | Tier | Models | Answers | p50 ms | p95 ms | Scored n | Faithfulness | Answer relevancy "
              "| Context precision | Context recall |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, s in report["variants"].items():
        for tier, t in s.get("tiers", {}).items():
            q = t["quality"]
            lines.append(f"| {name} | {tier} | {', '.join(t['models'])} | {t['n_answers']} | {_fmt(t['p50_ms'])} | "
                         f"{_fmt(t['p95_ms'])} | {q['n']} | {_fmt(q['faithfulness'])} | {_fmt(q['answer_relevancy'])} | "
                         f"{_fmt(q['context_precision'])} | {_fmt(q['context_recall'])} |")
    return "\n".join(lines) + "\n"


def frontend_metrics(report: dict) -> dict:
    meta = report["meta"]
    keys = (*METRICS, "p50_ms", "p95_ms", "refusal_accuracy_on_unanswerable", "n_scored", "provider_mix",
            "primary_only")
    return {
        "measured_at": meta["measured_at"],
        "n_questions": meta["n_questions"],
        "judge_model": meta.get("judge_model"),
        "judge_provider": meta.get("judge_provider"),
        "ragas_version": meta.get("ragas_version"),
        "scoring_complete": meta.get("scoring_complete", True),
        "metrics_scored": meta.get("metrics_scored"),
        "metrics_complete": meta.get("metrics_complete"),
        "modes": {name: {k: s.get(k) for k in keys} for name, s in report["variants"].items()},
    }


def build_report(collected: dict[str, list], meta: dict) -> dict:
    primary = meta.get("primary_model") or "openai/gpt-oss-120b"
    return {"meta": meta, "variants": {name: summarize_variant(recs, primary) for name, recs in collected.items()},
            "records": collected}


def write_outputs(report: dict, out_dir: Path, publish: bool) -> Path:
    stamp = report["meta"]["measured_at"].replace(":", "").replace("-", "")
    run_dir = out_dir / stamp
    write_json(run_dir / "results.json", report)
    (run_dir / "summary.md").write_text(render_markdown(report), encoding="utf-8")
    if publish:
        shown = run_dir.relative_to(REPO_ROOT) if run_dir.resolve().is_relative_to(REPO_ROOT) else run_dir
        latest = {"results_path": str(shown), "meta": report["meta"], "variants": report["variants"]}
        write_json(out_dir / "latest.json", latest)
        write_json(out_dir / "metrics.json", frontend_metrics(report))
        if out_dir.resolve() == RESULTS_DIR.resolve():
            import publish_metrics  # landing-page copy of the numbers

            publish_metrics.main_write()
    return run_dir


# ----------------------------------------------------------------------------- main

def _plan(args: argparse.Namespace, questions: list[dict], variants: list[str]) -> None:
    counts: dict[str, int] = {}
    for q in questions:
        counts[q["type"]] = counts.get(q["type"], 0) + 1
    print(f"Test set: {args.testset} -> {len(questions)} questions {counts}")
    print(f"Target: {args.api_url} chatbot={args.chatbot_id or '<missing>'} "
          f"endpoint={'api-key' if args.api_key else 'web'}")
    print(f"Variants: {variants}; chat pace {args.chat_rpm}/min "
          f"(~{len(questions) * len(variants) / max(args.chat_rpm, 0.1):.0f} min of chat calls)")
    needs_admin = [v for v in variants if VARIANTS[v][1]]
    if needs_admin:
        print(f"Variants needing admin settings changes: {needs_admin} (admin: {args.admin_email or '<missing>'})")
    print("Scoring: " + ("skipped" if args.skip_scoring else "ragas on answerable questions; refusal check on unanswerable"))
    primary_calls = estimate_primary_calls(questions, variants)
    print(f"Estimated primary-model calls: ~{primary_calls} (plus 1 prompt-guard call per question and variant)")
    if args.max_primary_calls and primary_calls > args.max_primary_calls:
        raise SystemExit(f"Estimated {primary_calls} primary-model calls exceeds --max-primary-calls "
                         f"{args.max_primary_calls}; use --limit/--ids or fewer variants.")


def estimate_primary_calls(questions: list[dict], variants: list[str]) -> int:
    return sum(PRIMARY_CALLS_PER_QUESTION[VARIANTS[v][0]] for v in variants) * len(questions)


def _validate(args: argparse.Namespace, variants: list[str]) -> None:
    unknown = [v for v in variants if v not in VARIANTS]
    if unknown:
        raise SystemExit(f"Unknown variants {unknown}; choose from {list(VARIANTS)}")
    if not args.dry_run and not args.score_only and not args.chatbot_id:
        raise SystemExit("--chatbot-id is required (or set DEMO_CHATBOT_ID)")
    if any(VARIANTS[v][1] for v in variants) and not args.admin_email and not args.dry_run:
        raise SystemExit("--admin-email (and ADMIN_PASSWORD env) required for settings variants")


async def run(args: argparse.Namespace) -> None:
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    _validate(args, variants)
    if args.score_only:
        report = json.loads(args.score_only.read_text(encoding="utf-8"))
        collected, meta = report["records"], report["meta"]
    else:
        questions = load_testset(args.testset)
        if args.ids:
            wanted = [i.strip() for i in args.ids.split(",") if i.strip()]
            by_id = {q["id"]: q for q in questions}
            missing = [i for i in wanted if i not in by_id]
            if missing:
                raise SystemExit(f"Unknown question ids: {missing}")
            questions = [by_id[i] for i in wanted]
        if args.limit:
            questions = questions[: args.limit]
        _plan(args, questions, variants)
        if args.dry_run:
            return
        collected = await collect_all(args, questions, variants)
        types: dict[str, int] = {}
        for q in questions:
            types[q["type"]] = types.get(q["type"], 0) + 1
        meta = {
            "measured_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "n_questions": len(questions),
            "question_types": types,
            "api_host": httpx.URL(args.api_url).host,
            "chatbot_id": args.chatbot_id,
            "testset": args.testset.name,
            "question_ids": [q["id"] for q in questions],
            "primary_model": args.primary_model,
            "auth_variants": _csv(args.auth_variants),
        }
    if not args.skip_scoring:
        judge_complete = True  # recomputed on every scoring pass (a resumed run can complete)
        for name, records in collected.items():
            print(f"Scoring {name} ...", flush=True)
            judge = await score_records(records)
            meta.update(judge_model=judge["judge_model"], judge_provider=judge["judge_provider"],
                        ragas_version=judge["ragas_version"],
                        metrics_scored=judge["metrics_scored"])
            judge_complete = judge_complete and judge["complete"]
        # Complete only when the judge finished AND every RAGAS metric was scored.
        meta["metrics_complete"] = set(meta.get("metrics_scored") or ()) == set(METRICS)
        meta["scoring_complete"] = judge_complete and meta["metrics_complete"]
    report = build_report(collected, meta)
    run_dir = write_outputs(report, args.out_dir, publish=not args.no_publish and not args.skip_scoring)
    print(render_markdown(report))
    print(f"Wrote {run_dir}")


def main(argv: list[str] | None = None) -> None:
    asyncio.run(run(parse_args(argv)))


if __name__ == "__main__":
    main()
