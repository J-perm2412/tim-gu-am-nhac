from dagster import (
    AssetExecutionContext,
    Definitions,
    ScheduleDefinition,
    asset,
    define_asset_job,
)

from src.cli import run_dbt_build
from src.config import get_settings
from src.enrichment.pipeline import enrich_watched_videos
from src.ingestion.takeout_loader import ingest_takeout_directory
from src.ingestion.ytmusic_poller import poll_ytmusic_account_history
from src.persona.persona_profiler import build_and_persist_music_persona
from src.storage.warehouse_loader import sync_bronze_to_warehouse_raw


@asset(group_name="1_bronze_ingestion", compute_kind="python")
def bronze_watch_events(context: AssetExecutionContext) -> dict:
    """Nạp lịch sử xem YouTube từ Google Takeout + đồng bộ incremental tài khoản."""
    cfg = get_settings()
    takeout_res = ingest_takeout_directory(cfg)
    poller_res = poll_ytmusic_account_history(cfg)
    summary = {"takeout": takeout_res, "ytmusic_poller": poller_res}
    context.log.info(f"Bronze Watch Events ingested: {summary}")
    return summary


@asset(
    deps=[bronze_watch_events],
    group_name="2_enrichment",
    compute_kind="youtube_api_lastfm",
)
def bronze_video_metadata(context: AssetExecutionContext) -> dict:
    """Làm sạch tiêu đề video, lọc video âm nhạc trên YouTube thường và gắn nhãn thể loại."""
    cfg = get_settings()
    stats = enrich_watched_videos(cfg)
    context.log.info(f"Enriched video metadata: {stats}")
    return stats


@asset(
    deps=[bronze_watch_events, bronze_video_metadata],
    group_name="3_warehouse_raw",
    compute_kind="duckdb",
)
def warehouse_raw_tables(context: AssetExecutionContext) -> dict:
    """Đồng bộ Parquet từ tầng Bronze vào schema `raw` của DuckDB."""
    cfg = get_settings()
    stats = sync_bronze_to_warehouse_raw(cfg)
    context.log.info(f"Synced raw warehouse tables: {stats}")
    return stats


@asset(
    deps=[warehouse_raw_tables],
    group_name="4_dbt_star_schema",
    compute_kind="dbt",
)
def dbt_star_schema_marts(context: AssetExecutionContext) -> dict:
    """Chạy dbt build tạo tầng Silver, Gold Star Schema (dim_songs, dim_artists, dim_genres, fct_plays) và dbt tests."""
    cfg = get_settings()
    run_dbt_build(cfg)
    context.log.info("dbt build & data quality tests succeeded.")
    return {"status": "success"}


@asset(
    deps=[dbt_star_schema_marts],
    group_name="5_persona_analytics",
    compute_kind="rule_and_gemini",
)
def gold_music_persona(context: AssetExecutionContext) -> dict:
    """Tính chỉ số hành vi nghe nhạc và sinh hồ sơ Phong cách âm nhạc (Rule-based + Gemini LLM)."""
    cfg = get_settings()
    profile = build_and_persist_music_persona(cfg)
    context.log.info(f"Generated persona: {profile.archetype_title}")
    return {
        "archetype_code": profile.archetype_code,
        "archetype_title": profile.archetype_title,
        "llm_used": profile.llm_model_used or "rule_based_only",
    }


refresh_youtube_persona_job = define_asset_job(
    name="refresh_youtube_music_persona",
    selection="*",
)

every_6_hours_schedule = ScheduleDefinition(
    job=refresh_youtube_persona_job,
    cron_schedule="0 */6 * * *",
    execution_timezone="Asia/Ho_Chi_Minh",
)

defs = Definitions(
    assets=[
        bronze_watch_events,
        bronze_video_metadata,
        warehouse_raw_tables,
        dbt_star_schema_marts,
        gold_music_persona,
    ],
    jobs=[refresh_youtube_persona_job],
    schedules=[every_6_hours_schedule],
)
