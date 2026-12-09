SELECT
    song_key,
    video_id,
    youtube_url,
    clean_song_title,
    artist_name,
    primary_genre,
    language_region,
    content_variant,
    popularity_tier,
    view_count,
    play_count,
    total_listen_minutes,
    active_days_played,
    first_played_at,
    last_played_at
FROM {{ ref('mart_top_songs') }}
ORDER BY play_count ASC, total_listen_minutes ASC, last_played_at ASC
