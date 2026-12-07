from __future__ import annotations

from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.config import get_settings
from src.ingestion.state_manager import IngestionStateManager
from src.schemas.models import RawWatchEvent
from src.storage.lake import get_bronze_storage

app = FastAPI(
    title="YouTube Web Activity Collector",
    description="Real-time webhook collector for regular youtube.com browser watch events",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://www.youtube.com", "https://m.youtube.com", "*"],
    allow_methods=["POST", "GET", "OPTIONS"],
    allow_headers=["*"],
)


class WebhookWatchPayload(BaseModel):
    video_id: str = Field(..., min_length=5, max_length=32)
    raw_title: str = Field(..., min_length=1)
    channel_name: str = Field(default="Unknown Channel")
    video_url: str
    played_at: datetime | None = None


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/events")
def receive_youtube_watch_event(payload: WebhookWatchPayload) -> dict[str, str | int]:
    """Ingest a live regular YouTube web watch event directly into Bronze."""
    cfg = get_settings()
    storage = get_bronze_storage(cfg)
    now_utc = datetime.now(timezone.utc)

    event = RawWatchEvent(
        video_id=payload.video_id,
        raw_title=payload.raw_title,
        channel_name=payload.channel_name,
        video_url=payload.video_url,
        played_at=payload.played_at or now_utc,
        product="YouTube",
        source="youtube_web_webhook",
    )
    record = event.model_dump(mode="json")
    partition_date = now_utc.strftime("%Y-%m-%d")
    batch_name = f"webhook_{now_utc.strftime('%H%M%S')}_{event.event_id[:8]}"

    storage.write_jsonl_partition("watch_events", partition_date, batch_name, [record])
    _, added, total = storage.upsert_parquet_table("watch_events", [record], key_column="event_id")
    IngestionStateManager(cfg).update_watermark("youtube_web_webhook", now_utc.isoformat(), added)

    return {"status": "ingested", "event_id": event.event_id, "added": added, "total_events": total}
