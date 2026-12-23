from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.earthquakelist.parser import (
    parse_earthquake,
    parse_earthquakes,
    parse_search_results,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    """Load a JSON fixture by name."""
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def test_parse_search_results_from_corfu_fixture() -> None:
    """Search results should be normalized into SearchResult records."""
    payload = load_fixture("search_corfu.json")

    results = parse_search_results(payload["data"])

    assert len(results) == 1
    result = results[0]
    assert result.name == "Corfu"
    assert result.geo_type == "place"
    assert result.geo_id == "2042"
    assert result.description == "Place in Ionian Islands, Greece"


def test_parse_search_results_tolerates_malformed_entries() -> None:
    """Entries missing required fields should be skipped, not crash."""
    data = [
        {"name": "Broken"},
        {"name": "Also broken", "geo_type": "place"},
        "not-a-dict",
        {"name": "Berlin", "geo_type": "place", "geo_id": "9506", "code": "DE"},
    ]

    results = parse_search_results(data)

    assert len(results) == 1
    assert results[0].name == "Berlin"


def test_parse_search_results_handles_non_list_payload() -> None:
    """A missing or malformed data field should yield an empty list."""
    assert parse_search_results(None) == []
    assert parse_search_results({"unexpected": "shape"}) == []


def test_parse_earthquakes_from_corfu_fixture() -> None:
    """The earthquakes payload should be parsed into EarthquakeData records."""
    payload = load_fixture("earthquakes_corfu.json")

    earthquakes = parse_earthquakes(payload["data"])

    assert len(earthquakes) == 1
    earthquake = earthquakes[0]
    assert earthquake.id == "1294817"
    assert earthquake.magnitude == pytest.approx(4.0)
    assert earthquake.time is not None
    assert earthquake.time.isoformat() == "2026-06-12T04:42:08+00:00"
    assert earthquake.location_text == "11 km SE of Himarë, Albania"
    assert earthquake.location_lat == pytest.approx(40.022)
    assert earthquake.location_lng == pytest.approx(19.8391)
    assert earthquake.depth_km == pytest.approx(10)
    assert earthquake.distance_km == pytest.approx(45)
    assert earthquake.direction == "N"
    assert earthquake.place_name == "Corfu"
    assert earthquake.alert_level is None
    assert earthquake.alert_tsunami is False
    assert earthquake.mmi == pytest.approx(0)
    assert earthquake.felt == 0
    assert earthquake.significance == 246
    assert earthquake.usgs_code == "us7000sseh"
    assert earthquake.news_link is None
    assert earthquake.news_title is None
    assert earthquake.offshore is True
    assert earthquake.local_timezone == "Europe/Athens"
    assert earthquake.local_timezone_short == "Athens"


def test_parse_earthquake_tolerates_malformed_entries() -> None:
    """Missing `eq`/`id` should yield None instead of crashing."""
    assert parse_earthquake("not-a-dict") is None
    assert parse_earthquake({"dist": "45"}) is None
    assert parse_earthquake({"eq": {}}) is None


@pytest.mark.parametrize("time", [1766000000000, "1e400", 10**400, float("inf")])
def test_parse_earthquake_drops_an_impossible_time(time) -> None:
    """Milliseconds or an infinite value must not fail the whole poll."""
    earthquake = parse_earthquake({"eq": {"id": "1", "time": time}})

    assert earthquake is not None
    assert earthquake.time is None


@pytest.mark.parametrize("number", ["inf", "nan", float("inf"), float("nan"), 10**400])
def test_parse_earthquake_drops_numbers_that_are_not_finite(number) -> None:
    """json.loads accepts Infinity and NaN, and "inf" passes float()."""
    earthquake = parse_earthquake(
        {"eq": {"id": "1", "metric_felt": number, "metric_magnitude": number}}
    )

    assert earthquake is not None
    assert earthquake.felt is None
    assert earthquake.magnitude is None


def test_parse_earthquake_reads_true_alert_and_tsunami_flags() -> None:
    """A real alert level and a truthy tsunami flag should be preserved."""
    item = {
        "eq": {
            "id": "42",
            "metric_magnitude": "6.1",
            "alert_level": "orange",
            "alert_tsunami": "1",
        },
        "dist": "10",
        "dir": "S",
    }

    earthquake = parse_earthquake(item)

    assert earthquake is not None
    assert earthquake.alert_level == "orange"
    assert earthquake.alert_tsunami is True


def test_parse_earthquake_makes_news_link_absolute() -> None:
    """The API returns site-relative news paths, which must not stay relative.

    Rendered as-is in a Lovelace card, a browser resolves "/news/..." against the
    Home Assistant instance and 404s instead of reaching earthquakelist.org.
    """
    item = {"eq": {"id": "1", "news_link": "/news/2025/12/27/m6-6-earthquake-taiwan-1226065/"}}

    earthquake = parse_earthquake(item)

    assert earthquake is not None
    assert earthquake.news_link == (
        "https://earthquakelist.org/news/2025/12/27/m6-6-earthquake-taiwan-1226065/"
    )


def test_parse_earthquake_leaves_an_absolute_news_link_untouched() -> None:
    """Should the API ever return a full URL, it must not be mangled."""
    item = {"eq": {"id": "1", "news_link": "https://example.com/story"}}

    earthquake = parse_earthquake(item)

    assert earthquake is not None
    assert earthquake.news_link == "https://example.com/story"


def test_parse_earthquake_keeps_news_link_none_when_absent() -> None:
    """`false` (the API's empty marker) must not become a bare base URL."""
    assert parse_earthquake({"eq": {"id": "1", "news_link": False}}).news_link is None
    assert parse_earthquake({"eq": {"id": "2"}}).news_link is None


def test_parse_earthquake_defaults_offshore_to_false_when_onshore_or_absent() -> None:
    """A falsy or missing `location_offshore` should not be reported as offshore."""
    onshore = parse_earthquake({"eq": {"id": "1", "location_offshore": "0"}})
    missing = parse_earthquake({"eq": {"id": "2"}})

    assert onshore is not None
    assert onshore.offshore is False
    assert missing is not None
    assert missing.offshore is False


def test_parse_search_results_from_greece_fixture() -> None:
    """A country, as the API describes it, and the regions of it."""
    results = parse_search_results(load_fixture("search_greece.json")["data"])

    assert [r.geo_type for r in results] == ["country", "region", "region"]
    country = results[0]
    assert country.name == "Greece"
    assert country.geo_id == "21"
    assert country.description == "Country in Europe"
    assert results[1].display_name == "West Greece (Greece)"


def test_parse_earthquakes_from_japan_fixture() -> None:
    """The quakes of a country carry everything the sensor and the card need.

    The fixture is whatever Japan had when it was recorded, so only its shape is
    pinned, not its values.
    """
    earthquakes = parse_earthquakes(load_fixture("earthquakes_japan.json")["data"])

    assert len(earthquakes) == 3
    for earthquake in earthquakes:
        assert earthquake.id
        assert earthquake.magnitude is not None
        assert earthquake.time is not None
        assert earthquake.time.tzinfo is not None
        assert earthquake.location_text
        assert earthquake.location_lat is not None
        assert earthquake.location_lng is not None
        assert earthquake.place_name
        assert earthquake.distance_km is not None
        assert earthquake.direction
        # The API's `false` for "none" is None, not the string "False".
        assert earthquake.alert_level in (None, "green", "yellow", "orange", "red")
        assert isinstance(earthquake.alert_tsunami, bool)
        assert isinstance(earthquake.offshore, bool)
    # Latest first.
    times = [earthquake.time for earthquake in earthquakes]
    assert times == sorted(times, reverse=True)
