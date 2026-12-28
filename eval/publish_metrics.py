"""Publish measured numbers to the landing page (frontend/src/data/metrics.json).

Reads only files written by real runs:
    eval/results/metrics.json           <- run_benchmark.py (RAGAS + end-to-end latency)
    eval/results/retrieval_latest.json  <- retrieval_eval.py (retrieval quality, no LLM)

Missing values stay null and render as an em dash. Never hand-edit the output with estimates.

    python eval/publish_metrics.py            # write frontend/src/data/metrics.json
    python eval/publish_metrics.py --check    # print the result without writing
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
RESULTS_DIR = EVAL_DIR / "results"
FRONTEND_METRICS = REPO_ROOT / "frontend" / "src" / "data" / "metrics.json"

RAGAS_KEYS = (
    ("faithfulness", "Faithfulness"),
    ("answer_relevancy", "Answer relevancy"),
    ("context_precision", "Context precision"),
    ("context_recall", "Context recall"),
)


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _metric(metric_id: str, label: str, value, fmt: str) -> dict:
    return {"id": metric_id, "label": label, "value": value, "format": fmt}


def _all_metrics_scored(bench: dict) -> bool:
    if bench.get("metrics_complete") is not None:
        return bool(bench["metrics_complete"])
    scored = bench.get("metrics_scored")
    return scored is None or set(scored) == {key for key, _ in RAGAS_KEYS}


def _ragas_group(bench: dict) -> dict:
    standard = bench.get("modes", {}).get("standard", {})
    agentic = bench.get("modes", {}).get("agentic", {})
    metrics = [_metric(key, f"{label} (standard)", standard.get(key), "score") for key, label in RAGAS_KEYS]
    metrics.append(_metric("agentic_faithfulness", "Faithfulness (agentic)", agentic.get("faithfulness"), "score"))
    metrics.append(_metric("agentic_context_recall", "Context recall (agentic)", agentic.get("context_recall"), "score"))
    n = standard.get("n_scored") or bench.get("n_questions")
    judge = bench.get("judge_model")
    if judge and bench.get("judge_provider") == "nim":
        judge += " on NVIDIA NIM"
    description = "Scored with RAGAS on the QuickQ knowledge-base test set"
    if n:
        description += f" ({n} answerable questions scored"
        description += f", judge {judge})" if judge else ")"
    agentic_n = agentic.get("n_scored")
    if n and agentic_n is not None and agentic_n < n:
        # Partial run (judge quota ran out): say how many agentic answers were scored, never imply n is shared.
        description += (f". Agentic: {agentic_n} of {n} scored (judge quota ran out), mostly single-hop,"
                        " so it is not directly comparable to standard")
    if bench and not _all_metrics_scored(bench):
        description += ". Metrics shown as a dash were not measured in this run"
    return {"id": "ragas", "title": "Answer quality (RAGAS)", "description": description + ".", "metrics": metrics}


def _performance_group(bench: dict) -> dict:
    standard = bench.get("modes", {}).get("standard", {})
    agentic = bench.get("modes", {}).get("agentic", {})
    return {
        "id": "performance",
        "title": "End-to-end latency",
        "description": "Wall-clock latency of the chat API, measured by the benchmark client.",
        "metrics": [
            _metric("p50_latency_ms", "p50 latency (standard)", standard.get("p50_ms"), "ms"),
            _metric("p95_latency_ms", "p95 latency (standard)", standard.get("p95_ms"), "ms"),
            _metric("agentic_p95_latency_ms", "p95 latency (agentic)", agentic.get("p95_ms"), "ms"),
            _metric("refusal_accuracy", "Correct refusals on unanswerable questions",
                    standard.get("refusal_accuracy_on_unanswerable"), "percent"),
        ],
    }


# The production default (platform settings: hybrid_search_enabled + rerank_enabled), then older runs.
RETRIEVAL_CONFIGS = (
    ("hybrid_rerank", "Hybrid (dense + full-text, RRF) retrieval with reranking, as configured in production"),
    ("hybrid", "Hybrid (dense + full-text, RRF) retrieval without reranking"),
)


def _retrieval_group(retrieval: dict) -> dict:
    configs = retrieval.get("configs", {})
    name, label = next(((n, d) for n, d in RETRIEVAL_CONFIGS if n in configs), RETRIEVAL_CONFIGS[0])
    hybrid = configs.get(name, {})
    k = retrieval.get("top_k", 5)
    n = retrieval.get("n_questions")
    description = f"{label}, on the demo knowledge base, no LLM involved"
    description += f" ({n} answerable questions)." if n else "."
    return {
        "id": "retrieval",
        "title": "Retrieval quality",
        "description": description,
        "metrics": [
            _metric("hit_at_k", f"Hit@{k}", hybrid.get("hit_at_k"), "percent"),
            _metric("doc_recall_at_k", f"Source recall@{k}", hybrid.get("doc_recall_at_k"), "percent"),
            _metric("mrr", "Mean reciprocal rank", hybrid.get("mrr"), "score"),
            _metric("retrieval_p50_ms", "Retrieval p50", hybrid.get("p50_ms"), "ms"),
        ],
    }


def build() -> dict:
    bench = _load(RESULTS_DIR / "metrics.json")
    retrieval = _load(RESULTS_DIR / "retrieval_latest.json")
    measured = [d for d in (bench.get("measured_at"), retrieval.get("measured_at")) if d]
    return {
        "measured_on": max(measured) if measured else None,
        "dataset": "eval/datasets/quickq_testset.json" if measured else None,
        "notes": "Generated by eval/publish_metrics.py from real runs. Null values render as an em dash.",
        "groups": [_ragas_group(bench), _performance_group(bench), _retrieval_group(retrieval)],
    }


def main_write() -> None:
    FRONTEND_METRICS.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Print instead of writing")
    args = parser.parse_args()
    payload = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    if args.check:
        print(payload)
        return
    FRONTEND_METRICS.write_text(payload, encoding="utf-8")
    print(f"Wrote {FRONTEND_METRICS.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
