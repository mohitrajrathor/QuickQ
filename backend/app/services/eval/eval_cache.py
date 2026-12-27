"""Disk cache of per-sample metric scores so interrupted eval runs resume without re-paying the judge.

One small JSON file per (metric, judge model, sample) key. Writes are atomic (tmp file + rename),
so concurrent workers and crashes never leave a half-written entry.
"""
import hashlib
import json
import logging
import os
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


def cache_key(metric: str, judge_model: str, payload: dict) -> str:
    raw = json.dumps({"metric": metric, "judge": judge_model, **payload}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ScoreCache:
    def __init__(self, directory: str | Path | None):
        self.directory = Path(directory) if directory else None
        if self.directory:
            self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.directory / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict | None:
        if not self.directory:
            return None
        path = self._path(key)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Ignoring unreadable eval cache entry %s: %s", path.name, exc)
            return None

    def set(self, key: str, value: dict) -> None:
        if not self.directory:
            return
        path = self._path(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(value, handle)
            os.replace(tmp_name, path)
        except OSError as exc:
            logger.warning("Could not write eval cache entry %s: %s", path.name, exc)
