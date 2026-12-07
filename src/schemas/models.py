from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, computed_field


IngestionSource = Literal[
    "google_takeout_json",
    "google_takeout_html",
    "youtube_web_webhook",
    "ytmusic_poller",
    "demo_seed",
]


class RawWatchEvent(BaseModel):
    """Data contract for a single YouTube watch/listen activity record in Bronze."""

    video_id: str = Field(..., min_length=5, max_length=32)
    raw_title: str = Field(..., min_length=1)
    channel_name: str = Field(default="Unknown Channel")
    channel_url: str | None = None
    video_url: str
    played_at: datetime
    product: str = Field(default="YouTube")  # "YouTube" (web/app) or "YouTube Music"
    source: IngestionSource
    source_record_key: str | None = None
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @computed_field  # type: ignore[prop-decorator]
    @property
    def event_id(self) -> str:
        """Deterministic ID ensuring idempotent reloads across Takeout / Webhook / Poller."""
        ts_utc = self.played_at.astimezone(timezone.utc)
        # Minute-level bucket + unique token prevents duplicate events on re-ingestion
        unique_seed = self.source_record_key or ts_utc.strftime("%Y-%m-%dT%H:%M:%S")
        raw_key = f"{self.video_id}|{unique_seed}"
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:24]


class EnrichedSongMetadata(BaseModel):
    """Enriched metadata & music classification for a unique YouTube video_id."""

    video_id: str
    raw_title: str
    channel_title: str = "Unknown Channel"
    channel_id: str | None = None

    # Parsed Music Entities
    clean_song_title: str
    artist_name: str
    featured_artists: list[str] = Field(default_factory=list)
    content_variant: str = "original"  # original, cover, live, remix, lofi_mix, ost

    # YouTube Metadata
    category_id: str = "0"
    category_name: str = "Unknown"
    duration_seconds: int = 0
    view_count: int = 0
    like_count: int = 0
    published_at: str | None = None
    youtube_topics: list[str] = Field(default_factory=list)
    youtube_tags: list[str] = Field(default_factory=list)

    # Music Filtering (Crucial for regular YouTube web/app users)
    is_music: bool = False
    music_confidence: float = 0.0
    classification_reason: str = ""

    # Genre & Mood Enrichment
    primary_genre: str = "Unknown"
    genres: list[str] = Field(default_factory=list)
    mood_tags: list[str] = Field(default_factory=list)
    language_region: str = "Unknown"  # V-Pop / Vietnamese, K-Pop, US-UK, J-Pop, C-Pop, Instrumental...

    enrichment_source: str = "heuristic"  # youtube_api+lastfm, youtube_api, heuristic, demo
    enriched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PersonaProfileResult(BaseModel):
    """Combined Rule-based & LLM Music Persona analysis output."""

    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    archetype_code: str
    archetype_title: str
    archetype_tagline: str
    traits: list[str]
    metrics_summary: dict[str, float | int | str]
    rule_based_narrative: str
    llm_narrative: str | None = None
    llm_model_used: str | None = None
