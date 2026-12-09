from __future__ import annotations

import json
import math
from collections import Counter
from typing import Any
import duckdb

from src.config import Settings, get_settings


def compute_persona_metrics(settings: Settings | None = None) -> dict[str, Any]:
    """Calculate behavioral listening metrics from DuckDB Gold Star Schema tables."""
    cfg = settings or get_settings()
    if not cfg.duckdb_path.exists():
        raise FileNotFoundError(f"Warehouse DB not found at {cfg.duckdb_path}")

    with duckdb.connect(str(cfg.duckdb_path), read_only=True) as conn:
        overview = conn.execute(
            """
            SELECT
                COUNT(*) AS total_plays,
                COALESCE(ROUND(SUM(estimated_listen_minutes), 1), 0) AS total_listen_minutes,
                COUNT(DISTINCT song_key) AS unique_songs,
                COUNT(DISTINCT artist_key) AS unique_artists,
                COUNT(DISTINCT primary_genre_key) AS unique_genres,
                COUNT(DISTINCT played_date) AS active_days,
                COALESCE(ROUND(100.0 * SUM(CASE WHEN time_of_day_bucket = 'late_night' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1), 0) AS late_night_pct,
                COALESCE(ROUND(100.0 * SUM(CASE WHEN time_of_day_bucket = 'morning' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1), 0) AS morning_pct,
                COALESCE(ROUND(100.0 * SUM(CASE WHEN time_of_day_bucket = 'afternoon' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1), 0) AS afternoon_pct,
                COALESCE(ROUND(100.0 * SUM(CASE WHEN time_of_day_bucket = 'evening' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1), 0) AS evening_pct,
                COALESCE(ROUND(100.0 * SUM(CASE WHEN is_weekend THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1), 0) AS weekend_pct,
                COALESCE(ROUND(100.0 * SUM(CASE WHEN language_region = 'Vietnamese' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1), 0) AS vietnamese_share_pct
            FROM fct_plays
            """
        ).fetchone()

        if not overview or int(overview[0]) == 0:
            raise ValueError("No music plays found in fct_plays.")

        (
            total_plays,
            total_minutes,
            unique_songs,
            unique_artists,
            unique_genres,
            active_days,
            late_night_pct,
            morning_pct,
            afternoon_pct,
            evening_pct,
            weekend_pct,
            vietnamese_share_pct,
        ) = overview

        top_songs_rows = conn.execute(
            """
            SELECT clean_song_title, artist_name, primary_genre, play_count,
                   total_listen_minutes, popularity_tier, youtube_url, video_id
            FROM mart_top_songs
            ORDER BY play_count DESC, total_listen_minutes DESC
            LIMIT 10
            """
        ).fetchall()

        least_songs_rows = conn.execute(
            """
            SELECT clean_song_title, artist_name, primary_genre, play_count,
                   total_listen_minutes, popularity_tier, youtube_url, video_id
            FROM mart_least_played_songs
            ORDER BY play_count ASC, total_listen_minutes ASC, last_played_at ASC
            LIMIT 10
            """
        ).fetchall()

        top_artists_rows = conn.execute(
            """
            SELECT artist_name, COUNT(*) AS play_count, ROUND(SUM(estimated_listen_minutes), 1) AS minutes
            FROM fct_plays
            GROUP BY artist_name
            ORDER BY play_count DESC
            LIMIT 5
            """
        ).fetchall()

        top_genres_rows = conn.execute(
            """
            SELECT genre_name, play_count, play_share_pct
            FROM mart_top_genres
            ORDER BY play_count DESC
            """
        ).fetchall()

        peak_hour_row = conn.execute(
            """
            SELECT hour_of_day, COUNT(*) AS cnt
            FROM fct_plays
            GROUP BY hour_of_day
            ORDER BY cnt DESC
            LIMIT 1
            """
        ).fetchone()

        popularity_rows = conn.execute(
            """
            SELECT s.popularity_tier, s.mood_tags_json, s.primary_genre, COUNT(*) AS cnt
            FROM fct_plays f
            INNER JOIN dim_songs s ON f.song_key = s.song_key
            GROUP BY s.popularity_tier, s.mood_tags_json, s.primary_genre
            """
        ).fetchall()

        non_music_filtered_row = conn.execute(
            """
            SELECT COUNT(*)
            FROM stg_watch_events w
            INNER JOIN stg_video_metadata m ON w.video_id = m.video_id
            WHERE m.is_music = FALSE
            """
        ).fetchone()

    # 1. Repeat / Loyalty Score (0..100)
    top5_plays = sum(int(r[3]) for r in top_songs_rows[:5])
    top5_concentration = (top5_plays / total_plays) * 100.0
    avg_plays_per_song = total_plays / max(unique_songs, 1)
    repeat_loyalty_score = round(
        min(100.0, 0.55 * top5_concentration + 0.45 * min(100.0, avg_plays_per_song * 4.5)),
        1,
    )

    # 2. Normalized Shannon Entropy of Genres (0..100)
    if len(top_genres_rows) > 1:
        probs = [float(r[1]) / total_plays for r in top_genres_rows if float(r[1]) > 0]
        raw_entropy = -sum(p * math.log(p) for p in probs)
        max_entropy = math.log(len(probs))
        genre_diversity_score = round((raw_entropy / max_entropy) * 100.0, 1)
    else:
        genre_diversity_score = 0.0

    # 3. Indie / Underground Affinity & Dominant Moods
    indie_plays = 0
    mood_counter: Counter[str] = Counter()
    for tier, mood_json, genre_name, cnt in popularity_rows:
        play_cnt = int(cnt)
        if tier == "indie_niche" or "indie" in str(genre_name).lower():
            indie_plays += play_cnt
        try:
            for mood in json.loads(mood_json or "[]"):
                mood_counter[str(mood)] += play_cnt
        except json.JSONDecodeError:
            pass

    indie_affinity_pct = round(100.0 * indie_plays / total_plays, 1)
    top_moods = [m for m, _ in mood_counter.most_common(4)]

    # 4. Dominant Time-of-day Bucket
    time_buckets = {
        "late_night": float(late_night_pct),
        "morning": float(morning_pct),
        "afternoon": float(afternoon_pct),
        "evening": float(evening_pct),
    }
    dominant_time_bucket = max(time_buckets, key=time_buckets.get)
    peak_hour = int(peak_hour_row[0]) if peak_hour_row else 22

    def _row_to_song_dict(r: tuple[Any, ...]) -> dict[str, Any]:
        return {
            "title": r[0],
            "artist": r[1],
            "genre": r[2],
            "plays": int(r[3]),
            "minutes": float(r[4]),
            "youtube_url": r[6],
            "video_id": r[7],
        }

    top_songs_list = [_row_to_song_dict(r) for r in top_songs_rows[:5]]
    least_songs_list = [_row_to_song_dict(r) for r in least_songs_rows[:5]]

    return {
        "total_plays": int(total_plays),
        "total_listen_minutes": float(total_minutes),
        "total_listen_hours": round(float(total_minutes) / 60.0, 1),
        "non_music_videos_filtered": int(non_music_filtered_row[0]) if non_music_filtered_row else 0,
        "unique_songs": int(unique_songs),
        "unique_artists": int(unique_artists),
        "unique_genres": int(unique_genres),
        "active_days": int(active_days),
        "avg_plays_per_song": round(avg_plays_per_song, 1),
        "repeat_loyalty_score": repeat_loyalty_score,
        "top5_concentration_pct": round(top5_concentration, 1),
        "genre_diversity_score": genre_diversity_score,
        "indie_affinity_pct": indie_affinity_pct,
        "vietnamese_share_pct": float(vietnamese_share_pct),
        "late_night_pct": float(late_night_pct),
        "morning_pct": float(morning_pct),
        "afternoon_pct": float(afternoon_pct),
        "evening_pct": float(evening_pct),
        "weekend_pct": float(weekend_pct),
        "dominant_time_bucket": dominant_time_bucket,
        "peak_hour": peak_hour,
        "top_moods": top_moods,
        "most_played_song": top_songs_list[0] if top_songs_list else None,
        "least_played_song": least_songs_list[0] if least_songs_list else None,
        "top_songs": top_songs_list,
        "least_played_songs": least_songs_list,
        "top_artists": [
            {"artist": r[0], "plays": int(r[1]), "minutes": float(r[2])}
            for r in top_artists_rows
        ],
        "top_genres": [
            {"genre": r[0], "plays": int(r[1]), "share_pct": float(r[2])}
            for r in top_genres_rows[:5]
        ],
    }
