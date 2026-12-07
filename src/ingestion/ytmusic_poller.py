from __future__ import annotations

from datetime import datetime, timezone
from ytmusicapi import YTMusic

from src.config import Settings, get_settings
from src.ingestion.state_manager import IngestionStateManager
from src.schemas.models import RawWatchEvent
from src.storage.lake import get_bronze_storage


def poll_ytmusic_account_history(settings: Settings | None = None) -> dict[str, int]:
    """Incremental sync using ytmusicapi.

    Note: Google unifies music watch history across regular YouTube (web/app) and YouTube Music
    for videos classified as Music on the same Google Account.
    """
    cfg = settings or get_settings()
    if not cfg.ytmusic_auth_path.exists():
        return {"fetched": 0, "new_records_added": 0, "skipped_no_auth": 1}

    yt = YTMusic(str(cfg.ytmusic_auth_path))
    raw_history = yt.get_history()
    now_utc = datetime.now(timezone.utc)

    events: list[RawWatchEvent] = []
    for item in raw_history:
        video_id = item.get("videoId")
        title = item.get("title")
        if not video_id or not title:
            continue

        artists = item.get("artists") or []
        channel_name = artists[0].get("name", "Unknown Artist") if artists else "Unknown Artist"
        feedback_token = item.get("feedbackToken")
        played_bucket = item.get("played", "Today")
        record_key = feedback_token or f"{video_id}|{played_bucket}"

        events.append(
            RawWatchEvent(
                video_id=video_id,
                raw_title=title,
                channel_name=channel_name,
                video_url=f"https://www.youtube.com/watch?v={video_id}",
                played_at=now_utc,
                product="YouTube",
                source="ytmusic_poller",
                source_record_key=record_key,
            )
        )

    if not events:
        return {"fetched": 0, "new_records_added": 0, "skipped_no_auth": 0}

    records = [ev.model_dump(mode="json") for ev in events]
    storage = get_bronze_storage(cfg)
    partition_date = now_utc.strftime("%Y-%m-%d")
    batch_name = f"ytmusic_poll_{now_utc.strftime('%H%M%S')}"

    storage.write_jsonl_partition("watch_events", partition_date, batch_name, records)
    _, added, _ = storage.upsert_parquet_table("watch_events", records, key_column="event_id")

    IngestionStateManager(cfg).update_watermark(
        "ytmusic_poller", now_utc.isoformat(), added
    )
    return {"fetched": len(records), "new_records_added": added, "skipped_no_auth": 0}
