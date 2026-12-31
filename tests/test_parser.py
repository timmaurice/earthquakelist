from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.earthquakelist.parser import (
    parse_details,
    parse_earthquake,
    parse_earthquakes,
    parse_geo_id,
    parse_search_results,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    """Load a JSON fixture by name."""
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def test_parse_search_results_from_corfu_fixture() -> None:
    """Search results should be normalized into SearchResult records."""
    payload = load_fixture("search_corfu.json")

    results = parse_search_results(payload["results"])

    assert len(results) == 1
    result = results[0]
    assert result.name == "Corfu"
    assert result.geo_type == "place"
    assert result.url == "https://earthquakelist.org/greece/ionian-islands/corfu/"
    assert result.description == "Place in Ionian Islands, Greece"


def test_parse_search_results_tolerates_malformed_entries() -> None:
    """Entries missing required fields should be skipped, not crash."""
    data = [
        {"name": "Broken"},
        {"name": "Also broken", "type": "place"},
        "not-a-dict",
        {"name": "Berlin", "type": "place", "url": "/germany/berlin/berlin/"},
    ]

    results = parse_search_results(data)

    assert len(results) == 1
    assert results[0].name == "Berlin"


def test_parse_search_results_handles_non_list_payload() -> None:
    """A missing or malformed data field should yield an empty list."""
    assert parse_search_results(None) == []
    assert parse_search_results({"unexpected": "shape"}) == []


def test_parse_geo_id_reads_the_area_of_the_page() -> None:
    """The search has no id, the page of the location does."""
    page = '<div class="main" id="quakes" data-area="place:2042" data-view="list">'

    assert parse_geo_id(page, "place") == "2042"
    assert parse_geo_id(page, "country") is None
    assert parse_geo_id("<html></html>", "place") is None


def test_parse_earthquakes_from_corfu_fixture() -> None:
    """The quakes should be parsed into EarthquakeData records."""
    earthquakes = parse_earthquakes(load_fixture("earthquakes_corfu.json")["quakes"])

    assert len(earthquakes) == 3
    earthquake = earthquakes[1]
    assert earthquake.id == "71960"
    assert earthquake.magnitude == pytest.approx(4.1)
    assert earthquake.time is not None
    assert earthquake.time.isoformat() == "2026-06-12T04:42:07+00:00"
    assert earthquake.location_text == "Corfu"
    assert earthquake.location_lat == pytest.approx(40.072)
    assert earthquake.location_lng == pytest.approx(19.8758)
    assert earthquake.depth_km == pytest.approx(10)
    assert earthquake.distance_km == pytest.approx(49.914)
    assert earthquake.direction == "N"
    assert earthquake.place_name == "Corfu"
    assert earthquake.alert_level is None
    assert earthquake.alert_tsunami is False
    assert earthquake.mmi is None
    assert earthquake.felt is None
    assert earthquake.usgs_code is None
    assert earthquake.news_link is None


def test_parse_earthquake_tolerates_malformed_entries() -> None:
    """An entry without an id should yield None instead of crashing."""
    assert parse_earthquake("not-a-dict") is None
    assert parse_earthquake({}) is None
    assert parse_earthquake({"id": 1, "in": "x", "facts": [None, "New fact"]}) is not None


@pytest.mark.parametrize("time", [None, 1766000000, "yesterday"])
def test_parse_earthquake_drops_an_impossible_time(time) -> None:
    """A time in another format must not fail the whole poll."""
    earthquake = parse_earthquake({"id": 1, "time": time})

    assert earthquake is not None
    assert earthquake.time is None


@pytest.mark.parametrize("number", ["inf", "nan", float("inf"), float("nan"), 10**400])
def test_parse_earthquake_drops_numbers_that_are_not_finite(number) -> None:
    """json.loads accepts Infinity and NaN, and "inf" passes float()."""
    earthquake = parse_earthquake({"id": 1, "magnitude": number, "depthKm": number})

    assert earthquake is not None
    assert earthquake.depth_km is None
    assert earthquake.magnitude is None


@pytest.mark.parametrize(
    ("facts", "mmi", "felt"),
    [
        (["Shaking up to very strong (VII)", "Reported by 2,036 people"], 7, 2036),
        (["Reported by 1 person"], None, 1),
        (["Shaking up to light (IV)"], 4, None),
        ([], None, None),
    ],
)
def test_parse_earthquake_reads_the_facts(facts, mmi, felt) -> None:
    """Intensity and felt reports only come as sentences."""
    earthquake = parse_earthquake({"id": 1, "facts": facts})

    assert earthquake is not None
    assert earthquake.mmi == mmi
    assert earthquake.felt == felt


def test_parse_earthquake_names_the_areas_and_links_the_page() -> None:
    """A relative link would resolve against the Home Assistant instance."""
    earthquake = parse_earthquake(
        {
            "id": 244,
            "arrow": "↗",
            "before": "178 miles northeast of ",
            "place": "Kushiro",
            "after": "",
            "in": [{"name": "Hokkaido"}, {"name": "Japan"}],
            "path": "/earthquake/244/kushiro-japan/",
        }
    )

    assert earthquake is not None
    assert earthquake.location_text == "Kushiro, Hokkaido, Japan"
    assert earthquake.direction == "NE"
    assert earthquake.news_link == (
        "https://earthquakelist.org/earthquake/244/kushiro-japan/"
    )


@pytest.mark.parametrize(
    ("tsunami", "expected"),
    [
        (None, False),
        ({"official": False, "possible": False}, False),
        ({"official": True, "possible": False}, True),
        ({"official": False, "possible": True}, True),
    ],
)
def test_parse_details_reads_the_tsunami_flag(tsunami, expected) -> None:
    """A tsunami record alone is no alert, it can also say that there is none."""
    assert parse_details({"tsunami": tsunami})["alert_tsunami"] is expected


def test_parse_details_reads_alert_level_and_usgs_code() -> None:
    details = parse_details(
        {
            "losses": {"level": "orange"},
            "sources": [
                {"name": "JMA", "url": None},
                {
                    "name": "USGS",
                    "url": "https://earthquake.usgs.gov/earthquakes/eventpage/us7000u727",
                },
            ],
        }
    )

    assert details == {
        "alert_level": "orange",
        "alert_tsunami": False,
        "usgs_code": "us7000u727",
    }
    assert parse_details({})["alert_level"] is None


def test_parse_search_results_from_greece_fixture() -> None:
    """A country, as the API describes it, and the regions of it."""
    results = parse_search_results(load_fixture("search_greece.json")["results"])

    assert [r.geo_type for r in results] == ["country", "region", "region"]
    country = results[0]
    assert country.name == "Greece"
    assert country.display_name == "Greece"
    assert country.description == "Country"
    assert results[1].display_name == "West Greece (Greece)"


def test_parse_earthquakes_from_japan_fixture() -> None:
    """The quakes of a country carry everything the sensor and the card need.

    The fixture is whatever Japan had when it was recorded, so only its shape is
    pinned, not its values.
    """
    earthquakes = parse_earthquakes(load_fixture("earthquakes_japan.json")["quakes"])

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
    # Latest first.
    times = [earthquake.time for earthquake in earthquakes]
    assert times == sorted(times, reverse=True)
