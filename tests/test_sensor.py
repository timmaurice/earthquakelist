from __future__ import annotations

from datetime import UTC, datetime
from importlib import import_module
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.const import ATTR_ICON
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.icon import async_get_icons

from custom_components.earthquakelist import PLATFORMS
from custom_components.earthquakelist.const import DOMAIN
from custom_components.earthquakelist.parser import EarthquakeData
from custom_components.earthquakelist.sensor import _earthquake_to_dict

INTEGRATION = Path(__file__).resolve().parent.parent / "custom_components" / DOMAIN


def test_earthquake_to_dict_includes_all_parsed_fields() -> None:
    """Every field parsed onto EarthquakeData must reach the card's `earthquakes` list.

    Regression test: these fields used to be parsed but silently dropped here, so only
    the single latest earthquake (exposed separately via extra_state_attributes) ever
    carried them - the up-to-10-item history list the card renders did not.
    """
    earthquake = EarthquakeData(
        id="42",
        magnitude=5.6,
        time=datetime(2026, 6, 12, 4, 42, 8, tzinfo=UTC),
        location_text="11 km SE of Himarë, Albania",
        location_lat=40.022,
        location_lng=19.8391,
        depth_km=10,
        distance_km=45,
        direction="N",
        place_name="Corfu",
        alert_level="orange",
        alert_tsunami=True,
        mmi=6.2,
        felt=312,
        significance=680,
        usgs_code="us7000sseh",
        news_link="https://example.com/news",
        news_title="Strong earthquake felt across the region",
        offshore=True,
        local_timezone="Europe/Athens",
        local_timezone_short="Athens",
    )

    result = _earthquake_to_dict(earthquake)

    assert result == {
        "id": "42",
        "magnitude": 5.6,
        "time": "2026-06-12T04:42:08+00:00",
        "place": "Corfu",
        "location": "11 km SE of Himarë, Albania",
        "latitude": 40.022,
        "longitude": 19.8391,
        "depth_km": 10,
        "distance_km": 45,
        "direction": "N",
        "alert_level": "orange",
        "alert_tsunami": True,
        "mmi": 6.2,
        "felt": 312,
        "significance": 680,
        "usgs_code": "us7000sseh",
        "news_link": "https://example.com/news",
        "news_title": "Strong earthquake felt across the region",
        "offshore": True,
        "local_timezone": "Europe/Athens",
        "local_timezone_short": "Athens",
    }


def test_earthquake_to_dict_handles_missing_optional_fields() -> None:
    """Fields the API omits are left out, not sent as null."""
    earthquake = EarthquakeData(id="1")

    result = _earthquake_to_dict(earthquake)

    assert None not in result.values()
    assert result["id"] == "1"
    assert result["offshore"] is False
    for key in ("magnitude", "time", "latitude", "news_link", "local_timezone"):
        assert key not in result


def _entity_descriptions(platform: str) -> list[EntityDescription]:
    """Every entity description a platform module defines at module level."""
    module = import_module(f"custom_components.{DOMAIN}.{platform}")
    return [
        value for value in vars(module).values() if isinstance(value, EntityDescription)
    ]


@pytest.mark.parametrize("platform", PLATFORMS, ids=str)
def test_every_translation_key_has_an_icon(platform) -> None:
    """The icon-translations quality-scale rule: icons come from icons.json.

    An entity description with a translation_key but no icons.json entry falls
    back to the domain's default icon, and one that still sets `icon=` overrides
    icons.json and brings back the `icon` state attribute. A description added
    later has to follow the same rule, so this covers all of PLATFORMS.
    """
    icons = json.loads((INTEGRATION / "icons.json").read_text())
    platform_icons = icons.get("entity", {}).get(str(platform), {})
    descriptions = _entity_descriptions(platform)

    assert descriptions, f"{platform} defines no entity descriptions to check"
    for description in descriptions:
        assert description.icon is None, f"{description.key} still hardcodes its icon"
        assert description.translation_key in platform_icons, (
            f"icons.json has no entity.{platform}.{description.translation_key}"
        )
        assert platform_icons[description.translation_key]["default"].startswith("mdi:")

    # And no leftovers: an icons.json key no entity uses is dead config.
    assert set(platform_icons) == {d.translation_key for d in descriptions}


