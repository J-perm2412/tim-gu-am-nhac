from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.config import Settings, get_settings
from src.enrichment.genre_enricher import infer_genres_and_moods
from src.enrichment.title_cleaner import parse_youtube_music_title
from src.enrichment.youtube_client import YOUTUBE_CATEGORIES, fetch_youtube_videos_batch
from src.schemas.models import EnrichedSongMetadata
from src.storage.lake import get_bronze_storage

STRICT_NON_MUSIC_CATEGORIES = {"17", "20", "25", "27", "28"}  # Sports, Gaming, News, Education, Tech

NON_MUSIC_TITLE_RE = re.compile(
    r"\b(?:"
    r"tutorial|course|hướng\s*dẫn|lập\s*trình|python|sql|dbt|duckdb|docker|"
    r"đánh\s*giá|review\s*laptop|unbox|podcast|tin\s*tức|thời\s*sự|"
    r"highlight\s*chung\s*kết|esports|gameplay|walkthrough|vlog\s*du\s*lịch"
    r")\b",
    re.IGNORECASE,
)

MUSIC_SIGNAL_RE = re.compile(
    r"(?:"
    r"official\s*(?:music\s*)?(?:video|mv|audio|lyric[s]?|visualizer)|"
    r"\bm/v\b|\bmv\b|\blyrics?\b|\bacoustic\b|\bcover\b|\blive\s*session\b|"
    r"\blofi\b|\blo-fi\b|\bplaylist\b|\bchill\s*mix\b|\bost\b|\bremix\b|\bvisualizer\b|"
    r"-\s*topic$"
    r")",
    re.IGNORECASE,
)


def classify_is_music(
    raw_title: str,
    channel_title: str,
    category_id: str,
    youtube_topics: list[str],
) -> tuple[bool, float, str]:
    """Multi-signal classifier separating Music from non-music videos on regular YouTube."""
    has_music_topic = any("music" in t.lower() or t in {"Jazz", "Ballad"} for t in youtube_topics)
    blob = f"{raw_title} {channel_title}"

    if category_id == "10":
        return True, 0.98, "youtube_category_10_music"

    if has_music_topic and category_id not in STRICT_NON_MUSIC_CATEGORIES:
        return True, 0.92, "wikipedia_music_topic"

    if category_id in STRICT_NON_MUSIC_CATEGORIES:
        return False, 0.95, f"non_music_category_{category_id}"

    if NON_MUSIC_TITLE_RE.search(blob) and not MUSIC_SIGNAL_RE.search(blob):
        return False, 0.90, "non_music_title_keywords"

    if MUSIC_SIGNAL_RE.search(blob):
        return True, 0.85, "regular_youtube_music_title_signal"

    # Check 'Artist - Track' pattern when category is unknown ("0") or general entertainment ("22", "24")
    if (" - " in raw_title or " | " in raw_title) and not NON_MUSIC_TITLE_RE.search(blob):
        return True, 0.68, "artist_track_title_pattern"

    return False, 0.70, "unmatched_general_video"


class MetadataCache:
    def __init__(self, cache_file: Path) -> None:
        self.cache_file = cache_file

    def load(self) -> dict[str, dict[str, Any]]:
        if not self.cache_file.exists():
            return {}
        try:
            return json.loads(self.cache_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def save(self, data: dict[str, dict[str, Any]]) -> None:
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.cache_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )


