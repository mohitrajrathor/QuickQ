"""Celery task: run a chatbot's eval set through the real RAG pipeline and score it with RAGAS.

Resumable: rows that already have scores are skipped, and judge scores are cached on disk,
so re-dispatching a failed run (e.g. after the Groq daily quota resets) continues where it stopped.
"""
import asyncio
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select, update

from app.core.database import AsyncSessionLocal
from app.models.chatbot import Chatbot
from app.models.eval import EvalResult, EvalRun
from app.schemas.chat import ChatRequest
from app.services.eval.eval_engine import (
    METRIC_NAMES,
    EvalSample,
    JudgeQuotaExhaustedError,
    RagasEvaluator,
    ragas_version,
)
from app.services.eval.judge import JudgeNotConfiguredError
from app.services.rag.pipeline import ChatPipelineError, run_chat
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

EVAL_MODES = ("standard", "agentic")


def _set_optional(obj: object, **values: object) -> None:
    """Set columns that exist on the model (judge/ragas metadata columns are optional)."""
    fields = type(obj).model_fields
    for name, value in values.items():
        if name in fields:
            setattr(obj, name, value)


def _is_scored(row: EvalResult) -> bool:
    return row.generated_answer is not None and any(getattr(row, m) is not None for m in METRIC_NAMES)


async def _finish_run(db: AsyncSession, run: EvalRun, status: str, error: str | None = None) -> None:
    run.status = status
    if status == "complete":
        run.completed_at = datetime.now(UTC)
    _set_optional(run, error_message=error)
    db.add(run)
    await db.commit()


async def _answer(db: AsyncSession, chatbot: Chatbot, question: str, mode: str) -> tuple[str, list[str], bool]:
    """Run the production chat pipeline (usage not recorded). Returns (answer, contexts, blocked)."""
    request = ChatRequest(message=question, mode=mode)
    response = await run_chat(db, chatbot, request, channel="api", record_usage=False)
    contexts = [source.content for source in response.sources if source.content]
    return response.answer, contexts, response.blocked


async def _score_row(db: AsyncSession, evaluator: RagasEvaluator, chatbot: Chatbot, row: EvalResult,
                     mode: str) -> None:
    try:
        answer, contexts, blocked = await _answer(db, chatbot, row.question, mode)
    except ChatPipelineError as exc:
        row.generated_answer = ""
        _set_optional(row, error=f"pipeline error: {exc}"[:500])
        db.add(row)
        await db.commit()
        return
    row.generated_answer = answer
    _set_optional(row, retrieved_contexts=contexts)
    if blocked:
        _set_optional(row, error="answer blocked by guardrails")
    else:
        sample = EvalSample(question=row.question, answer=answer, contexts=contexts, ground_truth=row.ground_truth)
        scored = await evaluator.score_sample(sample)
        for name in METRIC_NAMES:
            setattr(row, name, scored.scores.get(name))
        _set_optional(row, error="; ".join(f"{k}: {v}" for k, v in scored.errors.items())[:500] or None)
    db.add(row)
    await db.commit()


async def _load(db: AsyncSession, eval_run_id: uuid.UUID) -> tuple[EvalRun | None, Chatbot | None]:
    run = (await db.execute(select(EvalRun).where(EvalRun.id == eval_run_id))).scalars().first()
    if not run:
        return None, None
    chatbot = (await db.execute(select(Chatbot).where(Chatbot.id == run.chatbot_id))).scalars().first()
    return run, chatbot


async def _claim(db: AsyncSession, run: EvalRun) -> bool:
    """Atomically move the run to 'running' (compare-and-set), so a redelivered task cannot
    score the same run twice and re-spend judge quota."""
    statement = (
        update(EvalRun)
        .where(EvalRun.id == run.id, EvalRun.status.in_(("pending", "failed")))
        .values(status="running")
    )
    claimed = (await db.execute(statement)).rowcount == 1
    await db.commit()
    await db.refresh(run)
    return claimed


async def _process_eval_run(eval_run_id: uuid.UUID, mode: str = "standard",
                            evaluator: RagasEvaluator | None = None) -> None:
    async with AsyncSessionLocal() as db:
        run, chatbot = await _load(db, eval_run_id)
        if not run:
            return
        if not chatbot:
            await _finish_run(db, run, "failed", "Chatbot not found")
            return
        if not await _claim(db, run):
            logger.warning("Eval run %s is already running; ignoring duplicate delivery", eval_run_id)
            return
        evaluator = evaluator or RagasEvaluator()
        _set_optional(run, judge_model=evaluator.judge_model, ragas_version=ragas_version(), mode=mode,
                      error_message=None)
        db.add(run)
        await db.commit()
        try:
            _ = evaluator.metrics  # build the judge up-front so a missing key fails fast
            rows_result = await db.execute(select(EvalResult).where(EvalResult.eval_run_id == eval_run_id))
            for row in rows_result.scalars().all():
                if not _is_scored(row):
                    await _score_row(db, evaluator, chatbot, row, mode)
        except JudgeNotConfiguredError as exc:
            await _finish_run(db, run, "failed", str(exc))
            return
        except JudgeQuotaExhaustedError as exc:
            logger.warning("Eval run %s paused: judge quota exhausted", eval_run_id)
            await _finish_run(db, run, "failed", f"{exc} Re-run the evaluation to resume.")
            return
        except Exception as exc:
            logger.exception("Eval run %s failed", eval_run_id)
            await db.rollback()
            run = await db.get(EvalRun, eval_run_id)
            await _finish_run(db, run, "failed", f"{type(exc).__name__}: {str(exc)[:300]}")
            return
        await _finish_run(db, run, "complete")


@celery_app.task(name="tasks.run_eval", time_limit=4 * 3600, soft_time_limit=4 * 3600 - 60)
def run_eval_task(eval_run_id_str: str, mode: str = "standard") -> None:
    if mode not in EVAL_MODES:
        mode = "standard"
    asyncio.run(_process_eval_run(uuid.UUID(eval_run_id_str), mode))
