"""FastMCP server exposing YouTube niche-research tools to Claude."""

from __future__ import annotations

import argparse
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import httpx
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import research
from .cache import FileCache
from .export import save_csv
from .models import ChannelStats, ResearchResponse, VideoListResponse
from .youtube_client import YouTubeAPIError, YouTubeClient

INSTRUCTIONS = """\
Research tools for YouTube creators: find what is trending and which videos are
outliers (performing far above their own channel's normal) in a niche, for a
chosen country/audience and language.

Typical flow: find_outlier_videos for the niche keywords + region, then
get_video_details or get_channel_stats on the interesting results. Present
results as a table (title, channel, subscribers, views, outlier score,
views/day, engagement, link) and then explain the patterns: topics, title
hooks, formats (Shorts vs long), and what the user could make next.

Every search is also saved as a CSV file (csv_file in the response, inside the
project's results/ folder). Tell the user the file name so they can open it
in Excel or Google Sheets.

Quota: the YouTube API allows ~10,000 units/day. A keyword search costs ~100
units; every response reports quota_units_used. Repeat questions are cached.
"""

mcp = FastMCP(name="youtube-research", instructions=INSTRUCTIONS)


def _cache() -> FileCache:
    enabled = os.environ.get("CACHE_ENABLED", "true").lower() not in {"0", "false", "no"}
    return FileCache(os.environ.get("CACHE_DIR", ".cache"), enabled=enabled)


@asynccontextmanager
async def _youtube() -> AsyncIterator[YouTubeClient]:
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key or key.startswith("paste-"):
        raise ToolError(
            "YOUTUBE_API_KEY is not set. Put the key in the .env file next to "
            "docker-compose.yml and restart with: docker compose up -d"
        )
    async with httpx.AsyncClient(timeout=20) as http:
        try:
            yield YouTubeClient(key, http, _cache())
        except YouTubeAPIError as exc:
            raise ToolError(str(exc)) from None
        except ValueError as exc:
            raise ToolError(str(exc)) from None


R = ResearchResponse | VideoListResponse


def _with_csv(resp: R, tool: str, label: str, meta: dict[str, object] | None = None) -> R:
    """Save the result as CSV; a failed save is reported in notes, never fails the tool."""
    if os.environ.get("CSV_EXPORT", "true").lower() in {"0", "false", "no"}:
        return resp
    try:
        resp.csv_file = save_csv(tool, label, resp.videos, meta=meta)
    except OSError as exc:
        resp.notes.append(f"Could not save CSV file: {exc.strerror or type(exc).__name__}")
    return resp


def _search_meta(resp: ResearchResponse) -> dict[str, object]:
    return {
        "Keywords": resp.keywords,
        "Region": resp.region,
        "Language": resp.language,
        "Published after": resp.published_after,
    }


# ----------------------------------------------------------------- shared params

Keywords = Annotated[
    str,
    Field(
        description="Search keywords, e.g. 'HR interview tips Pakistan' or 'recruiter salary negotiation'. "
        "Adding the country or local-language words helps target that audience."
    ),
]
Region = Annotated[
    str | None,
    Field(description="2-letter country code for the audience, e.g. PK, US, IN, AE, GB. Omit for worldwide."),
]
Language = Annotated[
    str | None,
    Field(description="Language code, e.g. ur (Urdu), en (English), hi (Hindi). Omit for any."),
]
Days = Annotated[int, Field(ge=1, le=365, description="Only videos published in the last N days.")]
VideoType = Annotated[
    Literal["all", "shorts", "long"],
    Field(description="'shorts' (<= 3 min), 'long' (> 3 min) or 'all'."),
]
MaxResults = Annotated[int, Field(ge=1, le=50, description="How many videos to return.")]
Order = Annotated[
    Literal["viewCount", "relevance", "date"],
    Field(
        description="How YouTube picks the 50 candidates: 'viewCount' (most viewed, default), "
        "'relevance' (better at surfacing small channels), or 'date' (newest)."
    ),
]

READ_ONLY = {"readOnlyHint": True, "openWorldHint": True}


# ----------------------------------------------------------------- tools