def enrich_watched_videos(
    settings: Settings | None = None,
    force_refresh: bool = False,
) -> dict[str, int]:
    """Enrich unique watched video_ids with YouTube API + Last.fm + Smart Regular-YouTube Classifier."""
    cfg = settings or get_settings()
    storage = get_bronze_storage(cfg)
    watch_df = storage.read_parquet_dataset("watch_events")

    if watch_df.empty:
        return {"unique_videos": 0, "newly_enriched": 0, "music_videos": 0, "non_music_videos": 0}

    # Map distinct video_id -> latest observed (raw_title, channel_name)
    unique_rows = (
        watch_df.sort_values("played_at", ascending=False)
        .drop_duplicates(subset=["video_id"], keep="first")[["video_id", "raw_title", "channel_name"]]
        .to_dict(orient="records")
    )

    cache_mgr = MetadataCache(cfg.cache_dir / "video_metadata_cache.json")
    cached_map = {} if force_refresh else cache_mgr.load()

    # Load optional demo seed catalog for demo video IDs ('v_*')
    demo_seed_map: dict[str, dict[str, Any]] = {}
    demo_seed_file = cfg.cache_dir / "demo_catalog_seed.json"
    if demo_seed_file.exists():
        for entry in json.loads(demo_seed_file.read_text(encoding="utf-8")):
            demo_seed_map[entry["video_id"]] = entry

    missing_rows = [r for r in unique_rows if r["video_id"] not in cached_map]
    real_missing_ids = [
        r["video_id"] for r in missing_rows if r["video_id"] not in demo_seed_map
    ]

    yt_api_data = fetch_youtube_videos_batch(real_missing_ids, cfg.youtube_api_key)

    newly_enriched = 0
    for row in missing_rows:
        vid = row["video_id"]
        fallback_title = str(row["raw_title"])
        fallback_channel = str(row["channel_name"])

        if vid in demo_seed_map:
            seed_item = demo_seed_map[vid]
            raw_title = seed_item["raw_title"]
            channel_title = seed_item["channel_name"]
            cat_id = str(seed_item.get("category_id", "0"))
            parsed = parse_youtube_music_title(raw_title, channel_title)
            is_music, conf, reason = classify_is_music(raw_title, channel_title, cat_id, [])

            if is_music:
                primary_genre = seed_item.get("primary_genre", "V-Pop")
                genres = seed_item.get("genres", [primary_genre])
                moods = seed_item.get("mood_tags", ["chill"])
                lang_region = seed_item.get("language_region", "Vietnamese")
            else:
                primary_genre, genres, moods, lang_region = "Non-Music", [], [], "Unknown"

            record = EnrichedSongMetadata(
                video_id=vid,
                raw_title=raw_title,
                channel_title=channel_title,
                clean_song_title=parsed.clean_song_title,
                artist_name=parsed.artist_name,
                featured_artists=parsed.featured_artists,
                content_variant=parsed.content_variant,
                category_id=cat_id,
                category_name=YOUTUBE_CATEGORIES.get(cat_id, "Unknown"),
                duration_seconds=int(seed_item.get("duration_seconds", 0)),
                view_count=int(seed_item.get("view_count", 0)),
                is_music=is_music,
                music_confidence=conf,
                classification_reason=reason,
                primary_genre=primary_genre,
                genres=genres,
                mood_tags=moods,
                language_region=lang_region,
                enrichment_source="demo_seed_catalog",
            )
        else:
            yt_info = yt_api_data.get(vid, {})
            raw_title = yt_info.get("raw_title") or fallback_title
            channel_title = yt_info.get("channel_title") or fallback_channel
            cat_id = str(yt_info.get("category_id", "0"))
            yt_topics = yt_info.get("youtube_topics", [])
            yt_tags = yt_info.get("youtube_tags", [])

            parsed = parse_youtube_music_title(raw_title, channel_title)
            is_music, conf, reason = classify_is_music(
                raw_title, channel_title, cat_id, yt_topics
            )

            if is_music:
                primary_genre, genres, moods, lang_region = infer_genres_and_moods(
                    raw_title=raw_title,
                    artist_name=parsed.artist_name,
                    clean_song_title=parsed.clean_song_title,
                    youtube_topics=yt_topics,
                    youtube_tags=yt_tags,
                    lastfm_api_key=cfg.lastfm_api_key,
                )
            else:
                primary_genre, genres, moods, lang_region = "Non-Music", [], [], "Unknown"

            source_label = "youtube_api" if vid in yt_api_data else "heuristic"
            if cfg.lastfm_api_key and is_music:
                source_label += "+lastfm"

            record = EnrichedSongMetadata(
                video_id=vid,
                raw_title=raw_title,
                channel_title=channel_title,
                channel_id=yt_info.get("channel_id"),
                clean_song_title=parsed.clean_song_title,
                artist_name=parsed.artist_name,
                featured_artists=parsed.featured_artists,
                content_variant=parsed.content_variant,
                category_id=cat_id,
                category_name=yt_info.get("category_name", YOUTUBE_CATEGORIES.get(cat_id, "Unknown")),
                duration_seconds=int(yt_info.get("duration_seconds", 240 if is_music else 0)),
                view_count=int(yt_info.get("view_count", 0)),
                like_count=int(yt_info.get("like_count", 0)),
                published_at=yt_info.get("published_at"),
                youtube_topics=yt_topics,
                youtube_tags=yt_tags,
                is_music=is_music,
                music_confidence=conf,
                classification_reason=reason,
                primary_genre=primary_genre,
                genres=genres,
                mood_tags=moods,
                language_region=lang_region,
                enrichment_source=source_label,
            )

        cached_map[vid] = record.model_dump(mode="json")
        newly_enriched += 1

    cache_mgr.save(cached_map)

    # Export flattened Parquet for DuckDB / dbt consumption
    parquet_rows: list[dict[str, Any]] = []
    music_count = 0
    non_music_count = 0

    for vid in [r["video_id"] for r in unique_rows]:
        item = cached_map[vid].copy()
        if item.get("is_music"):
            music_count += 1
        else:
            non_music_count += 1

        # Store array fields as JSON strings for universal SQL compatibility (DuckDB & Postgres Phase 2)
        for list_col in ("featured_artists", "youtube_topics", "youtube_tags", "genres", "mood_tags"):
            item[f"{list_col}_json"] = json.dumps(item.get(list_col) or [], ensure_ascii=False)
            item.pop(list_col, None)
        parquet_rows.append(item)

    storage.upsert_parquet_table("video_metadata", parquet_rows, key_column="video_id")

    return {
        "unique_videos": len(unique_rows),
        "newly_enriched": newly_enriched,
        "music_videos": music_count,
        "non_music_videos": non_music_count,
    }
