"""Orchestration: turn raw YouTube API items into ranked, scored results."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Literal

from .models import ChannelStats, ResearchResponse, VideoListResponse, VideoResult
from .outlier import (
    BASELINE_MIN_AGE_DAYS,
    ChannelBaseline,
    classify,
    median,
    outlier_score,
    parse_duration,
    performance_label,
)
from .youtube_client import YouTubeClient

VideoTypeFilter = Literal["all", "shorts", "long"]
SearchOrder = Literal["viewCount", "relevance", "date"]

RECENT_UPLOADS_FOR_BASELINE = 20
MAX_TAGS = 10
DESCRIPTION_CHARS = 600

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_VIDEO_URL_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})")
_CHANNEL_ID_RE = re.compile(r"(UC[A-Za-z0-9_-]{22})")
_HANDLE_RE = re.compile(r"@([A-Za-z0-9._-]{3,30})")


# ---------------------------------------------------------------- helpers


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _age_days(published_at: str, now: datetime) -> float:
    return max((now - _parse_time(published_at)).total_seconds() / 86400, 0.0)


def published_after_iso(days: int, now: datetime | None = None) -> str:
    """Start of the UTC day `days` ago. Rounded to the day so the search cache
    gets hits for the same question asked later the same day."""
    now = now or datetime.now(UTC)
    start = (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    return start.strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_region(region: str | None) -> str | None:
    if not region or region.strip().lower() in {"", "any", "all", "global", "worldwide"}:
        return None
    code = region.strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", code):
        raise ValueError(f"region must be a 2-letter country code like PK or US, got {region!r}")
    return code


def normalize_language(language: str | None) -> str | None:
    if not language or language.strip().lower() in {"", "any", "all"}:
        return None
    code = language.strip().lower()
    if not re.fullmatch(r"[a-z]{2}(-[a-z]{2,4})?", code):
        raise ValueError(f"language must be an ISO code like ur, en or hi, got {language!r}")
    return code


def extract_video_id(value: str) -> str | None:
    value = value.strip()
    if _VIDEO_ID_RE.fullmatch(value):
        return value
    match = _VIDEO_URL_RE.search(value)
    return match.group(1) if match else None


def _matches_type(video_type: str, wanted: VideoTypeFilter) -> bool:
    return wanted == "all" or (wanted == "shorts") == (video_type == "short")


def _thumbnail(snippet: dict) -> str | None:
    thumbs = snippet.get("thumbnails", {})
    for size in ("maxres", "high", "medium", "default"):
        if size in thumbs:
            return thumbs[size].get("url")
    return None


def _video_url(video_id: str, video_type: str) -> str:
    if video_type == "short":
        return f"https://www.youtube.com/shorts/{video_id}"
    return f"https://www.youtube.com/watch?v={video_id}"


# ---------------------------------------------------------------- scoring


async def _baselines(
    client: YouTubeClient, channels: dict[str, dict], exclude_ids: set[str], now: datetime
) -> dict[str, ChannelBaseline]:
    uploads = {
        cid: ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
        for cid, ch in channels.items()
    }
    uploads = {cid: pid for cid, pid in uploads.items() if pid}
    recent = await client.recent_uploads_for_channels(uploads, RECENT_UPLOADS_FOR_BASELINE)
    all_ids = [vid for ids in recent.values() for vid in ids if vid not in exclude_ids]
    items = {v["id"]: v for v in await client.videos(all_ids)}

    baselines: dict[str, ChannelBaseline] = {}
    for cid, ids in recent.items():
        base = ChannelBaseline()
        for vid in ids:
            item = items.get(vid)
            if not item:
                continue
            snippet = item.get("snippet", {})
            if _age_days(snippet.get("publishedAt", now.isoformat()), now) < BASELINE_MIN_AGE_DAYS:
                continue
            views = _int(item.get("statistics", {}).get("viewCount"))
            if views is None:
                continue
            base.add(views, classify(parse_duration(item.get("contentDetails", {}).get("duration"))))
        baselines[cid] = base
    return baselines


async def build_results(
    client: YouTubeClient,
    items: list[dict],
    *,
    with_baseline: bool,
    include_description: bool = False,
    now: datetime | None = None,
) -> list[VideoResult]:
    now = now or datetime.now(UTC)
    channels = await client.channels(i.get("snippet", {}).get("channelId", "") for i in items)
    baselines = (
        await _baselines(client, channels, {i["id"] for i in items}, now) if with_baseline else {}
    )

    results: list[VideoResult] = []
    for item in items:
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        channel_id = snippet.get("channelId", "")
        channel = channels.get(channel_id, {})
        ch_stats = channel.get("statistics", {})

        duration = parse_duration(item.get("contentDetails", {}).get("duration"))
        vtype = classify(duration)
        views = _int(stats.get("viewCount")) or 0
        likes = _int(stats.get("likeCount"))
        comments = _int(stats.get("commentCount"))
        subs = None if ch_stats.get("hiddenSubscriberCount") else _int(ch_stats.get("subscriberCount"))
        age = _age_days(snippet.get("publishedAt", now.isoformat()), now)

        base = baselines.get(channel_id)
        base_median = base.median_for(vtype) if base else None
        score = outlier_score(views, base_median)

        engagement = None
        if views > 0 and (likes is not None or comments is not None):
            engagement = round(((likes or 0) + (comments or 0)) / views * 100, 2)

        description = None
        if include_description:
            description = (snippet.get("description") or "")[:DESCRIPTION_CHARS] or None

        results.append(
            VideoResult(
                video_id=item["id"],
                title=snippet.get("title", ""),
                url=_video_url(item["id"], vtype),
                channel_id=channel_id,
                channel_title=snippet.get("channelTitle", ""),
                channel_url=f"https://www.youtube.com/channel/{channel_id}",
                channel_subscribers=subs,
                published_at=snippet.get("publishedAt", ""),
                days_since_published=round(age, 1),
                duration_seconds=duration,
                video_type=vtype,
                views=views,
                likes=likes,
                comments=comments,
                views_per_day=round(views / max(age, 1.0), 1),
                engagement_rate_pct=engagement,
                views_per_subscriber=round(views / subs, 2) if subs else None,
                channel_median_views=base_median,
                outlier_score=score,
                performance=performance_label(score) if with_baseline else "not scored",
                tags=(snippet.get("tags") or [])[:MAX_TAGS],
                thumbnail_url=_thumbnail(snippet),
                description=description,
            )
        )
    return results


# ---------------------------------------------------------------- tool logic


async def _search_candidates(
    client: YouTubeClient,
    keywords: str,
    region: str | None,
    language: str | None,
    days: int,
    video_type: VideoTypeFilter,
    order: SearchOrder,
) -> tuple[list[dict], str]:
    after = published_after_iso(days)
    ids = await client.search_video_ids(
        keywords,
        region=region,
        language=language,
        published_after=after,
        max_results=50,
        order=order,
        # 'short' = under 4 minutes; narrows the search before our 3-minute check.
        video_duration="short" if video_type == "shorts" else None,
    )
    return await client.videos(ids), after


def _audience_note(region: str | None) -> list[str]:
    if not region:
        return []
    return [
        f"region={region} means videos that are viewable/relevant in {region}; YouTube's API "
        "cannot filter by where the viewers actually are. Adding local words to the keywords "
        "(e.g. 'Pakistan', city names, Urdu terms) gives a much better audience match."
    ]


async def find_trending(
    client: YouTubeClient,
    *,
    keywords: str,
    region: str | None,
    language: str | None,
    days: int,
    video_type: VideoTypeFilter,
    max_results: int,
    order: SearchOrder,
) -> ResearchResponse:
    region, language = normalize_region(region), normalize_language(language)
    items, after = await _search_candidates(client, keywords, region, language, days, video_type, order)
    results = await build_results(client, items, with_baseline=False)
    filtered = [r for r in results if _matches_type(r.video_type, video_type)]
    filtered.sort(key=lambda r: r.views, reverse=True)
    top = filtered[:max_results]
    return ResearchResponse(
        keywords=keywords,
        region=region,
        language=language,
        published_after=after,
        video_type=video_type,
        candidates_checked=len(results),
        returned=len(top),
        quota_units_used=client.quota_used,
        cache_hits=client.cache_hits,
        notes=_audience_note(region),
        videos=top,
    )


async def find_outliers(
    client: YouTubeClient,
    *,
    keywords: str,
    region: str | None,
    language: str | None,
    days: int,
    video_type: VideoTypeFilter,
    max_results: int,
    min_outlier_score: float,
    order: SearchOrder,
) -> ResearchResponse:
    region, language = normalize_region(region), normalize_language(language)
    items, after = await _search_candidates(client, keywords, region, language, days, video_type, order)
    results = await build_results(client, items, with_baseline=True)
    typed = [r for r in results if _matches_type(r.video_type, video_type)]
    scored = [r for r in typed if r.outlier_score is not None]
    outliers = sorted(
        (r for r in scored if r.outlier_score >= min_outlier_score),
        key=lambda r: r.outlier_score,
        reverse=True,
    )[:max_results]

    notes = _audience_note(region)
    notes.append(
        f"{len(typed)} candidate videos checked, {len(scored)} had enough channel history to "
        f"score, {len(outliers)} reached outlier_score >= {min_outlier_score}."
    )
    if not outliers and scored:
        best = max(r.outlier_score for r in scored)
        notes.append(f"Highest score found was {best}. Try a lower min_outlier_score, more days, or broader keywords.")

    return ResearchResponse(
        keywords=keywords,
        region=region,
        language=language,
        published_after=after,
        video_type=video_type,
        candidates_checked=len(typed),
        returned=len(outliers),
        quota_units_used=client.quota_used,
        cache_hits=client.cache_hits,
        notes=notes,
        videos=outliers,
    )


async def region_trending(
    client: YouTubeClient,
    *,
    region: str,
    category_id: str | None,
    max_results: int,
    with_outlier_score: bool,
) -> VideoListResponse:
    code = normalize_region(region)
    if not code:
        raise ValueError("region is required for the trending chart, e.g. PK or US")
    items = await client.most_popular(region=code, category_id=category_id, max_results=max_results)
    results = await build_results(client, items, with_baseline=with_outlier_score)
    notes = []
    if not results:
        notes.append(
            "YouTube returned no chart for this region/category. Some categories have no chart in some "
            "countries; try without category_id, or use find_trending_videos with keywords instead."
        )
    return VideoListResponse(
        quota_units_used=client.quota_used, cache_hits=client.cache_hits, notes=notes, videos=results
    )


async def video_details(client: YouTubeClient, videos: list[str]) -> VideoListResponse:
    ids, bad = [], []
    for v in videos:
        vid = extract_video_id(v)
        (ids.append(vid) if vid else bad.append(v))
    items = await client.videos(ids)
    results = await build_results(client, items, with_baseline=True, include_description=True)
    notes = [f"Not a recognizable video URL or ID: {b}" for b in bad]
    missing = set(ids) - {r.video_id for r in results}
    notes += [f"Video not found or private: {m}" for m in sorted(missing)]
    return VideoListResponse(
        quota_units_used=client.quota_used, cache_hits=client.cache_hits, notes=notes, videos=results
    )


async def channel_stats(client: YouTubeClient, channel: str) -> ChannelStats:
    channel = channel.strip()
    item = None
    if m := _CHANNEL_ID_RE.search(channel):
        item = (await client.channels([m.group(1)])).get(m.group(1))
    elif m := _HANDLE_RE.search(channel):
        item = await client.channel_by_handle(m.group(1))
    elif re.fullmatch(r"[A-Za-z0-9._-]{3,30}", channel):
        item = await client.channel_by_handle(channel)
    else:
        raise ValueError(
            "Give the channel as an @handle, a channel URL, or a channel ID starting with UC."
        )
    if not item:
        raise ValueError(f"Channel not found: {channel}")

    now = datetime.now(UTC)
    baseline = (await _baselines(client, {item["id"]: item}, set(), now)).get(item["id"], ChannelBaseline())
    snippet, stats = item.get("snippet", {}), item.get("statistics", {})
    handle = snippet.get("customUrl")
    return ChannelStats(
        channel_id=item["id"],
        title=snippet.get("title", ""),
        handle=handle,
        url=f"https://www.youtube.com/{handle}" if handle else f"https://www.youtube.com/channel/{item['id']}",
        country=snippet.get("country"),
        subscribers=None if stats.get("hiddenSubscriberCount") else _int(stats.get("subscriberCount")),
        total_views=_int(stats.get("viewCount")) or 0,
        video_count=_int(stats.get("videoCount")) or 0,
        recent_uploads_analyzed=len(baseline.all_views),
        median_views_recent_long=median(baseline.long_views),
        median_views_recent_shorts=median(baseline.short_views),
        median_views_recent_all=median(baseline.all_views),
        quota_units_used=client.quota_used,
        cache_hits=client.cache_hits,
    )
