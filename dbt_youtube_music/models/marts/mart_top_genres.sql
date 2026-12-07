WITH totals AS (
    SELECT COUNT(*) AS grand_total_plays
    FROM {{ ref('fct_plays') }}
)

SELECT
    f.primary_genre_key AS genre_key,
    f.primary_genre AS genre_name,
    COUNT(*) AS play_count,
    COUNT(DISTINCT f.song_key) AS unique_songs,
    COUNT(DISTINCT f.artist_key) AS unique_artists,
    ROUND(SUM(f.estimated_listen_minutes), 1) AS total_listen_minutes,
    ROUND(100.0 * COUNT(*) / NULLIF(MAX(t.grand_total_plays), 0), 2) AS play_share_pct
FROM {{ ref('fct_plays') }} f
CROSS JOIN totals t
GROUP BY f.primary_genre_key, f.primary_genre
ORDER BY play_count DESC
