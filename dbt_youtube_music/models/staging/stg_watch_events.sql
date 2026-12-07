WITH source AS (
    SELECT * FROM {{ source('raw', 'watch_events') }}
),

cleaned AS (
    SELECT
        CAST(event_id AS VARCHAR) AS event_id,
        CAST(video_id AS VARCHAR) AS video_id,
        TRIM(CAST(raw_title AS VARCHAR)) AS watched_raw_title,
        TRIM(CAST(channel_name AS VARCHAR)) AS watched_channel_name,
        CAST(video_url AS VARCHAR) AS video_url,
        CAST(product AS VARCHAR) AS product,
        CAST(source AS VARCHAR) AS ingestion_source,
        CAST(played_at AS TIMESTAMPTZ) AS played_at_utc,
        (CAST(played_at AS TIMESTAMPTZ) AT TIME ZONE 'UTC') + INTERVAL '7 hours' AS played_at_local
    FROM source
    WHERE video_id IS NOT NULL
      AND played_at IS NOT NULL
)

SELECT
    event_id,
    video_id,
    watched_raw_title,
    watched_channel_name,
    video_url,
    product,
    ingestion_source,
    played_at_utc,
    played_at_local,
    CAST(played_at_local AS DATE) AS played_date,
    CAST(EXTRACT(HOUR FROM played_at_local) AS INTEGER) AS hour_of_day,
    CAST(EXTRACT(ISODOW FROM played_at_local) AS INTEGER) AS day_of_week,
    CASE
        WHEN EXTRACT(ISODOW FROM played_at_local) IN (6, 7) THEN TRUE
        ELSE FALSE
    END AS is_weekend,
    CASE
        WHEN EXTRACT(HOUR FROM played_at_local) >= 23 OR EXTRACT(HOUR FROM played_at_local) < 5 THEN 'late_night'
        WHEN EXTRACT(HOUR FROM played_at_local) BETWEEN 5 AND 11 THEN 'morning'
        WHEN EXTRACT(HOUR FROM played_at_local) BETWEEN 12 AND 17 THEN 'afternoon'
        ELSE 'evening'
    END AS time_of_day_bucket
FROM cleaned
