from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from bs4 import BeautifulSoup

from src.config import Settings, get_settings
from src.ingestion.state_manager import IngestionStateManager
from src.schemas.models import RawWatchEvent
from src.storage.lake import get_bronze_storage

WATCH_PREFIX_RE = re.compile(r"^(?:Watched|Đã xem)\s+", re.IGNORECASE)
ADS_MARKERS = {"from google ads", "từ google ads"}


def extract_video_id(url: str | None) -> str | None:
    """Extract 11-char YouTube videoId from standard, short, or music YouTube URLs."""
    if not url:
        return None
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    if "youtu.be" in host:
        vid = parsed.path.lstrip("/").split("/")[0]
        return vid if len(vid) >= 6 else None
    if "youtube.com" in host:
        qs = parse_qs(parsed.query)
        if "v" in qs and qs["v"]:
            return qs["v"][0]
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live"}:
            return parts[1]
    return None


def clean_takeout_raw_title(title: str) -> str:
    return WATCH_PREFIX_RE.sub("", title.strip()).strip()


def parse_takeout_json(file_path: Path) -> list[RawWatchEvent]:
    """Parse Google Takeout watch-history.json (supports Vietnamese & English exports)."""
    raw_items = json.loads(file_path.read_text(encoding="utf-8"))
    events: list[RawWatchEvent] = []

    for item in raw_items:
        # Skip Google Ads entries
        details = item.get("details", [])
        if any((d.get("name", "").strip().lower() in ADS_MARKERS) for d in details):
            continue

        title_url = item.get("titleUrl")
        video_id = extract_video_id(title_url)
        if not video_id:
            continue

        raw_title = clean_takeout_raw_title(item.get("title", ""))
        # Skip deleted/private videos where title became the URL itself or "a video that has been removed"
        if not raw_title or raw_title.startswith("http") or "video đã bị xóa" in raw_title.lower():
            continue

        subtitles = item.get("subtitles") or []
        channel_name = subtitles[0].get("name", "Unknown Channel") if subtitles else "Unknown Channel"
        channel_url = subtitles[0].get("url") if subtitles else None

        time_str = item.get("time")
        if not time_str:
            continue
        played_at = datetime.fromisoformat(time_str.replace("Z", "+00:00"))

        products = item.get("products") or ["YouTube"]
        product = "YouTube Music" if "YouTube Music" in products else "YouTube"

        events.append(
            RawWatchEvent(
                video_id=video_id,
                raw_title=raw_title,
                channel_name=channel_name,
                channel_url=channel_url,
                video_url=title_url,
                played_at=played_at,
                product=product,
                source="google_takeout_json",
            )
        )
    return events


def parse_takeout_html(file_path: Path) -> list[RawWatchEvent]:
    """Parse Google Takeout watch-history.html (default Takeout format if user didn't pick JSON)."""
    soup = BeautifulSoup(file_path.read_text(encoding="utf-8"), "html.parser")
    events: list[RawWatchEvent] = []

    for cell in soup.select("div.content-cell"):
        text_content = cell.get_text(" ", strip=True)
        if any(marker in text_content.lower() for marker in ADS_MARKERS):
            continue

        links = cell.find_all("a", href=True)
        if not links:
            continue

        video_link = links[0]
        video_url = video_link["href"]
        video_id = extract_video_id(video_url)
        if not video_id:
            continue

        raw_title = video_link.get_text(strip=True)
        if not raw_title or raw_title.startswith("http"):
            continue

        channel_name = links[1].get_text(strip=True) if len(links) > 1 else "Unknown Channel"
        channel_url = links[1]["href"] if len(links) > 1 else None

        # Extract trailing timestamp line from HTML cell
        lines = [ln.strip() for ln in cell.stripped_strings if ln.strip()]
        ts_text = lines[-1] if lines else ""
        played_at = _try_parse_html_timestamp(ts_text)
        if not played_at:
            continue

        events.append(
            RawWatchEvent(
                video_id=video_id,
                raw_title=raw_title,
                channel_name=channel_name,
                channel_url=channel_url,
                video_url=video_url,
                played_at=played_at,
                product="YouTube",
                source="google_takeout_html",
            )
        )
    return events


def _try_parse_html_timestamp(ts_text: str) -> datetime | None:
    cleaned = re.sub(r"\s+(?:ICT|GMT[+-]\d+|UTC)$", "", ts_text.strip())
    formats = [
        "%b %d, %Y, %I:%M:%S %p",
        "%d %b %Y, %H:%M:%S",
        "%H:%M:%S %d thg %m, %Y",
        "%Y-%m-%d %H:%M:%S",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def ingest_takeout_directory(
    settings: Settings | None = None, force: bool = False
) -> dict[str, int]:
    """Scan data/landing_takeout/ for .json / .html history exports and load into Bronze."""
    cfg = settings or get_settings()
    storage = get_bronze_storage(cfg)
    state_mgr = IngestionStateManager(cfg)

    files = sorted(
        list(cfg.landing_takeout_dir.glob("*.json"))
        + list(cfg.landing_takeout_dir.glob("*.html"))
    )

    total_parsed = 0
    total_added = 0
    processed_files = 0

    for file_path in files:
        if not force and state_mgr.is_file_processed(file_path):
            continue

        if file_path.suffix.lower() == ".json":
            events = parse_takeout_json(file_path)
        else:
            events = parse_takeout_html(file_path)

        if not events:
            continue

        records = [ev.model_dump(mode="json") for ev in events]
        partition_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        batch_name = f"takeout_{file_path.stem}_{datetime.now(timezone.utc).strftime('%H%M%S')}"

        storage.write_jsonl_partition("watch_events", partition_date, batch_name, records)
        _, added, _ = storage.upsert_parquet_table("watch_events", records, key_column="event_id")

        state_mgr.mark_file_processed(file_path, len(records))
        total_parsed += len(records)
        total_added += added
        processed_files += 1

    if total_parsed > 0:
        state_mgr.update_watermark(
            "google_takeout", datetime.now(timezone.utc).isoformat(), total_added
        )

    return {
        "files_processed": processed_files,
        "records_parsed": total_parsed,
        "new_records_added": total_added,
    }
