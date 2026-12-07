from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import Settings, get_settings


class IngestionStateManager:
    """Tracks watermarks and file checksums for idempotent incremental ingestion."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.state_file = self.settings.state_dir / "ingestion_state.json"

    def load_state(self) -> dict[str, Any]:
        if not self.state_file.exists():
            return {"processed_files": {}, "watermarks": {}, "runs": []}
        try:
            return json.loads(self.state_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {"processed_files": {}, "watermarks": {}, "runs": []}

    def save_state(self, state: dict[str, Any]) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(
            json.dumps(state, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )

    @staticmethod
    def compute_file_sha256(file_path: Path) -> str:
        hasher = hashlib.sha256()
        with file_path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def is_file_processed(self, file_path: Path) -> bool:
        state = self.load_state()
        checksum = self.compute_file_sha256(file_path)
        return checksum in state.get("processed_files", {})

    def mark_file_processed(self, file_path: Path, record_count: int) -> None:
        state = self.load_state()
        checksum = self.compute_file_sha256(file_path)
        state.setdefault("processed_files", {})[checksum] = {
            "file_name": file_path.name,
            "record_count": record_count,
            "processed_at": datetime.now(timezone.utc).isoformat(),
        }
        self.save_state(state)

    def update_watermark(self, source_name: str, latest_ts: str, added_count: int) -> None:
        state = self.load_state()
        state.setdefault("watermarks", {})[source_name] = {
            "latest_timestamp": latest_ts,
            "last_added_count": added_count,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.save_state(state)
