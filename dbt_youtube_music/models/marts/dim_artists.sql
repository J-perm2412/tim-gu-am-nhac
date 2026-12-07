WITH music_videos AS (
    SELECT * FROM {{ ref('stg_video_metadata') }}
    WHERE is_music = TRUE
),

artist_agg AS (
    SELECT
        MD5(LOWER(TRIM(artist_name))) AS artist_key,
        MIN(artist_name) AS artist_name,
        COUNT(DISTINCT video_id) AS catalog_songs_watched,
        MIN(language_region) AS primary_language_region,
        AVG(view_count) AS avg_video_views
    FROM music_videos
    GROUP BY MD5(LOWER(TRIM(artist_name)))
)

SELECT
    artist_key,
    artist_name,
    catalog_songs_watched,
    primary_language_region,
    CAST(avg_video_views AS BIGINT) AS avg_video_views
FROM artist_agg
