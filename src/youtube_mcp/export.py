"""Save every search result as a CSV file that opens cleanly in Excel / Google Sheets."""

from __future__ import annotations

import csv
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import VideoResult

COLUMNS = [
    ("rank", "Rank"),
    ("outlier_score", "Outlier score"),
    ("performance", "Performance"),
    ("views", "Views"),
    ("views_per_day", "Views/day"),
    ("engagement_rate_pct", "Engagement %"),
    ("likes", "Likes"),
    ("comments", "Comments"),
    ("channel_subscribers", "Subscribers"),
    ("channel_median_views", "Channel median views"),
    ("views_per_subscriber", "Views/subscriber"),
    ("title", "Title"),
    ("channel_title", "Channel"),
    ("video_type", "Type"),
    ("duration_seconds", "Duration (sec)"),
    ("published_at", "Published"),
    ("days_since_published", "Days old"),
    ("url", "Video link"),
    ("channel_url", "Channel link"),
    ("tags", "Tags"),
]


def local_now() -> datetime:
    """Current time in $TZ (e.g. Europe/Berlin), so file names match the user's clock
    even inside a UTC container. Falls back to the machine's local time."""
    tz = os.environ.get("TZ")
    if tz:
        try:
            return datetime.now(ZoneInfo(tz))
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return datetime.now()


def results_dir() -> Path:
    return Path(os.environ.get("RESULTS_DIR", "results"))


def _slug(text: str, limit: int = 50) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", text.lower()).strip("-")
    return slug[:limit].rstrip("-") or "search"


def save_csv(
    tool: str,
    label: str,
    videos: list[VideoResult],
    *,
    meta: dict[str, object] | None = None,
    now: datetime | None = None,
) -> str:
    """Write the videos to results/<date>_<time>_<tool>_<label>.csv and return the
    path relative to the project folder (what the user sees on their laptop)."""
    now = now or local_now()
    folder = results_dir()
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{now:%Y-%m-%d_%H-%M-%S}_{tool}_{_slug(label)}.csv"
    path = folder / name

    meta_cols = list((meta or {}).items())
    # utf-8-sig adds a BOM so Excel shows Urdu/Hindi titles and emojis correctly.
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow([header for _, header in COLUMNS] + [k for k, _ in meta_cols])
        for rank, video in enumerate(videos, start=1):
            row = video.model_dump()
            row["rank"] = rank
            row["tags"] = ", ".join(video.tags)
            values = ["" if row.get(key) is None else row[key] for key, _ in COLUMNS]
            writer.writerow(values + ["" if v is None else v for _, v in meta_cols])

    return f"results/{name}"
