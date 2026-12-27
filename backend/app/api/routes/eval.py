import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.deps import get_current_user, get_db, get_owned_chatbot
from app.core.config import settings
from app.core.rate_limit import consume_daily, daily_quota_exceeded, rate_limit
from app.models.eval import EvalResult, EvalRun
from app.models.user import User
from app.schemas.eval import EvalMode, EvalResultResponse, EvalRunDetailResponse, EvalRunResponse
from app.services.eval.eval_config import get_eval_settings
from app.services.eval.eval_engine import METRIC_NAMES
from app.services.eval.eval_parser import parse_and_validate_eval_csv
from app.tasks.eval_task import _process_eval_run, run_eval_task

logger = logging.getLogger(__name__)
router = APIRouter()

_MAX_CSV_BYTES = 1024 * 1024
STALE_RUN_AFTER = timedelta(hours=5)  # > run_eval's 4 h time limit
QUEUE_UNAVAILABLE = "The evaluation queue is unavailable. Resume this run in a few minutes."


async def _dispatch_eval(background_tasks: BackgroundTasks, db: AsyncSession, run: EvalRun, mode: str) -> None:
    if settings.TASKS_INLINE:
        background_tasks.add_task(_process_eval_run, run.id, mode)
        return
    try:
        run_eval_task.delay(str(run.id), mode)
    except Exception:
        if settings.TASKS_INPROCESS_FALLBACK:
            logger.warning("Celery unavailable; running evaluation in-process", extra={"eval_run_id": str(run.id)})
            background_tasks.add_task(_process_eval_run, run.id, mode)
            return
        logger.error("Celery unavailable; evaluation not queued", extra={"eval_run_id": str(run.id)})
        run.status, run.error_message = "failed", QUEUE_UNAVAILABLE
        db.add(run)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=QUEUE_UNAVAILABLE) from None


async def _spend_eval_quota(user: User, questions: int) -> None:
    """Each question costs a chat pipeline run plus ~4 judge calls on the shared Groq quota."""
    limit = settings.EVAL_DAILY_QUESTIONS_PER_USER
    if user.is_admin or limit <= 0 or not settings.RATE_LIMIT_ENABLED:
        return
    try:
        allowed = await consume_daily("eval_questions", f"user:{user.id}", questions, limit)
    except (RedisError, OSError):
        logger.warning("Eval daily quota unavailable (Redis error); allowing run")
        return
    if not allowed:
        raise daily_quota_exceeded(
            "eval", f"Daily evaluation limit reached ({limit} questions per day). It resets at 00:00 UTC.",
        )


def _resumable(run: EvalRun) -> bool:
    """Failed runs, or pending/running runs older than the task time limit (killed worker)."""
    if run.status == "failed":
        return True
    created = run.created_at if run.created_at.tzinfo else run.created_at.replace(tzinfo=UTC)
    return run.status in ("pending", "running") and datetime.now(UTC) - created > STALE_RUN_AFTER


def _average(results: list[EvalResult], metric: str) -> float | None:
    values = [getattr(r, metric) for r in results if getattr(r, metric) is not None]
    return round(sum(values) / len(values), 3) if values else None


@router.post(
    "/{chatbot_id}/eval",
    response_model=EvalRunResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("eval", limit=5))],
)
async def create_eval_run(
    chatbot_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    mode: EvalMode = Form(default="standard"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalRun:
    await get_owned_chatbot(chatbot_id, current_user, db)
    file_bytes = await file.read(_MAX_CSV_BYTES + 1)
    if len(file_bytes) > _MAX_CSV_BYTES:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="CSV is too large (maximum 1 MB)")
    test_items = parse_and_validate_eval_csv(file_bytes)
    max_questions = get_eval_settings().MAX_QUESTIONS
    if len(test_items) > max_questions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Too many questions ({len(test_items)}); the limit is {max_questions} per run",
        )

    await _spend_eval_quota(current_user, len(test_items))

    eval_run = EvalRun(chatbot_id=chatbot_id, status="pending")
    if "mode" in EvalRun.model_fields:
        eval_run.mode = mode
    db.add(eval_run)
    await db.flush()
    db.add_all(
        EvalResult(eval_run_id=eval_run.id, question=item["question"], ground_truth=item["ground_truth"])
        for item in test_items
    )
    await db.commit()
    await db.refresh(eval_run)

    await _dispatch_eval(background_tasks, db, eval_run, mode)
    return eval_run


@router.get("/{chatbot_id}/eval", response_model=list[EvalRunResponse])
async def list_eval_runs(
    chatbot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EvalRun]:
    await get_owned_chatbot(chatbot_id, current_user, db)
    statement = select(EvalRun).where(EvalRun.chatbot_id == chatbot_id).order_by(EvalRun.created_at.desc())
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{chatbot_id}/eval/{run_id}", response_model=EvalRunDetailResponse)
async def get_eval_run_detail(
    chatbot_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalRunDetailResponse:
    await get_owned_chatbot(chatbot_id, current_user, db)
    run_stmt = select(EvalRun).where(EvalRun.id == run_id, EvalRun.chatbot_id == chatbot_id)
    eval_run = (await db.execute(run_stmt)).scalars().first()
    if not eval_run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Eval run not found")

    rows = await db.execute(select(EvalResult).where(EvalResult.eval_run_id == run_id))
    results = list(rows.scalars().all())
    scored = [r for r in results if any(getattr(r, m) is not None for m in METRIC_NAMES)]
    return EvalRunDetailResponse(
        **EvalRunResponse.model_validate(eval_run).model_dump(),
        total_questions=len(results),
        scored_questions=len(scored),
        average_faithfulness=_average(results, "faithfulness"),
        average_answer_relevancy=_average(results, "answer_relevancy"),
        average_context_recall=_average(results, "context_recall"),
        average_context_precision=_average(results, "context_precision"),
        results=[EvalResultResponse.model_validate(r) for r in results],
    )


@router.post(
    "/{chatbot_id}/eval/{run_id}/resume",
    response_model=EvalRunResponse,
    dependencies=[Depends(rate_limit("eval", limit=5))],
)
async def resume_eval_run(
    chatbot_id: uuid.UUID,
    run_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalRun:
    """Re-dispatch a failed run (e.g. judge quota exhausted). Already-scored questions are skipped."""
    await get_owned_chatbot(chatbot_id, current_user, db)
    run_stmt = select(EvalRun).where(EvalRun.id == run_id, EvalRun.chatbot_id == chatbot_id)
    eval_run = (await db.execute(run_stmt)).scalars().first()
    if not eval_run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Eval run not found")
    if not _resumable(eval_run):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only failed runs (or runs stuck for more than 5 hours) can be resumed",
        )
    eval_run.status = "pending"
    db.add(eval_run)
    await db.commit()
    await db.refresh(eval_run)
    await _dispatch_eval(background_tasks, db, eval_run, getattr(eval_run, "mode", None) or "standard")
    return eval_run
