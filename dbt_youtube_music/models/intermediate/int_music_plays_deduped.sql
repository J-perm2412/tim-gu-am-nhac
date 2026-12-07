WITH joined AS (
    SELECT
        w.event_id,
        w.video_id,
        w.video_url,
        w.product,
        w.ingestion_source,
        w.played_at_utc,
        w.played_at_local,
        w.played_date,
        w.hour_of_day,
        w.day_of_week,
        w.is_weekend,
        w.time_of_day_bucket,
        m.clean_song_title,
        m.raw_title,
        m.artist_name,
        m.channel_title,
        m.content_variant,
        m.primary_genre,
        m.genres_json,
        m.mood_tags_json,
        m.language_region,
        m.duration_seconds,
        m.view_count,
        m.is_music,
        m.music_confidence,
        m.classification_reason
    FROM {{ ref('stg_watch_events') }} w
    INNER JOIN {{ ref('stg_video_metadata') }} m
        ON w.video_id = m.video_id
    WHERE m.is_music = TRUE
),

deduped_events AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY played_at_utc DESC) AS exact_rn,
        LAG(played_at_utc) OVER (PARTITION BY video_id ORDER BY played_at_utc ASC) AS prev_played_at_utc
    FROM joined
)

SELECT
    event_id,
    video_id,
    video_url,
    product,
    ingestion_source,
    played_at_utc,
    played_at_local,
    played_date,
    hour_of_day,
    day_of_week,
    is_weekend,
    time_of_day_bucket,
    clean_song_title,
    raw_title,
    artist_name,
    channel_title,
    content_variant,
    primary_genre,
    genres_json,
    mood_tags_json,
    language_region,
    duration_seconds,
    CASE
        WHEN duration_seconds <= 0 THEN 210
        WHEN duration_seconds > 900 THEN 900
        ELSE duration_seconds
    END AS estimated_listen_seconds,
    view_count,
    music_confidence,
    classification_reason
FROM deduped_events
WHERE exact_rn = 1
  -- Khử trùng lặp xuyên nguồn (ví dụ cùng 1 lần xem được ghi nhận bởi cả Webhook và Takeout cách nhau < 120 giây)
  AND (
      prev_played_at_utc IS NULL
      OR EXTRACT(EPOCH FROM (played_at_utc - prev_played_at_utc)) >= 120
  )
