"""Pure functions for durations, channel baselines and outlier scoring."""

from __future__ import annotations

import re
import statistics
from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import VideoType

# YouTube Shorts can be up to 3 minutes long (since Oct 2024). The API has no
# "is short" flag, so duration is the best available heuristic.
SHORTS_MAX_SECONDS = 180

# A baseline needs at least this many recent uploads to be trusted.
MIN_BASELINE_SAMPLES = 3

# Uploads younger than this are left out of the baseline: they have not had
# time to collect views and would drag the median down.
BASELINE_MIN_AGE_DAYS = 3.0

_DURATION_RE = re.compile(
    r"^P(?:(?P<d>\d+)D)?(?:T(?:(?P<h>\d+)H)?(?:(?P<m>\d+)M)?(?:(?P<s>\d+)S)?)?$"
)


def parse_duration(iso: str | None) -> int:
    """Convert an ISO-8601 duration such as 'PT1H2M3S' to seconds (0 if unknown)."""
    if not iso:
        return 0
    match = _DURATION_RE.match(iso)
    if not match:
        return 0
    parts = {k: int(v) if v else 0 for k, v in match.groupdict().items()}
    return parts["d"] * 86400 + parts["h"] * 3600 + parts["m"] * 60 + parts["s"]


def classify(duration_seconds: int) -> VideoType:
    """0 < duration <= 3 min counts as a Short; everything else (incl. live, 0s) as long."""
    if 0 < duration_seconds <= SHORTS_MAX_SECONDS:
        return "short"
    return "long"


def median(values: Iterable[float]) -> float | None:
    vals = list(values)
    return float(statistics.median(vals)) if vals else None


@dataclass
class ChannelBaseline:
    """Recent upload view counts for one channel, split by video type."""

    short_views: list[int] = field(default_factory=list)
    long_views: list[int] = field(default_factory=list)

    @property
    def all_views(self) -> list[int]:
        return self.short_views + self.long_views

    def add(self, views: int, video_type: VideoType) -> None:
        (self.short_views if video_type == "short" else self.long_views).append(views)

    def median_for(self, video_type: VideoType) -> float | None:
        """Prefer the same-type median (Shorts and long videos get very different
        views); fall back to all uploads; None if there is too little history."""
        same = self.short_views if video_type == "short" else self.long_views
        if len(same) >= MIN_BASELINE_SAMPLES:
            return median(same)
        if len(self.all_views) >= MIN_BASELINE_SAMPLES:
            return median(self.all_views)
        return None


def outlier_score(views: int, baseline_median: float | None) -> float | None:
    if not baseline_median or baseline_median <= 0:
        return None
    return round(views / baseline_median, 1)


def performance_label(score: float | None) -> str:
    if score is None:
        return "unknown (not enough channel history)"
    if score >= 10:
        return "viral outlier (10x+)"
    if score >= 3:
        return "outlier (3x+)"
    if score >= 1.5:
        return "above channel average"
    return "normal for this channel"