async def test_the_sensor_leaves_its_icon_to_icons_json(hass) -> None:
    """The state carries no `icon` attribute; Home Assistant resolves it instead.

    A hardcoded `icon=` put `mdi:pulse` on every state as an attribute. With
    icons.json the frontend looks the icon up by translation_key, so the
    attribute is gone and async_get_icons is where the icon now comes from.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Corfu Earthquakes",
        unique_id="place_2042",
        data={
            "geo_type": "place",
            "geo_id": "2042",
            "place": "Corfu",
            "min_magnitude": 3.0,
            "max_distance": 50,
        },
    )
    entry.add_to_hass(hass)
    quake = EarthquakeData(id="42", magnitude=5.6, place_name="Corfu")

    with (
        # async_setup only registers the card; it and the http dependency it
        # pulls in are not what this test is about.
        patch("custom_components.earthquakelist.async_setup", return_value=True),
        patch("homeassistant.setup.async_process_deps_reqs"),
        patch(
            "custom_components.earthquakelist.EarthquakeListAPI.get_earthquakes",
            AsyncMock(return_value=[quake]),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    state = hass.states.get("sensor.earthquakelist_corfu_latest_earthquake")
    assert state is not None
    assert state.state == "5.6"
    assert ATTR_ICON not in state.attributes

    icons = await async_get_icons(hass, "entity", integrations=[DOMAIN])
    assert icons[DOMAIN]["sensor"]["latest_earthquake"] == {"default": "mdi:pulse"}


async def test_empty_result_still_reports_the_filter(hass) -> None:
    """Without a match the sensor keeps min_magnitude/max_distance for the card."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Corfu Earthquakes",
        unique_id="place_2042",
        data={
            "geo_type": "place",
            "geo_id": "2042",
            "place": "Corfu",
            "min_magnitude": 3.0,
            "max_distance": 50,
        },
    )
    entry.add_to_hass(hass)

    with (
        patch("custom_components.earthquakelist.async_setup", return_value=True),
        patch("homeassistant.setup.async_process_deps_reqs"),
        patch(
            "custom_components.earthquakelist.EarthquakeListAPI.get_earthquakes",
            AsyncMock(return_value=[]),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    state = hass.states.get("sensor.earthquakelist_corfu_latest_earthquake")
    assert state is not None
    assert state.attributes["min_magnitude"] == 3.0
    assert state.attributes["max_distance"] == 50
    assert state.attributes["monitored_place"] == "Corfu"
    assert "earthquakes" not in state.attributes


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({"display_name": "Corfu (Ionian Islands, Greece)"}, "Corfu (Ionian Islands, Greece)"),
        ({}, "Corfu"),  # entries created before display_name existed stay unchanged
    ],
)
def test_device_name_uses_display_name_only_when_stored(extra, expected) -> None:
    from custom_components.earthquakelist.sensor import (
        SENSOR_DESCRIPTION,
        EarthquakeListSensor,
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="x",
        data={"geo_type": "place", "geo_id": "2042", "place": "Corfu", **extra},
    )
    sensor = EarthquakeListSensor(MagicMock(), entry, SENSOR_DESCRIPTION)
    assert sensor.device_info["name"] == expected


def test_the_latest_quake_is_also_in_the_top_level_attributes() -> None:
    """The README documents them, and automations and templates read them."""
    from custom_components.earthquakelist.sensor import (
        SENSOR_DESCRIPTION,
        EarthquakeListSensor,
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"place": "Corfu", "min_magnitude": 3.0, "max_distance": 50},
    )
    coordinator = MagicMock(
        data=[EarthquakeData(id="2", magnitude=5.6, depth_km=10), EarthquakeData(id="1")],
        last_update_success=True,
    )
    attributes = EarthquakeListSensor(
        coordinator, entry, SENSOR_DESCRIPTION
    ).extra_state_attributes

    assert [quake["id"] for quake in attributes.pop("earthquakes")] == ["2", "1"]
    # Not `id` and `magnitude`: the state is the magnitude.
    assert attributes == {
        "depth_km": 10,
        "alert_tsunami": False,
        "offshore": False,
        "monitored_place": "Corfu",
        "min_magnitude": 3.0,
        "max_distance": 50,
    }


def test_earthquake_list_is_not_recorded() -> None:
    """The bulky `earthquakes` list is excluded from the recorder."""
    from custom_components.earthquakelist.sensor import EarthquakeListSensor

    assert "earthquakes" in EarthquakeListSensor._unrecorded_attributes


async def test_a_failed_poll_keeps_the_last_earthquakes_and_marks_them_stale(hass) -> None:
    """An outage must not blank the card: the sensor keeps its last data.

    An unavailable state carries no attributes, so the sensor stays available
    while the coordinator holds data and flags it with `stale`.
    """
    from custom_components.earthquakelist.api import EarthquakeListApiError

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Corfu Earthquakes",
        unique_id="place_2042",
        data={
            "geo_type": "place",
            "geo_id": "2042",
            "place": "Corfu",
            "min_magnitude": 3.0,
            "max_distance": 50,
        },
    )
    entry.add_to_hass(hass)
    quake = EarthquakeData(id="42", magnitude=5.6, place_name="Corfu")
    get = AsyncMock(return_value=[quake])

    with (
        patch("custom_components.earthquakelist.async_setup", return_value=True),
        patch("homeassistant.setup.async_process_deps_reqs"),
        patch("custom_components.earthquakelist.EarthquakeListAPI.get_earthquakes", get),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        entity_id = "sensor.earthquakelist_corfu_latest_earthquake"
        assert "stale" not in hass.states.get(entity_id).attributes

        get.side_effect = EarthquakeListApiError("boom")
        coordinator = entry.runtime_data
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    assert not coordinator.last_update_success
    state = hass.states.get(entity_id)
    assert state.state == "5.6"
    assert state.attributes["stale"] is True
    assert len(state.attributes["earthquakes"]) == 1


async def test_a_failed_poll_after_an_empty_result_is_marked_stale(hass) -> None:
    """A quiet place with a dead API must not keep saying "no earthquakes".

    The empty-result branch used to return before `stale` was set.
    """
    from custom_components.earthquakelist.api import EarthquakeListApiError

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Corfu Earthquakes",
        unique_id="place_2042",
        data={
            "geo_type": "place",
            "geo_id": "2042",
            "place": "Corfu",
            "min_magnitude": 3.0,
            "max_distance": 50,
        },
    )
    entry.add_to_hass(hass)
    get = AsyncMock(return_value=[])

    with (
        patch("custom_components.earthquakelist.async_setup", return_value=True),
        patch("homeassistant.setup.async_process_deps_reqs"),
        patch("custom_components.earthquakelist.EarthquakeListAPI.get_earthquakes", get),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        entity_id = "sensor.earthquakelist_corfu_latest_earthquake"
        assert "stale" not in hass.states.get(entity_id).attributes

        get.side_effect = EarthquakeListApiError("boom")
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "unknown"
    assert state.attributes["stale"] is True
    assert state.attributes["min_magnitude"] == 3.0
