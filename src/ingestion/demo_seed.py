from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.config import Settings, get_settings
from src.ingestion.takeout_loader import ingest_takeout_directory


# Danh mục video YouTube thực tế (trộn lẫn cả Nhạc trên YouTube thường + Video học tập/giải trí không phải nhạc)
DEMO_CATALOG = [
    # --- Nhạc Indie Việt / Ballad đêm khuya (Nghe lặp lại rất nhiều vào 22h-02h) ---
    {
        "video_id": "v_vu_buocqua",
        "raw_title": "Bước Qua Nhau | Vũ. (Official MV)",
        "channel_name": "Vũ. Official",
        "category_id": "10",
        "duration_seconds": 258,
        "view_count": 48_500_000,
        "primary_genre": "Indie Pop / Ballad",
        "genres": ["Indie Việt", "Ballad", "V-Pop"],
        "mood_tags": ["melancholic", "nostalgic", "chill", "late-night"],
        "language_region": "Vietnamese",
        "weight": 26,
        "preferred_hours": [22, 23, 0, 1],
    },
    {
        "video_id": "v_vu_lalung",
        "raw_title": "Lạ Lùng - Vũ. (Original)",
        "channel_name": "Vũ. Official",
        "category_id": "10",
        "duration_seconds": 262,
        "view_count": 92_000_000,
        "primary_genre": "Indie Acoustic",
        "genres": ["Indie Việt", "Acoustic", "Ballad"],
        "mood_tags": ["acoustic", "sad", "nostalgic", "late-night"],
        "language_region": "Vietnamese",
        "weight": 22,
        "preferred_hours": [22, 23, 0, 1, 2],
    },
    {
        "video_id": "v_ngot_landau",
        "raw_title": "Ngọt - Lần Cuối (đi bên em xót xa người ơi) [Official Audio]",
        "channel_name": "Ngọt",
        "category_id": "10",
        "duration_seconds": 224,
        "view_count": 31_000_000,
        "primary_genre": "Indie Rock / Pop",
        "genres": ["Indie Việt", "Indie Rock", "Alternative"],
        "mood_tags": ["bittersweet", "indie", "emotional"],
        "language_region": "Vietnamese",
        "weight": 24,
        "preferred_hours": [21, 22, 23, 0, 1],
    },
    {
        "video_id": "v_chillies_vungkyuc",
        "raw_title": "Vùng Ký Ức - Chillies [Official Music Video]",
        "channel_name": "Chillies",
        "category_id": "10",
        "duration_seconds": 291,
        "view_count": 44_200_000,
        "primary_genre": "Indie Rock / Ballad",
        "genres": ["Indie Việt", "Pop Rock", "Ballad"],
        "mood_tags": ["nostalgic", "emotional", "late-night"],
        "language_region": "Vietnamese",
        "weight": 18,
        "preferred_hours": [20, 21, 22, 23, 0],
    },
    {
        "video_id": "v_caheo_bandoidời",
        "raw_title": "Cá Hồi Hoang - Điền Vào Ô Trống (Official Visualizer)",
        "channel_name": "Cá Hồi Hoang",
        "category_id": "10",
        "duration_seconds": 247,
        "view_count": 4_100_000,
        "primary_genre": "Alternative / Indie Rock",
        "genres": ["Indie Việt", "Alternative Rock"],
        "mood_tags": ["introspective", "indie", "chill"],
        "language_region": "Vietnamese",
        "weight": 15,
        "preferred_hours": [22, 23, 0, 1],
    },
    # --- V-Pop / R&B hiện đại ---
    {
        "video_id": "v_mck_chim_sau",
        "raw_title": "Chìm Sâu - RPT MCK (feat. Trung Trần) | Official Lyrics Video",
        "channel_name": "RPT MCK",
        "category_id": "10",
        "duration_seconds": 196,
        "view_count": 72_000_000,
        "primary_genre": "R&B / Hip-Hop",
        "genres": ["R&B", "Rap Việt", "V-Pop"],
        "mood_tags": ["groovy", "chill", "romantic"],
        "language_region": "Vietnamese",
        "weight": 17,
        "preferred_hours": [15, 16, 20, 21, 22],
    },
    {
        "video_id": "v_tlinh_neu_luc_do",
        "raw_title": "tlinh - nếu lúc đó (ft. 2pillz) | OFFICIAL MUSIC VIDEO",
        "channel_name": "tlinh",
        "category_id": "10",
        "duration_seconds": 265,
        "view_count": 68_000_000,
        "primary_genre": "R&B / Pop",
        "genres": ["R&B", "V-Pop"],
        "mood_tags": ["emotional", "chill", "late-night"],
        "language_region": "Vietnamese",
        "weight": 14,
        "preferred_hours": [21, 22, 23, 0],
    },
    {
        "video_id": "v_den_mangtien",
        "raw_title": "Đen - Lối Nhỏ ft. Phương Anh Đào (M/V)",
        "channel_name": "Đen Vâu Official",
        "category_id": "10",
        "duration_seconds": 255,
        "view_count": 165_000_000,
        "primary_genre": "Acoustic Rap / Hip-Hop",
        "genres": ["Rap Việt", "Hip-Hop", "Acoustic"],
        "mood_tags": ["storytelling", "chill", "thoughtful"],
        "language_region": "Vietnamese",
        "weight": 16,
        "preferred_hours": [18, 19, 21, 22, 23],
    },
    {
        "video_id": "v_sontung_chungta",
        "raw_title": "SƠN TÙNG M-TP | CHÚNG TA CỦA TƯƠNG LAI | OFFICIAL MUSIC VIDEO",
        "channel_name": "Sơn Tùng M-TP Official",
        "category_id": "10",
        "duration_seconds": 249,
        "view_count": 78_000_000,
        "primary_genre": "V-Pop",
        "genres": ["V-Pop", "Pop", "R&B"],
        "mood_tags": ["energetic", "pop", "catchy"],
        "language_region": "Vietnamese",
        "weight": 11,
        "preferred_hours": [12, 13, 19, 20],
    },
    # --- Lofi / Instrumental nghe lúc làm việc / code trên web YouTube ---
    {
        "video_id": "v_lofi_coding_beat",
        "raw_title": "lofi hip hop radio 📚 beats to relax/study to [Chill Mix]",
        "channel_name": "Lofi Girl",
        "category_id": "10",
        "duration_seconds": 3600,
        "view_count": 35_000_000,
        "primary_genre": "Lofi Hip-Hop",
        "genres": ["Lofi", "Instrumental", "Chillhop"],
        "mood_tags": ["focus", "study", "relax", "instrumental"],
        "language_region": "Instrumental",
        "weight": 19,
        "preferred_hours": [8, 9, 10, 14, 15, 16],
    },
    {
        "video_id": "v_citypop_tokyo_night",
        "raw_title": "80s Japanese City Pop Playlist - Late Night Drive Mix",
        "channel_name": "Tokyo Sunset Vibes",
        "category_id": "10",
        "duration_seconds": 2700,
        "view_count": 2_400_000,
        "primary_genre": "City Pop",
        "genres": ["City Pop", "J-Pop", "Synthpop"],
        "mood_tags": ["retro", "groovy", "night-drive"],
        "language_region": "Japanese",
        "weight": 10,
        "preferred_hours": [14, 15, 22, 23],
    },
    # --- US-UK / Indie International / K-R&B ---
    {
        "video_id": "v_keshi_limbo",
        "raw_title": "keshi - LIMBO (Visualizer)",
        "channel_name": "keshi",
        "category_id": "10",
        "duration_seconds": 213,
        "view_count": 51_000_000,
        "primary_genre": "Alternative R&B",
        "genres": ["R&B", "Indie Pop", "Lo-fi R&B"],
        "mood_tags": ["chill", "melancholic", "late-night"],
        "language_region": "US-UK",
        "weight": 16,
        "preferred_hours": [21, 22, 23, 0, 1],
    },
    {
        "video_id": "v_joji_glimpse",
        "raw_title": "Joji - Glimpse of Us (Official Video)",
        "channel_name": "Joji",
        "category_id": "10",
        "duration_seconds": 233,
        "view_count": 125_000_000,
        "primary_genre": "Ballad / Alternative R&B",
        "genres": ["Ballad", "Alternative R&B", "Pop"],
        "mood_tags": ["sad", "piano", "emotional"],
        "language_region": "US-UK",
        "weight": 13,
        "preferred_hours": [22, 23, 0, 1],
    },
    {
        "video_id": "v_wave_to_earth_seasons",
        "raw_title": "wave to earth - seasons (Official Lyric Video)",
        "channel_name": "wave to earth",
        "category_id": "10",
        "duration_seconds": 256,
        "view_count": 39_000_000,
        "primary_genre": "K-Indie / Jazz Pop",
        "genres": ["K-Indie", "Indie Pop", "Soft Rock"],
        "mood_tags": ["dreamy", "chill", "warm"],
        "language_region": "Korean/English",
        "weight": 15,
        "preferred_hours": [16, 17, 22, 23, 0],
    },
    # --- Live Session / Cover trên YouTube thường (đôi khi uploader để Category 22/24!) ---
    {
        "video_id": "v_maylangthang_cover",
        "raw_title": "Tháng Tư Là Lời Nói Dối Của Em - Hà Anh Tuấn [Live Acoustic Session]",
        "channel_name": "See Sing Share",
        "category_id": "24",  # Entertainment nhưng thực chất là Live Acoustic Music!
        "duration_seconds": 325,
        "view_count": 28_000_000,
        "primary_genre": "Acoustic Ballad",
        "genres": ["Ballad", "Acoustic", "V-Pop"],
        "mood_tags": ["live", "acoustic", "romantic"],
        "language_region": "Vietnamese",
        "weight": 12,
        "preferred_hours": [20, 21, 22, 23],
    },
    # --- VIDEO KHÔNG PHẢI NHẠC trên YouTube thường (để kiểm chứng bộ lọc Non-Music!) ---
    {
        "video_id": "v_nonmusic_dbt_tutorial",
        "raw_title": "Full dbt + DuckDB Data Engineering Tutorial for Beginners (2026)",
        "channel_name": "Data Engineering Lab",
        "category_id": "28",  # Science & Technology
        "duration_seconds": 2840,
        "view_count": 210_000,
        "is_non_music": True,
        "weight": 9,
        "preferred_hours": [9, 10, 14, 15, 20],
    },
    {
        "video_id": "v_nonmusic_tech_review",
        "raw_title": "Đánh giá chi tiết laptop lập trình sau 6 tháng sử dụng",
        "channel_name": "Vật Vờ Studio",
        "category_id": "28",
        "duration_seconds": 910,
        "view_count": 540_000,
        "is_non_music": True,
        "weight": 8,
        "preferred_hours": [12, 13, 19],
    },
    {
        "video_id": "v_nonmusic_gaming",
        "raw_title": "Highlight Chung Kết Thế Giới Liên Minh Huyền Thoại T1 vs BLG",
        "channel_name": "VETV7 ESPORTS",
        "category_id": "20",  # Gaming
        "duration_seconds": 1520,
        "view_count": 1_800_000,
        "is_non_music": True,
        "weight": 7,
        "preferred_hours": [19, 20, 21],
    },
    {
        "video_id": "v_nonmusic_podcast",
        "raw_title": "Podcast Tài Chính Cá Nhân & Tư Duy Sự Nghiệp Tuổi 25",
        "channel_name": "Vietcetera",
        "category_id": "22",
        "duration_seconds": 3400,
        "view_count": 420_000,
        "is_non_music": True,
        "weight": 6,
        "preferred_hours": [7, 8, 12, 18],
    },
]


