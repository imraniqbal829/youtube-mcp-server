import time

import pytest

from youtube_mcp.cache import FileCache
from youtube_mcp.outlier import (
    ChannelBaseline,
    classify,
    outlier_score,
    parse_duration,
    performance_label,
)
from youtube_mcp.research import extract_video_id, normalize_region, published_after_iso


@pytest.mark.parametrize(
    ("iso", "seconds"),
    [("PT45S", 45), ("PT3M", 180), ("PT1H2M3S", 3723), ("P1DT1S", 86401), ("P0D", 0), ("", 0), ("junk", 0)],
)
def test_parse_duration(iso, seconds):
    assert parse_duration(iso) == seconds


def test_classify_shorts_boundary():
    assert classify(59) == "short"
    assert classify(180) == "short"
    assert classify(181) == "long"
    assert classify(0) == "long"  # live / unknown duration


def test_baseline_prefers_same_type_then_falls_back():
    b = ChannelBaseline()
    for v in (1000, 2000, 3000):
        b.add(v, "long")
    b.add(50_000, "short")
    assert b.median_for("long") == 2000
    # only one short -> fall back to all uploads (1000, 2000, 3000, 50000)
    assert b.median_for("short") == 2500
    assert ChannelBaseline().median_for("long") is None


def test_outlier_score_and_labels():
    assert outlier_score(30_000, 2_000) == 15.0
    assert outlier_score(100, None) is None
    assert outlier_score(100, 0) is None
    assert performance_label(15.0).startswith("viral")
    assert performance_label(4.0).startswith("outlier")
    assert performance_label(1.6) == "above channel average"
    assert performance_label(None).startswith("unknown")


def test_extract_video_id():
    assert extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=1") == "dQw4w9WgXcQ"
    assert extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("https://youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("not a video") is None


def test_normalize_region():
    assert normalize_region("pk") == "PK"
    assert normalize_region("worldwide") is None
    with pytest.raises(ValueError):
        normalize_region("Pakistan")


def test_published_after_is_day_rounded():
    assert published_after_iso(30).endswith("T00:00:00Z")


def test_file_cache_roundtrip_and_expiry(tmp_path):
    cache = FileCache(tmp_path)
    key = cache.make_key("search", {"q": "hr"})
    assert cache.get(key) is None
    cache.set(key, {"items": [1]}, ttl_seconds=60)
    assert cache.get(key) == {"items": [1]}
    cache.set(key, {"items": [2]}, ttl_seconds=1)
    time.sleep(1.1)
    assert cache.get(key) is None
