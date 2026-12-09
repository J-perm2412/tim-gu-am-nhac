WITH music_videos AS (
    SELECT * FROM {{ ref('stg_video_metadata') }}
    WHERE is_music = TRUE
)

SELECT
    video_id AS song_key,
    video_id,
    CASE
        WHEN video_id LIKE 'v_%' THEN
            'https://www.youtube.com/results?search_query=' ||
            REPLACE(
                REPLACE(
                    REPLACE(
                        REPLACE(
                            REPLACE(
                                REPLACE(clean_song_title || ' ' || artist_name, '%', '%25'),
                                '&', '%26'
                            ),
                            '#', '%23'
                        ),
                        '(', '%28'
                    ),
                    ')', '%29'
                ),
                ' ', '+'
            )
        ELSE
            'https://www.youtube.com/watch?v=' || video_id
    END AS youtube_url,
    clean_song_title,
    raw_title,
    MD5(LOWER(TRIM(artist_name))) AS artist_key,
    artist_name,
    channel_title,
    MD5(LOWER(TRIM(primary_genre))) AS primary_genre_key,
    primary_genre,
    genres_json,
    mood_tags_json,
    language_region,
    content_variant,
    duration_seconds,
    view_count,
    CASE
        WHEN view_count <= 0 THEN 'unknown'
        WHEN view_count < 5000000 THEN 'indie_niche'
        WHEN view_count < 50000000 THEN 'popular'
        ELSE 'mainstream_megahit'
    END AS popularity_tier,
    music_confidence,
    classification_reason,
    enrichment_source
FROM music_videos
