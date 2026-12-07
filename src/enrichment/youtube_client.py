from __future__ import annotations

import re
from typing import Any
import httpx

YOUTUBE_CATEGORIES = {
    "1": "Film & Animation",
    "2": "Autos & Vehicles",
    "10": "Music",
    "15": "Pets & Animals",
    "17": "Sports",
    "19": "Travel & Events",
    "20": "Gaming",
    "22": "People & Blogs",
    "23": "Comedy",
    "24": "Entertainment",
    "25": "News & Politics",
    "26": "Howto & Style",
    "27": "Education",
    "28": "Science & Technology",
    "29": "Nonprofits & Activism",
}

ISO_DURATION_RE = re.compile(
    r"^PT(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?$"
)


def parse_iso8601_duration(duration_str: str | None) -> int:
    if not duration_str:
        return 0
    match = ISO_DURATION_RE.match(duration_str.strip())
    if not match:
        return 0
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return hours * 3600 + minutes * 60 + seconds


def extract_wiki_topic_labels(topic_urls: list[str] | None) -> list[str]:
    if not topic_urls:
        return []
    labels: list[str] = []
    for url in topic_urls:
        slug = url.rstrip("/").split("/")[-1].replace("_", " ").strip()
        if slug and slug not in labels:
            labels.append(slug)
    return labels


def fetch_youtube_videos_batch(
    video_ids: list[str],
    api_key: str,
    timeout: float = 15.0,
) -> dict[str, dict[str, Any]]:
    """Fetch video metadata in batches of 50 IDs from YouTube Data API v3."""
    if not api_key or not video_ids:
        return {}

    results: dict[str, dict[str, Any]] = {}
    endpoint = "https://www.googleapis.com/youtube/v3/videos"

    with httpx.Client(timeout=timeout) as client:
        for idx in range(0, len(video_ids), 50):
            chunk = video_ids[idx : idx + 50]
            params = {
                "part": "snippet,contentDetails,statistics,topicDetails",
                "id": ",".join(chunk),
                "key": api_key,
            }
            resp = client.get(endpoint, params=params)
            resp.raise_for_status()
            payload = resp.json()

            for item in payload.get("items", []):
                vid = item.get("id")
                if not vid:
                    continue
                snippet = item.get("snippet", {})
                content = item.get("contentDetails", {})
                stats = item.get("statistics", {})
                topics = item.get("topicDetails", {})
                cat_id = str(snippet.get("categoryId", "0"))

                results[vid] = {
                    "video_id": vid,
                    "raw_title": snippet.get("title", ""),
                    "channel_id": snippet.get("channelId"),
                    "channel_title": snippet.get("channelTitle", "Unknown Channel"),
                    "category_id": cat_id,
                    "category_name": YOUTUBE_CATEGORIES.get(cat_id, "Unknown"),
                    "published_at": snippet.get("publishedAt"),
                    "youtube_tags": (snippet.get("tags") or [])[:15],
                    "duration_seconds": parse_iso8601_duration(content.get("duration")),
                    "view_count": int(stats.get("viewCount", 0) or 0),
                    "like_count": int(stats.get("likeCount", 0) or 0),
                    "youtube_topics": extract_wiki_topic_labels(topics.get("topicCategories")),
                }
    return results
