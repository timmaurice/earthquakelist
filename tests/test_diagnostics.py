"""Tests for the diagnostics platform."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from types import SimpleNamespace

import pytest

from custom_components.earthquakelist.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.earthquakelist.parser import EarthquakeData

pytestmark = pytest.mark.asyncio


def _entry() -> SimpleNamespace:
    return SimpleNamespace(
        entry_id="abc123",
        title="Corfu Earthquakes",
        unique_id="place_2042",
        version=1,
        data={
            "geo_type": "place",
            "geo_id": "2042",
            "place": "Corfu",
            "display_name": "Corfu (Ionian Islands, Greece)",
            "country_code": "GR",
        },
        options={"min_magnitude": 3.0, "max_distance": 50},
    )


async def test_diagnostics_include_the_entry_and_the_coordinator_data() -> None:
    """A bug report needs the filter that was used and what came back for it."""
    entry = _entry()
    earthquake = EarthquakeData(
        id="42",
        magnitude=5.6,
        time=datetime(2026, 6, 12, 4, 42, 8, tzinfo=UTC),
        place_name="Corfu",
        location_text="11 km SE of Himarë, Albania",
        location_lat=40.022,
        location_lng=19.8391,
        distance_km=45,
        direction="N",
        usgs_code="us7000sseh",
        news_link="https://example.com/m5-6-earthquake-corfu",
        news_title="M5.6 earthquake 45 km from Corfu",
        local_timezone="Europe/Athens",
        local_timezone_short="Athens",
    )
    coordinator = SimpleNamespace(
        data=[earthquake],
        last_update_success=True,
        update_interval=timedelta(minutes=15),
    )
    entry.runtime_data = coordinator
    hass = SimpleNamespace(data={})

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["entry"]["data"]["geo_type"] == "place"
    assert result["entry"]["options"]["min_magnitude"] == 3.0
    assert result["coordinator"]["last_update_success"] is True
    assert result["coordinator"]["earthquake_count"] == 1
    assert result["coordinator"]["earthquakes"][0]["magnitude"] == 5.6
    # Serialized for JSON, not handed over as a datetime.
    assert (
        result["coordinator"]["earthquakes"][0]["time"] == "2026-06-12T04:42:08+00:00"
    )
    # The user's home town, in most cases: nothing may name it or point at it.
    text = json.dumps(result, ensure_ascii=False)
    for secret in ("Corfu", "Greece", "GR", "2042", "Himar", "Athens"):
        assert secret not in text
    for secret in ("40.022", "19.8391", "us7000sseh", "distance_km\": 45", "\"N\""):
        assert secret not in text


async def test_diagnostics_without_a_loaded_coordinator() -> None:
    """Downloading diagnostics for an entry that failed to set up must not raise.

    Such an entry never had runtime_data assigned, and reading the attribute
    anyway raises AttributeError rather than returning None.
    """
    entry = _entry()
    assert not hasattr(entry, "runtime_data")
    hass = SimpleNamespace(data={})

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["coordinator"] is None
    assert "Corfu" not in json.dumps(result)
