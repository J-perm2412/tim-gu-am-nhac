from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from src.config import Settings, get_settings
from src.enrichment.pipeline import enrich_watched_videos
from src.ingestion.demo_seed import generate_demo_takeout_file
from src.ingestion.takeout_loader import ingest_takeout_directory
from src.ingestion.ytmusic_poller import poll_ytmusic_account_history
from src.persona.persona_profiler import build_and_persist_music_persona
from src.storage.warehouse_loader import sync_bronze_to_warehouse_raw


def run_dbt_build(settings: Settings | None = None) -> None:
    """Execute `dbt build` (runs all Silver/Gold SQL models + data quality tests)."""
    cfg = settings or get_settings()
    dbt_executable = Path(sys.executable).parent / ("dbt.exe" if os.name == "nt" else "dbt")
    cmd = [
        str(dbt_executable),
        "build",
        "--project-dir",
        str(cfg.dbt_project_dir),
        "--profiles-dir",
        str(cfg.dbt_project_dir),
    ]
    env = os.environ.copy()
    env["DUCKDB_PATH"] = str(cfg.duckdb_path)

    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"dbt build failed:\n{result.stdout}\n{result.stderr}")
    print(result.stdout)


def run_full_pipeline(use_demo_if_empty: bool = False, force_takeout: bool = False) -> dict:
    cfg = get_settings()

    existing_takeouts = list(cfg.landing_takeout_dir.glob("*.json")) + list(
        cfg.landing_takeout_dir.glob("*.html")
    )
    if use_demo_if_empty and not existing_takeouts:
        demo_path = generate_demo_takeout_file(cfg)
        print(f"[1/5] Đã tạo dữ liệu mẫu thực tế tại: {demo_path}")

    takeout_stats = ingest_takeout_directory(cfg, force=force_takeout)
    ytm_stats = poll_ytmusic_account_history(cfg)
    print(f"[1/5] Ingestion hoàn tất | Takeout: {takeout_stats} | YTMusic Poller: {ytm_stats}")

    enrich_stats = enrich_watched_videos(cfg)
    print(f"[2/5] Enrichment & Lọc nhạc hoàn tất: {enrich_stats}")

    raw_stats = sync_bronze_to_warehouse_raw(cfg)
    print(f"[3/5] Đồng bộ Bronze -> DuckDB Raw hoàn tất: {raw_stats}")

    print("[4/5] Đang chạy dbt build (Silver -> Gold Star Schema + Data Quality Tests)...")
    run_dbt_build(cfg)

    persona = build_and_persist_music_persona(cfg)
    print(
        f"[5/5] Phân tích Phong cách nghe nhạc hoàn tất -> [{persona.archetype_code}] {persona.archetype_title}"
    )

    return {
        "takeout": takeout_stats,
        "ytmusic": ytm_stats,
        "enrichment": enrich_stats,
        "raw_warehouse": raw_stats,
        "persona_archetype": persona.archetype_title,
        "llm_enabled": persona.llm_narrative is not None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube Music Persona Data Engineering CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run-all", help="Chạy trọn vẹn pipeline từ Ingestion đến Persona")
    run_p.add_argument(
        "--demo",
        action="store_true",
        help="Tự động sinh dữ liệu mẫu YouTube thực tế nếu chưa có file Google Takeout",
    )
    run_p.add_argument(
        "--force",
        action="store_true",
        help="Buộc nạp lại các file Takeout đã từng xử lý",
    )

    sub.add_parser("seed-demo", help="Chỉ sinh file dữ liệu mẫu vào data/landing_takeout/")

    args = parser.parse_args()
    if args.command == "seed-demo":
        out = generate_demo_takeout_file()
        print(f"Đã tạo file mẫu: {out}")
    elif args.command == "run-all":
        run_full_pipeline(use_demo_if_empty=args.demo, force_takeout=args.force)


if __name__ == "__main__":
    main()
