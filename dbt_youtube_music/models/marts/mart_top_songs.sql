SELECT
    f.song_key,
    s.video_id,
    CASE
        WHEN s.video_id LIKE 'v_%' THEN s.youtube_url
        ELSE COALESCE(MAX(f.video_url), s.youtube_url)
    END AS youtube_url,
    s.clean_song_title,
    s.artist_name,
    s.primary_genre,
    s.language_region,
    s.content_variant,
    s.popularity_tier,
    s.view_count,
    COUNT(*) AS play_count,
    ROUND(SUM(f.estimated_listen_minutes), 1) AS total_listen_minutes,
    COUNT(DISTINCT f.played_date) AS active_days_played,
    MIN(f.played_at_local) AS first_played_at,
    MAX(f.played_at_local) AS last_played_at
FROM {{ ref('fct_plays') }} f
INNER JOIN {{ ref('dim_songs') }} s
    ON f.song_key = s.song_key
GROUP BY
    f.song_key,
    s.video_id,
    s.youtube_url,
    s.clean_song_title,
    s.artist_name,
    s.primary_genre,
    s.language_region,
    s.content_variant,
    s.popularity_tier,
    s.view_count
ORDER BY play_count DESC, total_listen_minutes DESC
