"""Retrieval-only evaluation (no LLM, no Groq quota): runs QuickQ's real retriever over the test set.

For every answerable question it checks whether the expected source documents appear in the
top-k retrieved chunks, for each retrieval configuration (dense only, hybrid, hybrid + rerank).
Reports hit@k, document recall@k, MRR and retriever latency (p50/p95, in-process).

Connects straight to DATABASE_URL (the demo chatbot must be seeded). Run from backend/:

    uv run python ../eval/retrieval_eval.py --chatbot-id <id>
    uv run python ../eval/retrieval_eval.py --dry-run
"""
import argparse
import asyncio
import os
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_common import BACKEND_DIR, DEFAULT_TESTSET, RESULTS_DIR, load_testset, mean, percentile, write_json  # noqa: E402

CONFIGS = {
    "dense": {"hybrid": False, "rerank": False},
    "hybrid": {"hybrid": True, "rerank": False},
    "hybrid_rerank": {"hybrid": True, "rerank": True},
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Retrieval-only evaluation over the QuickQ test set.")
    p.add_argument("--chatbot-id", default=os.getenv("DEMO_CHATBOT_ID") or os.getenv("VITE_DEMO_CHATBOT_ID"))
    p.add_argument("--testset", type=Path, default=DEFAULT_TESTSET)
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--configs", default=",".join(CONFIGS), help=f"Comma list from: {', '.join(CONFIGS)}")
    p.add_argument("--out", type=Path, help="Report path (default eval/results/retrieval/<ts>.json)")
    p.add_argument("--dry-run", action="store_true")
    return p.parse_args(argv)


def score_ranking(retrieved_sources: list[str], expected: list[str]) -> dict:
    expected_set = set(expected)
    found = [s for s in dict.fromkeys(retrieved_sources) if s in expected_set]
    first_rank = next((i for i, s in enumerate(retrieved_sources, 1) if s in expected_set), None)
    return {
        "hit": 1.0 if found else 0.0,
        "doc_recall": len(found) / len(expected_set),
        "rr": 1.0 / first_rank if first_rank else 0.0,
    }


def summarize(rows: list[dict]) -> dict:
    summary = {
        "n": len(rows),
        "hit_at_k": mean([r["hit"] for r in rows]),
        "doc_recall_at_k": mean([r["doc_recall"] for r in rows]),
        "mrr": mean([r["rr"] for r in rows]),
        "p50_ms": percentile([r["ms"] for r in rows], 50),
        "p95_ms": percentile([r["ms"] for r in rows], 95),
    }
    for qtype in ("single_hop", "multi_hop"):
        subset = [r for r in rows if r["type"] == qtype]
        summary[qtype] = {"n": len(subset), "hit_at_k": mean([r["hit"] for r in subset]),
                          "doc_recall_at_k": mean([r["doc_recall"] for r in subset])}
    return summary


async def evaluate(chatbot_id: uuid.UUID, questions: list[dict], configs: list[str], top_k: int) -> dict:
    sys.path.insert(0, str(BACKEND_DIR))
    from app.core.database import AsyncSessionLocal
    from app.services.rag.retriever import RetrievalOptions, retrieve

    report: dict[str, dict] = {}
    async with AsyncSessionLocal() as db:
        await retrieve(db, "warm up", chatbot_id, top_k=top_k, options=RetrievalOptions(top_k, True, True))
        for name in configs:
            options = RetrievalOptions(top_k=top_k, **CONFIGS[name])
            rows = []
            for item in questions:
                started = time.perf_counter()
                chunks = await retrieve(db, item["question"], chatbot_id, top_k=top_k, options=options)
                elapsed = (time.perf_counter() - started) * 1000
                sources = [c.get("source") for c in chunks]
                rows.append({"id": item["id"], "type": item["type"], "ms": elapsed, "sources": sources,
                             **score_ranking(sources, item["source_docs"])})
            report[name] = {"summary": summarize(rows), "rows": rows}
            print(f"{name}: {report[name]['summary']}", flush=True)
    return report


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    configs = [c.strip() for c in args.configs.split(",") if c.strip()]
    unknown = [c for c in configs if c not in CONFIGS]
    if unknown:
        raise SystemExit(f"Unknown configs {unknown}")
    questions = [q for q in load_testset(args.testset) if q["type"] != "unanswerable"]
    print(f"Retrieval eval: {len(questions)} answerable questions, top_k={args.top_k}, configs={configs}")
    if args.dry_run:
        return
    if not args.chatbot_id:
        raise SystemExit("--chatbot-id is required (or set DEMO_CHATBOT_ID)")
    report = asyncio.run(evaluate(uuid.UUID(args.chatbot_id), questions, configs, args.top_k))
    measured_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {"measured_at": measured_at, "top_k": args.top_k, "n_questions": len(questions),
               "configs": report}
    out = args.out or RESULTS_DIR / "retrieval" / f"{measured_at.replace(':', '').replace('-', '')}.json"
    write_json(out, payload)
    write_json(RESULTS_DIR / "retrieval_latest.json",
               {"measured_at": measured_at, "top_k": args.top_k, "n_questions": len(questions),
                "configs": {name: data["summary"] for name, data in report.items()}})
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
