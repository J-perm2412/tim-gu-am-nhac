from __future__ import annotations

import duckdb

from src.config import Settings, get_settings


def sync_bronze_to_warehouse_raw(settings: Settings | None = None) -> dict[str, int]:
    """Load Bronze Parquet datasets into Warehouse `raw` schema.

    Keeping `raw.watch_events` and `raw.video_metadata` as standard SQL tables allows
    our dbt models to remain 100% compatible between DuckDB (Phase 1) and PostgreSQL (Phase 2).
    """
    cfg = settings or get_settings()
    watch_parquet = cfg.bronze_dir / "watch_events" / "latest.parquet"
    meta_parquet = cfg.bronze_dir / "video_metadata" / "latest.parquet"

    if not watch_parquet.exists() or not meta_parquet.exists():
        raise FileNotFoundError(
            "Bronze Parquet tables not found. Run ingestion and enrichment first."
        )

    cfg.duckdb_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(cfg.duckdb_path)) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS raw;")
        conn.execute(
            "CREATE OR REPLACE TABLE raw.watch_events AS SELECT * FROM read_parquet(?);",
            [str(watch_parquet)],
        )
        conn.execute(
            "CREATE OR REPLACE TABLE raw.video_metadata AS SELECT * FROM read_parquet(?);",
            [str(meta_parquet)],
        )
        watch_count_row = conn.execute("SELECT COUNT(*) FROM raw.watch_events;").fetchone()
        meta_count_row = conn.execute("SELECT COUNT(*) FROM raw.video_metadata;").fetchone()

    return {
        "raw_watch_events": int(watch_count_row[0]) if watch_count_row else 0,
        "raw_video_metadata": int(meta_count_row[0]) if meta_count_row else 0,
    }
