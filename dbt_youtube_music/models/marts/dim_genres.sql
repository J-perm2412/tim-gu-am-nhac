WITH music_videos AS (
    SELECT * FROM {{ ref('stg_video_metadata') }}
    WHERE is_music = TRUE
)

SELECT
    MD5(LOWER(TRIM(primary_genre))) AS genre_key,
    MIN(primary_genre) AS genre_name,
    COUNT(DISTINCT video_id) AS unique_songs_count
FROM music_videos
GROUP BY MD5(LOWER(TRIM(primary_genre)))
