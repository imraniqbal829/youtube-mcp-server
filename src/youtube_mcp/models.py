"""Result shapes returned to Claude by the MCP tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

VideoType = Literal["short", "long"]


class VideoResult(BaseModel):
    video_id: str
    title: str
    url: str
    channel_id: str
    channel_title: str
    channel_url: str
    channel_subscribers: int | None = Field(
        None, description="None when the channel hides its subscriber count"
    )
    published_at: str
    days_since_published: float
    duration_seconds: int
    video_type: VideoType
    views: int
    likes: int | None = None
    comments: int | None = None
    views_per_day: float
    engagement_rate_pct: float | None = Field(
        None, description="(likes + comments) / views * 100"
    )
    views_per_subscriber: float | None = None
    channel_median_views: float | None = Field(
        None,
        description="Median views of the channel's recent uploads of the same type "
        "(shorts vs long), used as the baseline for outlier_score",
    )
    outlier_score: float | None = Field(
        None, description="views / channel_median_views. 3+ = outlier, 10+ = viral"
    )
    performance: str
    tags: list[str] = Field(default_factory=list)
    thumbnail_url: str | None = None
    description: str | None = None


class ResearchResponse(BaseModel):
    keywords: str
    region: str | None
    language: str | None
    published_after: str
    video_type: str
    candidates_checked: int
    returned: int
    quota_units_used: int
    cache_hits: int
    notes: list[str] = Field(default_factory=list)
    csv_file: str | None = Field(None, description="Results saved as CSV in the project folder")
    videos: list[VideoResult]


class VideoListResponse(BaseModel):
    quota_units_used: int
    cache_hits: int
    notes: list[str] = Field(default_factory=list)
    csv_file: str | None = Field(None, description="Results saved as CSV in the project folder")
    videos: list[VideoResult]


class ChannelStats(BaseModel):
    channel_id: str
    title: str
    handle: str | None
    url: str
    country: str | None
    subscribers: int | None
    total_views: int
    video_count: int
    recent_uploads_analyzed: int
    median_views_recent_long: float | None
    median_views_recent_shorts: float | None
    median_views_recent_all: float | None
    quota_units_used: int
    cache_hits: int
