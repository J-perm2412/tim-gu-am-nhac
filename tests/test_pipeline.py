from __future__ import annotations

from pathlib import Path
import duckdb

from src.config import Settings
from src.enrichment.pipeline import classify_is_music, enrich_watched_videos
from src.enrichment.title_cleaner import parse_youtube_music_title
from src.ingestion.demo_seed import generate_demo_takeout_file
from src.ingestion.takeout_loader import extract_video_id, ingest_takeout_directory
from src.persona.persona_profiler import build_and_persist_music_persona
from src.storage.warehouse_loader import sync_bronze_to_warehouse_raw


def test_extract_video_id_variants() -> None:
    assert extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("https://youtu.be/dQw4w9WgXcQ?si=123") == "dQw4w9WgXcQ"
    assert extract_video_id("https://music.youtube.com/watch?v=abc123XYZ00") == "abc123XYZ00"
    assert extract_video_id(None) is None


def test_vietnamese_youtube_title_cleaner() -> None:
    # Trường hợp 'Bài hát | Ca sĩ (Official MV)' -> đảo đúng Ca sĩ nhờ tên kênh
    p1 = parse_youtube_music_title("Bước Qua Nhau | Vũ. (Official MV)", "Vũ. Official")
    assert p1.artist_name == "Vũ."
    assert p1.clean_song_title == "Bước Qua Nhau"

    # Trường hợp 'Ca sĩ - Bài hát (ft. Nghệ sĩ khách mời) | Official Music Video'
    p2 = parse_youtube_music_title(
        "tlinh - nếu lúc đó (ft. 2pillz) | OFFICIAL MUSIC VIDEO", "tlinh"
    )
    assert p2.artist_name == "tlinh"
    assert p2.clean_song_title == "nếu lúc đó"
    assert "2pillz" in p2.featured_artists

    # Trường hợp Live Acoustic Session
    p3 = parse_youtube_music_title(
        "Tháng Tư Là Lời Nói Dối Của Em - Hà Anh Tuấn [Live Acoustic Session]",
        "See Sing Share",
    )
    assert p3.content_variant == "live"


def test_regular_youtube_music_classifier() -> None:
    # Video nhạc Category 10
    is_m1, _, _ = classify_is_music("Lạ Lùng - Vũ.", "Vũ. Official", "10", [])
    assert is_m1 is True

    # Live Acoustic nhưng uploader để Category 24 (Entertainment) trên YouTube thường
    is_m2, _, _ = classify_is_music(
        "Tháng Tư Là Lời Nói Dối Của Em [Live Acoustic Session]",
        "See Sing Share",
        "24",
        [],
    )
    assert is_m2 is True

    # Video học lập trình / Gaming trên YouTube thường phải bị lọc bỏ
    is_m3, _, _ = classify_is_music(
        "Full dbt + DuckDB Data Engineering Tutorial",
        "Data Engineering Lab",
        "28",
        [],
    )
    assert is_m3 is False


def test_idempotent_ingestion_and_enrichment(tmp_path: Path) -> None:
    test_settings = Settings(
        DATA_DIR=str(tmp_path / "data"),
        DUCKDB_PATH=str(tmp_path / "data" / "warehouse" / "test.duckdb"),
    )
    test_settings.ensure_directories()

    # Verify demo takeout generation + idempotent double-ingest
    demo_file = generate_demo_takeout_file(test_settings, num_events=60, seed=7)
    assert demo_file.exists()

    first_run = ingest_takeout_directory(test_settings, force=True)
    assert first_run["records_parsed"] == 60  # Google Ads record must be skipped!

    # Second run without force should skip already-processed file checksum
    second_run = ingest_takeout_directory(test_settings, force=False)
    assert second_run["files_processed"] == 0

    enrich_stats = enrich_watched_videos(test_settings)
    assert enrich_stats["music_videos"] > 0
    assert enrich_stats["non_music_videos"] > 0

    raw_stats = sync_bronze_to_warehouse_raw(test_settings)
    assert raw_stats["raw_watch_events"] >= 60
    with duckdb.connect(str(test_settings.duckdb_path), read_only=True) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM raw.video_metadata WHERE is_music = TRUE").fetchone()[0]
        assert cnt > 0

    # Verify dbt build + most/least played songs with YouTube URLs
    from src.cli import run_dbt_build
    from src.persona.metrics_calculator import compute_persona_metrics

    run_dbt_build(test_settings)
    metrics = compute_persona_metrics(test_settings)

    most = metrics["most_played_song"]
    least = metrics["least_played_song"]
    assert most is not None and least is not None
    assert most["plays"] >= least["plays"]
    assert str(most["youtube_url"]).startswith("https://www.youtube.com/")
    assert str(least["youtube_url"]).startswith("https://www.youtube.com/")

    persona = build_and_persist_music_persona(test_settings)
    assert most["youtube_url"] in persona.rule_based_narrative
    assert least["youtube_url"] in persona.rule_based_narrative


def test_dagster_definitions_load() -> None:
    from orchestration.definitions import defs

    repo = defs.get_repository_def()
    asset_keys = {k.to_user_string() for k in repo.assets_defs_by_key.keys()}
    assert {
        "bronze_watch_events",
        "bronze_video_metadata",
        "warehouse_raw_tables",
        "dbt_star_schema_marts",
        "gold_music_persona",
    }.issubset(asset_keys)

