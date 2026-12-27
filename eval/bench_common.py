"""Helpers shared by run_benchmark.py and load_test.py (stdlib + httpx only)."""
import asyncio
import json
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
RESULTS_DIR = EVAL_DIR / "results"
DEFAULT_TESTSET = EVAL_DIR / "datasets" / "quickq_testset.json"

# Phrases that mean "the knowledge base does not cover this". The QuickQ prompt asks for
# "I couldn't find information about that in the knowledge base." but models paraphrase.
_REFUSAL_PATTERN = re.compile(
    r"(couldn'?t find|could not find|can'?t find|cannot find|unable to find|not able to find"
    r"|(?:do|does|did)(?:n'?t| not) (?:know|have|contain|mention|cover|say|specify|provide|include)"
    r"|no (?:information|mention|details?|data)\b|not (?:mentioned|covered|specified|stated|available|provided)"
    r"|(?:can'?t|cannot|unable to) answer|isn'?t (?:covered|mentioned|specified)|not in the knowledge base)",
    re.IGNORECASE,
)


def is_refusal(answer: str) -> bool:
    return bool(answer) and bool(_REFUSAL_PATTERN.search(answer.replace("\u2019", "'")))


def percentile(values: list[float], pct: float) -> float | None:
    """Linear-interpolated percentile (pct in 0..100); None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * pct / 100.0
    low, high = math.floor(rank), math.ceil(rank)
    if low == high:
        return round(ordered[low], 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (rank - low), 1)


def mean(values: list[float]) -> float | None:
    clean = [v for v in values if v is not None]
    return round(sum(clean) / len(clean), 4) if clean else None


def load_testset(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    questions = data["questions"] if isinstance(data, dict) else data
    for item in questions:
        if not item.get("question") or "type" not in item:
            raise ValueError(f"Invalid test item: {item}")
    return questions


def retry_after(response: httpx.Response, default: float = 5.0) -> float:
    try:
        return max(1.0, float(response.headers.get("retry-after", default)))
    except ValueError:
        return default


class Pacer:
    """Spaces out request starts to at most `per_minute` (shared across coroutines)."""

    def __init__(self, per_minute: float):
        self.interval = 60.0 / per_minute if per_minute > 0 else 0.0
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        if not self.interval:
            return
        async with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self.interval
        if delay > 0:
            await asyncio.sleep(delay)


@dataclass
class ChatTarget:
    api_url: str
    chatbot_id: str
    api_key: str | None = None
    bearer: str | None = None
    headers: dict = field(default_factory=dict)

    @property
    def url(self) -> str:
        base = self.api_url.rstrip("/")
        if self.api_key:
            return f"{base}/api/v1/chat/{self.chatbot_id}"
        return f"{base}/api/v1/chat/web/{self.chatbot_id}"

    def request_headers(self) -> dict:
        headers = {"Content-Type": "application/json", **self.headers}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        if self.bearer:
            headers["Authorization"] = f"Bearer {self.bearer}"
        return headers


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
