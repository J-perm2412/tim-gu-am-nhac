from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol
import pandas as pd

from src.config import Settings, get_settings


class BronzeStorageBackend(Protocol):
    """Storage abstraction so Phase 1 (Local Parquet/JSONL) upgrades cleanly to Phase 2 (MinIO/S3)."""

    def write_jsonl_partition(
        self, dataset: str, partition_date: str, batch_name: str, records: list[dict[str, Any]]
    ) -> Path: ...

    def write_parquet_snapshot(
        self, dataset: str, records: list[dict[str, Any]], key_column: str
    ) -> Path: ...

    def read_parquet_dataset(self, dataset: str) -> pd.DataFrame: ...


class LocalBronzeStorage:
    """Local filesystem Bronze & Silver-staging lake using partitioned JSONL + consolidated Parquet."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.bronze_root = self.settings.bronze_dir
        self.bronze_root.mkdir(parents=True, exist_ok=True)

    def write_jsonl_partition(
        self,
        dataset: str,
        partition_date: str,
        batch_name: str,
        records: list[dict[str, Any]],
    ) -> Path:
        """Write raw immutable JSONL batch under data/bronze/<dataset>/dt=<YYYY-MM-DD>/."""
        partition_dir = self.bronze_root / dataset / f"dt={partition_date}"
        partition_dir.mkdir(parents=True, exist_ok=True)
        out_path = partition_dir / f"{batch_name}.jsonl"

        with out_path.open("w", encoding="utf-8") as f:
            for row in records:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

        return out_path

    def upsert_parquet_table(
        self,
        dataset: str,
        records: list[dict[str, Any]],
        key_column: str,
    ) -> tuple[Path, int, int]:
        """Idempotently merge new records into data/bronze/<dataset>/latest.parquet for fast DuckDB/dbt reads.

        Returns:
            (parquet_path, newly_added_count, total_count)
        """
        dataset_dir = self.bronze_root / dataset
        dataset_dir.mkdir(parents=True, exist_ok=True)
        parquet_path = dataset_dir / "latest.parquet"

        if not records and parquet_path.exists():
            existing_df = pd.read_parquet(parquet_path)
            return parquet_path, 0, len(existing_df)
        if not records:
            return parquet_path, 0, 0

        incoming_df = pd.DataFrame(records)
        incoming_df = incoming_df.drop_duplicates(subset=[key_column], keep="last")

        if parquet_path.exists():
            existing_df = pd.read_parquet(parquet_path)
            before_count = len(existing_df)
            existing_keys = set(existing_df[key_column].astype(str))
            new_keys = set(incoming_df[key_column].astype(str)) - existing_keys
            added_count = len(new_keys)

            combined_df = pd.concat([existing_df, incoming_df], ignore_index=True)
            combined_df = combined_df.drop_duplicates(subset=[key_column], keep="last")
        else:
            combined_df = incoming_df
            added_count = len(combined_df)

        combined_df.to_parquet(parquet_path, index=False)
        return parquet_path, added_count, len(combined_df)

    def read_parquet_dataset(self, dataset: str) -> pd.DataFrame:
        parquet_path = self.bronze_root / dataset / "latest.parquet"
        if not parquet_path.exists():
            return pd.DataFrame()
        return pd.read_parquet(parquet_path)


def get_bronze_storage(settings: Settings | None = None) -> LocalBronzeStorage:
    cfg = settings or get_settings()
    if cfg.storage_backend != "local":
        raise NotImplementedError(
            f"Storage backend '{cfg.storage_backend}' is reserved for Phase 2 (MinIO/S3)."
        )
    return LocalBronzeStorage(cfg)
