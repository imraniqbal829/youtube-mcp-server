"""End-to-end tool tests through an in-memory MCP client, with the YouTube API mocked."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastmcp import Client
from fastmcp.exceptions import ToolError

from youtube_mcp import mcp

API = "https://www.googleapis.com/youtube/v3"
NOW = datetime.now(UTC)


def _ago(days: float) -> str:
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _video(vid, channel, views, duration="PT10M", days=10, likes=100, comments=10):
    return {
        "id": vid,
        "snippet": {
            "title": f"Video {vid}",
            "channelId": channel,
            "channelTitle": f"Channel {channel}",
            "publishedAt": _ago(days),
            "tags": ["hr", "jobs"],
            "thumbnails": {"high": {"url": f"https://img/{vid}.jpg"}},
            "description": "desc",
        },
        "statistics": {"viewCount": str(views), "likeCount": str(likes), "commentCount": str(comments)},
        "contentDetails": {"duration": duration},
    }


# Two channels: the small one has a hit (60k vs ~2k median), the big one is normal.
VIDEOS = {
    "hit00000001": _video("hit00000001", "UCsmall", 60_000),
    "big00000001": _video("big00000001", "UCbig", 500_000),
    **{f"sm{i:09d}": _video(f"sm{i:09d}", "UCsmall", 1000 * (i + 1), days=20 + i) for i in range(3)},
    **{f"bg{i:09d}": _video(f"bg{i:09d}", "UCbig", 400_000 + i * 50_000, days=20 + i) for i in range(3)},
    "new00000001": _video("new00000001", "UCsmall", 5, days=0.5),  # too new for the baseline
}
CHANNELS = {
    "UCsmall": {"id": "UCsmall", "snippet": {"title": "Small"}, "statistics": {"subscriberCount": "3000", "viewCount": "1", "videoCount": "5"}, "contentDetails": {"relatedPlaylists": {"uploads": "UUsmall"}}},
    "UCbig": {"id": "UCbig", "snippet": {"title": "Big"}, "statistics": {"subscriberCount": "900000", "viewCount": "1", "videoCount": "4"}, "contentDetails": {"relatedPlaylists": {"uploads": "UUbig"}}},
}
PLAYLISTS = {
    "UUsmall": ["hit00000001", "new00000001", "sm000000000", "sm000000001", "sm000000002"],
    "UUbig": ["big00000001", "bg000000000", "bg000000001", "bg000000002"],
}


def _router(request: httpx.Request) -> httpx.Response:
    p = request.url.params
    path = request.url.path.rsplit("/", 1)[-1]
    if path == "search":
        return httpx.Response(200, json={"items": [{"id": {"videoId": v}} for v in ("hit00000001", "big00000001")]})
    if path == "videos":
        ids = p["id"].split(",")
        return httpx.Response(200, json={"items": [VIDEOS[i] for i in ids if i in VIDEOS]})
    if path == "channels":
        return httpx.Response(200, json={"items": [CHANNELS[i] for i in p["id"].split(",") if i in CHANNELS]})
    if path == "playlistItems":
        return httpx.Response(200, json={"items": [{"contentDetails": {"videoId": v}} for v in PLAYLISTS[p["playlistId"]]]})
    return httpx.Response(404)


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("YOUTUBE_API_KEY", "test-key")
    monkeypatch.setenv("CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RESULTS_DIR", str(tmp_path / "results"))


async def test_find_outlier_videos_scores_against_channel_median(tmp_path):
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__startswith=API).mock(side_effect=_router)
        async with Client(mcp) as client:
            result = await client.call_tool(
                "find_outlier_videos", {"keywords": "hr tips", "region": "pk", "language": "ur"}
            )
        sent = route.calls[0].request.url.params
        assert sent["regionCode"] == "PK" and sent["relevanceLanguage"] == "ur"
        assert sent["key"] == "test-key"

    data = result.structured_content
    assert data["region"] == "PK"
    assert [v["video_id"] for v in data["videos"]] == ["hit00000001"]
    hit = data["videos"][0]
    # baseline = median(1000, 2000, 3000) = 2000; the 0.5-day-old upload is ignored
    assert hit["channel_median_views"] == 2000
    assert hit["outlier_score"] == 30.0
    assert hit["performance"].startswith("viral")
    assert hit["views_per_subscriber"] == 20.0
    # search 100 + videos 1 + channels 1 + 2 playlists + 1 baseline videos batch
    assert data["quota_units_used"] == 105

    # results saved as an Excel-friendly CSV
    assert data["csv_file"].startswith("results/") and data["csv_file"].endswith("_outliers_hr-tips.csv")
    raw = (tmp_path / data["csv_file"]).read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel
    lines = raw.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("Rank,Outlier score,Performance,Views")
    assert lines[0].endswith("Keywords,Region,Language,Published after")
    assert len(lines) == 2 and "hit00000001" in lines[1] and ",PK,ur," in lines[1]


async def test_second_identical_call_is_served_from_cache():
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__startswith=API).mock(side_effect=_router)
        async with Client(mcp) as client:
            await client.call_tool("find_trending_videos", {"keywords": "hr"})
            calls_after_first = route.call_count
            second = await client.call_tool("find_trending_videos", {"keywords": "hr"})
        assert route.call_count == calls_after_first
    assert second.structured_content["quota_units_used"] == 0
    assert [v["video_id"] for v in second.structured_content["videos"]] == ["big00000001", "hit00000001"]


async def test_quota_error_is_explained():
    with respx.mock() as mock:
        mock.get(url__startswith=API).mock(
            return_value=httpx.Response(
                403, json={"error": {"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}}
            )
        )
        async with Client(mcp) as client:
            with pytest.raises(ToolError, match="quota is used up"):
                await client.call_tool("find_trending_videos", {"keywords": "hr"})


async def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY")
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match="YOUTUBE_API_KEY is not set"):
            await client.call_tool("get_channel_stats", {"channel": "@somechannel"})


async def test_bad_region_is_rejected_without_calling_api():
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__startswith=API)
        async with Client(mcp) as client:
            with pytest.raises(ToolError, match="2-letter country code"):
                await client.call_tool("find_trending_videos", {"keywords": "hr", "region": "Pakistan"})
        assert route.call_count == 0


async def test_csv_can_be_turned_off(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_EXPORT", "false")
    with respx.mock(assert_all_called=False) as mock:
        mock.get(url__startswith=API).mock(side_effect=_router)
        async with Client(mcp) as client:
            result = await client.call_tool("find_trending_videos", {"keywords": "hr"})
    assert result.structured_content["csv_file"] is None
    assert not (tmp_path / "results").exists()
