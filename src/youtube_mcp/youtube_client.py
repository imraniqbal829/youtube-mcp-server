"""Thin async wrapper around the YouTube Data API v3 (API-key only, no OAuth).

Quota costs (units, default daily budget 10,000):
  search.list = 100, videos/channels/playlistItems.list = 1 per call (up to 50 ids).
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

import httpx

from .cache import FileCache

API_BASE = "https://www.googleapis.com/youtube/v3"
BATCH_SIZE = 50

# Cache lifetimes (seconds)
TTL_SEARCH = 12 * 3600
TTL_VIDEOS = 6 * 3600
TTL_CHANNELS = 24 * 3600
TTL_PLAYLIST = 12 * 3600
TTL_CHART = 3 * 3600


class YouTubeAPIError(Exception):
    def __init__(self, message: str, status: int | None = None, reason: str | None = None):
        super().__init__(message)
        self.status = status
        self.reason = reason


def _friendly_error(resp: httpx.Response) -> YouTubeAPIError:
    try:
        err = resp.json().get("error", {})
    except ValueError:
        err = {}
    message = err.get("message", "") or resp.reason_phrase
    reasons = [e.get("reason", "") for e in err.get("errors", [])]
    reasons += [d.get("reason", "") for d in err.get("details", []) if isinstance(d, dict)]
    blob = " ".join(reasons + [message]).lower()
    status = resp.status_code

    if "quotaexceeded" in blob or "dailylimitexceeded" in blob:
        text = (
            "YouTube API daily quota is used up. It resets at midnight Pacific Time. "
            "Cached results still work; try again later or reduce searches."
        )
        reason = "quotaExceeded"
    elif "api_key_invalid" in blob or "keyinvalid" in blob or "api key not valid" in blob:
        text = "The YouTube API key is invalid. Check YOUTUBE_API_KEY in the .env file."
        reason = "keyInvalid"
    elif "api_key_service_blocked" in blob or "are blocked" in blob:
        text = (
            "The API key is not allowed to call YouTube Data API v3. In Google Cloud "
            "Console > Credentials, add 'YouTube Data API v3' to the key's API restrictions."
        )
        reason = "keyRestricted"
    elif "accessnotconfigured" in blob or "service_disabled" in blob or "has not been used" in blob:
        text = (
            "YouTube Data API v3 is not enabled for this Google Cloud project. "
            "Enable it in Google Cloud Console > APIs & Services > Library."
        )
        reason = "apiDisabled"
    else:
        text = f"YouTube API error {status}: {message}"
        reason = reasons[0] if reasons else None
    return YouTubeAPIError(text, status=status, reason=reason)


def _chunks(items: list[str], size: int = BATCH_SIZE) -> Iterable[list[str]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(i for i in items if i))


class YouTubeClient:
    """One instance per tool call: it counts the quota that call spends."""

    def __init__(self, api_key: str, http: httpx.AsyncClient, cache: FileCache) -> None:
        self._key = api_key
        self._http = http
        self._cache = cache
        self.quota_used = 0
        self.cache_hits = 0

    async def _get(self, resource: str, params: dict[str, Any], cost: int, ttl: int) -> dict:
        params = {k: v for k, v in params.items() if v is not None}
        cache_key = FileCache.make_key(resource, params)
        cached = self._cache.get(cache_key)
        if cached is not None:
            self.cache_hits += 1
            return cached

        try:
            resp = await self._http.get(
                f"{API_BASE}/{resource}", params={**params, "key": self._key}
            )
        except httpx.HTTPError as exc:
            # Never include str(exc): it can contain the request URL with the API key.
            raise YouTubeAPIError(
                f"Could not reach the YouTube API ({type(exc).__name__}). Check the internet connection."
            ) from None
        self.quota_used += cost
        if resp.status_code != 200:
            raise _friendly_error(resp)
        data = resp.json()
        self._cache.set(cache_key, data, ttl)
        return data

    async def search_video_ids(
        self,
        query: str,
        *,
        region: str | None,
        language: str | None,
        published_after: str | None,
        max_results: int = 50,
        order: str = "viewCount",
        video_duration: str | None = None,
    ) -> list[str]:
        data = await self._get(
            "search",
            {
                "part": "snippet",
                "type": "video",
                "q": query,
                "order": order,
                "regionCode": region,
                "relevanceLanguage": language,
                "publishedAfter": published_after,
                "maxResults": min(max_results, 50),
                "videoDuration": video_duration,
            },
            cost=100,
            ttl=TTL_SEARCH,
        )
        return _unique(item.get("id", {}).get("videoId", "") for item in data.get("items", []))

    async def videos(self, ids: Iterable[str]) -> list[dict]:
        ids = _unique(ids)
        results: dict[str, dict] = {}
        for batch in _chunks(ids):
            data = await self._get(
                "videos",
                {"part": "snippet,statistics,contentDetails", "id": ",".join(batch), "maxResults": 50},
                cost=1,
                ttl=TTL_VIDEOS,
            )
            for item in data.get("items", []):
                results[item["id"]] = item
        return [results[i] for i in ids if i in results]

    async def channels(self, ids: Iterable[str]) -> dict[str, dict]:
        results: dict[str, dict] = {}
        for batch in _chunks(_unique(ids)):
            data = await self._get(
                "channels",
                {"part": "snippet,statistics,contentDetails", "id": ",".join(batch), "maxResults": 50},
                cost=1,
                ttl=TTL_CHANNELS,
            )
            for item in data.get("items", []):
                results[item["id"]] = item
        return results

    async def channel_by_handle(self, handle: str) -> dict | None:
        data = await self._get(
            "channels",
            {"part": "snippet,statistics,contentDetails", "forHandle": handle},
            cost=1,
            ttl=TTL_CHANNELS,
        )
        items = data.get("items", [])
        return items[0] if items else None

    async def recent_upload_ids(self, uploads_playlist_id: str, count: int = 20) -> list[str]:
        try:
            data = await self._get(
                "playlistItems",
                {"part": "contentDetails", "playlistId": uploads_playlist_id, "maxResults": min(count, 50)},
                cost=1,
                ttl=TTL_PLAYLIST,
            )
        except YouTubeAPIError as exc:
            if exc.status == 404:  # channel with no public uploads
                return []
            raise
        return _unique(i.get("contentDetails", {}).get("videoId", "") for i in data.get("items", []))

    async def recent_uploads_for_channels(
        self, uploads_by_channel: dict[str, str], count: int = 20
    ) -> dict[str, list[str]]:
        sem = asyncio.Semaphore(8)

        async def one(channel_id: str, playlist_id: str) -> tuple[str, list[str]]:
            async with sem:
                return channel_id, await self.recent_upload_ids(playlist_id, count)

        pairs = await asyncio.gather(*(one(c, p) for c, p in uploads_by_channel.items()))
        return dict(pairs)

    async def most_popular(
        self, *, region: str, category_id: str | None, max_results: int
    ) -> list[dict]:
        data = await self._get(
            "videos",
            {
                "part": "snippet,statistics,contentDetails",
                "chart": "mostPopular",
                "regionCode": region,
                "videoCategoryId": category_id,
                "maxResults": min(max_results, 50),
            },
            cost=1,
            ttl=TTL_CHART,
        )
        return data.get("items", [])
