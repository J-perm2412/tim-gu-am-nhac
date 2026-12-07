WITH source AS (
    SELECT * FROM {{ source('raw', 'video_metadata') }}
)

SELECT
    CAST(video_id AS VARCHAR) AS video_id,
    TRIM(CAST(raw_title AS VARCHAR)) AS raw_title,
    TRIM(CAST(channel_title AS VARCHAR)) AS channel_title,
    TRIM(CAST(clean_song_title AS VARCHAR)) AS clean_song_title,
    COALESCE(NULLIF(TRIM(CAST(artist_name AS VARCHAR)), ''), 'Unknown Artist') AS artist_name,
    CAST(content_variant AS VARCHAR) AS content_variant,
    CAST(category_id AS VARCHAR) AS category_id,
    CAST(category_name AS VARCHAR) AS category_name,
    COALESCE(CAST(duration_seconds AS INTEGER), 0) AS duration_seconds,
    COALESCE(CAST(view_count AS BIGINT), 0) AS view_count,
    COALESCE(CAST(like_count AS BIGINT), 0) AS like_count,
    CAST(is_music AS BOOLEAN) AS is_music,
    COALESCE(CAST(music_confidence AS DOUBLE), 0.0) AS music_confidence,
    CAST(classification_reason AS VARCHAR) AS classification_reason,
    COALESCE(NULLIF(TRIM(CAST(primary_genre AS VARCHAR)), ''), 'Unknown') AS primary_genre,
    CAST(genres_json AS VARCHAR) AS genres_json,
    CAST(mood_tags_json AS VARCHAR) AS mood_tags_json,
    COALESCE(NULLIF(TRIM(CAST(language_region AS VARCHAR)), ''), 'Unknown') AS language_region,
    CAST(enrichment_source AS VARCHAR) AS enrichment_source
FROM source
WHERE video_id IS NOT NULL
