"""断点续传状态管理器：所有批量任务均基于原子落盘校验恢复。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class CheckpointManager:
    def __init__(self, checkpoint_path: Path) -> None:
        self.path = Path(checkpoint_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.state: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if self.path.exists():
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return {"completed": {}, "failed": {}, "meta": {}}

    def is_done(self, item_id: str | int) -> bool:
        return str(item_id) in self.state["completed"]

    def mark_done(self, item_id: str | int, info: dict[str, Any] | None = None) -> None:
        key = str(item_id)
        self.state["completed"][key] = {
            "at": datetime.now(timezone.utc).isoformat(),
            **(info or {}),
        }
        self.state["failed"].pop(key, None)
        self._save()

    def mark_failed(self, item_id: str | int, error: str) -> None:
        key = str(item_id)
        self.state["failed"][key] = {
            "at": datetime.now(timezone.utc).isoformat(),
            "error": error,
        }
        self._save()

    def set_meta(self, key: str, value: Any) -> None:
        self.state["meta"][key] = value
        self._save()

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    @property
    def completed_count(self) -> int:
        return len(self.state["completed"])

    @property
    def failed_count(self) -> int:
        return len(self.state["failed"])