@mcp.tool(annotations=READ_ONLY)
async def find_outlier_videos(
    keywords: Keywords,
    region: Region = None,
    language: Language = None,
    published_within_days: Days = 30,
    video_type: VideoType = "all",
    max_results: MaxResults = 20,
    min_outlier_score: Annotated[
        float, Field(ge=0, description="Minimum views ÷ channel-median ratio. 3 = outlier, 10 = viral.")
    ] = 3.0,
    search_order: Order = "viewCount",
) -> ResearchResponse:
    """Find outlier videos in a niche: videos that got many times more views than
    their own channel normally gets. Best tool for 'what content went viral in my
    niche for this audience'. Costs about 130-160 quota units."""
    async with _youtube() as yt:
        resp = await research.find_outliers(
            yt,
            keywords=keywords,
            region=region,
            language=language,
            days=published_within_days,
            video_type=video_type,
            max_results=max_results,
            min_outlier_score=min_outlier_score,
            order=search_order,
        )
    return _with_csv(resp, "outliers", keywords, _search_meta(resp))


@mcp.tool(annotations=READ_ONLY)
async def find_trending_videos(
    keywords: Keywords,
    region: Region = None,
    language: Language = None,
    published_within_days: Days = 30,
    video_type: VideoType = "all",
    max_results: MaxResults = 25,
    search_order: Order = "viewCount",
) -> ResearchResponse:
    """Find the most-viewed recent videos for keywords in a country/language,
    sorted by views. Does not compute outlier scores (cheaper: ~102 quota units)."""
    async with _youtube() as yt:
        resp = await research.find_trending(
            yt,
            keywords=keywords,
            region=region,
            language=language,
            days=published_within_days,
            video_type=video_type,
            max_results=max_results,
            order=search_order,
        )
    return _with_csv(resp, "trending", keywords, _search_meta(resp))


@mcp.tool(annotations=READ_ONLY)
async def get_region_trending(
    region: Annotated[str, Field(description="2-letter country code, e.g. PK or US.")],
    category_id: Annotated[
        str | None,
        Field(
            description="Optional YouTube category id: 22 People & Blogs, 27 Education, 26 Howto & Style, "
            "28 Science & Technology, 24 Entertainment, 25 News & Politics, 10 Music, 20 Gaming."
        ),
    ] = None,
    max_results: MaxResults = 25,
    with_outlier_score: Annotated[
        bool, Field(description="Also score each video against its channel (costs ~1 extra unit per channel).")
    ] = False,
) -> VideoListResponse:
    """YouTube's 'most popular' chart for a country, optionally per category.
    Not keyword-based. Costs 1 quota unit (plus scoring if enabled)."""
    async with _youtube() as yt:
        resp = await research.region_trending(
            yt,
            region=region,
            category_id=category_id,
            max_results=max_results,
            with_outlier_score=with_outlier_score,
        )
    label = f"{region}-category-{category_id}" if category_id else region
    return _with_csv(resp, "region-trending", label, {"Region": region.upper(), "Category": category_id})


@mcp.tool(annotations=READ_ONLY)
async def get_video_details(
    videos: Annotated[
        list[str],
        Field(min_length=1, max_length=50, description="Video URLs (watch, youtu.be, shorts) or 11-character IDs."),
    ],
) -> VideoListResponse:
    """Full stats for specific videos: views, likes, comments, duration, tags,
    description start, and outlier score vs the channel. A few quota units."""
    async with _youtube() as yt:
        resp = await research.video_details(yt, videos)
    return _with_csv(resp, "video-details", f"{len(resp.videos)}-videos")


@mcp.tool(annotations=READ_ONLY)
async def get_channel_stats(
    channel: Annotated[
        str, Field(description="Channel @handle, channel URL, or channel ID (starts with UC).")
    ],
) -> ChannelStats:
    """Subscribers, total views, video count and the median views of recent
    Shorts and long videos for one channel. About 3 quota units."""
    async with _youtube() as yt:
        return await research.channel_stats(yt, channel)


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "api_key_configured": bool(os.environ.get("YOUTUBE_API_KEY"))})


# ----------------------------------------------------------------- entry point


def main() -> None:
    parser = argparse.ArgumentParser(prog="youtube-mcp", description="YouTube niche research MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default=os.environ.get("MCP_TRANSPORT", "stdio"),
        help="stdio for Claude Desktop, http for Claude Code / Inspector (default: $MCP_TRANSPORT or stdio)",
    )
    parser.add_argument("--host", default=os.environ.get("MCP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MCP_PORT", "8000")))
    args = parser.parse_args()

    if args.transport == "http":
        mcp.run(transport="http", host=args.host, port=args.port, show_banner=False)
    else:
        mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
