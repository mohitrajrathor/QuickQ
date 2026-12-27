import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.deps import get_current_user, get_db, get_owned_chatbot
from app.core.config import settings
from app.core.rate_limit import rate_limit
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


def _dispatch_eval(background_tasks: BackgroundTasks, run_id: uuid.UUID, mode: str) -> None:
    if settings.TASKS_INLINE:
        background_tasks.add_task(_process_eval_run, run_id, mode)
        return
    try:
        run_eval_task.delay(str(run_id), mode)
    except Exception:
        logger.warning("Celery unavailable; running evaluation in-process", extra={"eval_run_id": str(run_id)})
        background_tasks.add_task(_process_eval_run, run_id, mode)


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

    _dispatch_eval(background_tasks, eval_run.id, mode)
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
    if eval_run.status != "failed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only failed runs can be resumed")
    eval_run.status = "pending"
    db.add(eval_run)
    await db.commit()
    await db.refresh(eval_run)
    _dispatch_eval(background_tasks, eval_run.id, getattr(eval_run, "mode", None) or "standard")
    return eval_run
