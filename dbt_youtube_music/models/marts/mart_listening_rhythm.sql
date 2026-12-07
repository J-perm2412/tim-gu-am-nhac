SELECT
    day_of_week,
    CASE day_of_week
        WHEN 1 THEN 'Thứ 2'
        WHEN 2 THEN 'Thứ 3'
        WHEN 3 THEN 'Thứ 4'
        WHEN 4 THEN 'Thứ 5'
        WHEN 5 THEN 'Thứ 6'
        WHEN 6 THEN 'Thứ 7'
        WHEN 7 THEN 'Chủ nhật'
    END AS day_name_vi,
    is_weekend,
    hour_of_day,
    time_of_day_bucket,
    COUNT(*) AS play_count,
    ROUND(SUM(estimated_listen_minutes), 1) AS total_listen_minutes,
    MIN(primary_genre) AS sample_genre
FROM {{ ref('fct_plays') }}
GROUP BY day_of_week, is_weekend, hour_of_day, time_of_day_bucket
ORDER BY day_of_week, hour_of_day