def generate_demo_takeout_file(
    settings: Settings | None = None,
    num_events: int = 420,
    days_back: int = 60,
    seed: int = 42,
) -> Path:
    """Create a realistic Google Takeout watch-history.json file in data/landing_takeout/
    and pre-seed metadata cache for offline end-to-end execution.
    """
    cfg = settings or get_settings()
    rng = random.Random(seed)
    now_local = datetime.now(timezone(timedelta(hours=7)))

    weights = [item["weight"] for item in DEMO_CATALOG]
    takeout_entries = []

    for i in range(num_events):
        chosen = rng.choices(DEMO_CATALOG, weights=weights, k=1)[0]
        day_offset = rng.randint(0, days_back - 1)
        hour = rng.choice(chosen["preferred_hours"])
        minute = rng.randint(0, 59)
        second = rng.randint(0, 59)

        event_dt_local = (now_local - timedelta(days=day_offset)).replace(
            hour=hour, minute=minute, second=second, microsecond=0
        )
        event_dt_utc = event_dt_local.astimezone(timezone.utc)

        prefix = "Đã xem " if i % 2 == 0 else "Watched "
        takeout_entries.append(
            {
                "header": "YouTube",
                "title": f"{prefix}{chosen['raw_title']}",
                "titleUrl": f"https://www.youtube.com/watch?v={chosen['video_id']}",
                "subtitles": [
                    {
                        "name": chosen["channel_name"],
                        "url": f"https://www.youtube.com/@{chosen['channel_name'].replace(' ', '')}",
                    }
                ],
                "time": event_dt_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "products": ["YouTube"],
                "activityControls": ["Lịch sử xem trên YouTube"],
            }
        )

    # Thêm 2 bản ghi quảng cáo Google Ads để kiểm tra bộ lọc Ads của Takeout Loader
    takeout_entries.append(
        {
            "header": "YouTube",
            "title": "Đã xem Quảng cáo ứng dụng mua sắm",
            "titleUrl": "https://www.youtube.com/watch?v=ad_video_999",
            "time": now_local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "products": ["YouTube"],
            "details": [{"name": "Từ Google Ads"}],
        }
    )

    takeout_entries.sort(key=lambda x: x["time"], reverse=True)
    out_file = cfg.landing_takeout_dir / "demo_watch-history.json"
    out_file.write_text(
        json.dumps(takeout_entries, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Ghi kèm catalog gợi ý vào cache/demo_catalog.json để chạy offline không cần API key vẫn có metadata thực tế
    demo_meta_path = cfg.cache_dir / "demo_catalog_seed.json"
    demo_meta_path.write_text(
        json.dumps(DEMO_CATALOG, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out_file


def seed_and_ingest_demo(settings: Settings | None = None) -> dict[str, int]:
    cfg = settings or get_settings()
    generate_demo_takeout_file(cfg)
    return ingest_takeout_directory(cfg, force=True)
