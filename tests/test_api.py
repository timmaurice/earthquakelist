from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.util import dt as dt_util

from custom_components.earthquakelist.api import (
    REQUEST_TIMEOUT,
    EarthquakeListAPI,
    EarthquakeListApiError,
)
from custom_components.earthquakelist.parser import SearchResult

FIXTURES_DIR = Path(__file__).parent / "fixtures"
pytestmark = pytest.mark.asyncio


def load_fixture(name: str) -> dict:
    """Load a JSON fixture by name."""
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


@pytest.fixture
def mock_hass():
    """Mock Home Assistant object."""
    return SimpleNamespace()


@contextmanager
def _patch_session(*payloads):
    """Answer the requests with `payloads` in order, a str as it is."""
    mock_response = AsyncMock()
    mock_response.text.side_effect = [
        payload if isinstance(payload, str) else json.dumps(payload)
        for payload in payloads
    ]
    mock_response.raise_for_status = MagicMock()
    mock_session = MagicMock()
    mock_session.get.return_value.__aenter__.return_value = mock_response
    with patch(
        "custom_components.earthquakelist.api.async_get_clientsession",
        return_value=mock_session,
    ):
        yield mock_session


def _params(mock_session) -> dict:
    """Return the query of the first request."""
    return mock_session.get.call_args_list[0].kwargs["params"]


async def test_search_locations_returns_results(mock_hass) -> None:
    """A successful search should return parsed SearchResult records."""
    api = EarthquakeListAPI(mock_hass)
    payload = load_fixture("search_corfu.json")

    with _patch_session(payload):
        results = await api.search_locations("corfu")

    assert results is not None
    assert len(results) == 1
    assert results[0].name == "Corfu"
    assert results[0].geo_type == "place"


async def test_get_geo_id_reads_the_page_of_the_location(mock_hass) -> None:
    """The search has no id; a small place links to the page of its region."""
    api = EarthquakeListAPI(mock_hass)
    corfu = SearchResult("Corfu", "place", "https://earthquakelist.org/greece/corfu/")

    with _patch_session(
        '<div data-area="place:2042">', '<div data-area="region:5">'
    ) as session:
        assert await api.get_geo_id(corfu) == "2042"
        assert await api.get_geo_id(corfu) is None

    assert session.get.call_args.args == (corfu.url,)


@pytest.mark.parametrize("query", ["   ", " c "])
async def test_search_locations_returns_empty_list_for_a_short_query(
    mock_hass, query
) -> None:
    """The API rejects less than two characters, so nothing is sent."""
    api = EarthquakeListAPI(mock_hass)

    results = await api.search_locations(query)

    assert results == []


async def test_search_locations_returns_none_on_client_error(mock_hass) -> None:
    """A network failure should be reported as None, not raised."""
    import aiohttp

    api = EarthquakeListAPI(mock_hass)

    mock_session = MagicMock()
    mock_session.get.side_effect = aiohttp.ClientError("boom")

    with patch(
        "custom_components.earthquakelist.api.async_get_clientsession",
        return_value=mock_session,
    ):
        results = await api.search_locations("corfu")

    assert results is None


async def test_get_earthquakes_returns_parsed_data(mock_hass) -> None:
    """A successful earthquakes request should return the parsed list."""
    api = EarthquakeListAPI(mock_hass)
    payload = load_fixture("earthquakes_corfu.json")

    with _patch_session(payload):
        earthquakes = await api.get_earthquakes("place", "2042", 3.0, 50)

    assert [earthquake.id for earthquake in earthquakes] == ["30845", "71960", "106462"]
    assert earthquakes[0].magnitude == pytest.approx(3.8)


async def test_get_earthquakes_returns_empty_when_nothing_matches(mock_hass) -> None:
    """An empty but successful result set means no matching earthquake."""
    api = EarthquakeListAPI(mock_hass)

    with _patch_session({"quakes": []}) as session:
        earthquakes = await api.get_earthquakes("place", "2042", 8.0, 50)

    assert earthquakes == []
    assert session.get.call_args.args == ("https://earthquakelist.org/api/v1/quakes",)
    assert _params(session) == {
        "area": "place:2042",
        "list": "latest",
        "distance": 50,
        "min": 8,
    }


def _quakes_payload(*magnitudes: str, start: int = 1, **fields) -> dict:
    """Build an earthquake list, one quake per magnitude, latest first."""
    return {
        "quakes": [
            {
                "id": index,
                "magnitude": magnitude,
                "time": f"2026-06-12T04:{59 - index:02}:00Z",
                **fields,
            }
            for index, magnitude in enumerate(magnitudes, start=start)
        ],
    }


@pytest.mark.parametrize(
    ("min_magnitude", "sent"), [(0, 2), (1.5, 2), (4.0, 4), (9.0, 9), (10, 9)]
)
async def test_min_magnitude_is_sent_within_what_the_api_accepts(
    mock_hass, min_magnitude, sent
) -> None:
    """Anything else is answered with an error, so the entry would never load."""
    api = EarthquakeListAPI(mock_hass)

    with _patch_session({"quakes": []}) as session:
        await api.get_earthquakes("place", "2042", min_magnitude, 50)

    assert _params(session)["min"] == sent
    assert session.get.call_count == 1


@pytest.mark.parametrize(
    ("max_distance", "sent"),
    [(1, 10), (50, 50), (300, 300), (301, None), (20000, None)],
)
async def test_max_distance_is_sent_within_what_the_api_accepts(
    mock_hass, max_distance, sent
) -> None:
    """Above the 300 km of the API there is no distance: the whole country."""
    api = EarthquakeListAPI(mock_hass)

    with _patch_session({"quakes": []}) as session:
        await api.get_earthquakes("country", "11", 3.0, max_distance)

    assert _params(session).get("distance") == sent


async def test_a_distance_below_the_minimum_is_applied_locally(mock_hass) -> None:
    api = EarthquakeListAPI(mock_hass)

    with _patch_session(_quakes_payload("3.0", distanceKm=8.7)):
        assert await api.get_earthquakes("place", "2042", 3.0, 5) == []


async def test_a_distance_above_the_maximum_still_limits_a_place(mock_hass) -> None:
    """Without a distance the API adds strong quakes up to 1,250 km from a place."""
    api = EarthquakeListAPI(mock_hass)
    quakes = _quakes_payload("4.0", distanceKm=900)

    with _patch_session(quakes, quakes):
        assert await api.get_earthquakes("place", "2042", 3.0, 500) == []
        assert len(await api.get_earthquakes("country", "21", 3.0, 500)) == 1


async def test_a_fractional_min_magnitude_is_applied_and_filled_up(mock_hass) -> None:
    """The API takes whole magnitudes; stronger, older quakes fill a short list."""
    api = EarthquakeListAPI(mock_hass)
    weak = _quakes_payload("3.2", "3.5", "4.1")
    strong = {"quakes": weak["quakes"][2:] + _quakes_payload("4.2", start=9)["quakes"]}

    with _patch_session(weak, strong) as session:
        earthquakes = await api.get_earthquakes("place", "2042", 3.5, 50)

    assert [earthquake.magnitude for earthquake in earthquakes] == [3.5, 4.1, 4.2]
    sent = [call.kwargs["params"]["min"] for call in session.get.call_args_list]
    assert sent == [3, 4]


async def test_a_full_list_needs_no_second_request(mock_hass) -> None:
    api = EarthquakeListAPI(mock_hass)

    with _patch_session(_quakes_payload(*["3.1", "3.6"] * 12)) as session:
        earthquakes = await api.get_earthquakes("place", "2042", 3.5, 50, limit=10)

    assert [earthquake.id for earthquake in earthquakes][:3] == ["2", "4", "6"]
    assert len(earthquakes) == 10
    assert session.get.call_count == 1


DETAILS = {"tsunami": {"official": True}, "losses": {"level": "red"}}


async def test_strong_earthquakes_get_their_alerts(mock_hass) -> None:
    """Only the details have them; a weak quake is not worth a request."""
    api = EarthquakeListAPI(mock_hass)

    with _patch_session(_quakes_payload("3.0", "7.1"), DETAILS) as session:
        weak, strong = await api.get_earthquakes("country", "11", 3.0, 50)

    assert (weak.alert_tsunami, weak.alert_level) == (False, None)
    assert (strong.alert_tsunami, strong.alert_level) == (True, "red")
    assert session.get.call_count == 2
    assert session.get.call_args.args == ("https://earthquakelist.org/api/v1/quakes/2",)


async def test_failed_details_do_not_fail_the_poll(mock_hass) -> None:
    """The tsunami flag is unknown then, not "no"; the last known one stays."""
    api = EarthquakeListAPI(mock_hass)
    quakes = _quakes_payload("7.1")
    quakes["quakes"][0]["time"] = (dt_util.utcnow() - timedelta(hours=2)).isoformat()

    with _patch_session(quakes, "<html>", quakes, DETAILS, quakes, "<html>"):
        found = [
            (await api.get_earthquakes("country", "11", 3.0, 50))[0] for _ in range(3)
        ]

    assert [earthquake.alert_tsunami for earthquake in found] == [None, True, True]


async def test_a_new_earthquake_waits_for_its_details(mock_hass) -> None:
    """The blueprint sees a quake once; without its flag no tsunami alert is sent."""
    api = EarthquakeListAPI(mock_hass)
    quakes = _quakes_payload("7.1", "3.0")
    quakes["quakes"][0]["time"] = dt_util.utcnow().isoformat()

    with _patch_session(quakes, "<html>", quakes, DETAILS):
        first = await api.get_earthquakes("country", "11", 3.0, 50)
        second = await api.get_earthquakes("country", "11", 3.0, 50)

    assert [earthquake.id for earthquake in first] == ["2"]
    assert [earthquake.id for earthquake in second] == ["1", "2"]
    assert second[0].alert_tsunami is True


async def test_details_of_an_old_earthquake_are_loaded_once(mock_hass) -> None:
    """They no longer change, so polling them would only load the site."""
    api = EarthquakeListAPI(mock_hass)
    quakes = _quakes_payload("7.1")
    quakes["quakes"][0]["time"] = "2011-03-11T05:46:24Z"

    with _patch_session(quakes, DETAILS, quakes) as session:
        await api.get_earthquakes("country", "11", 3.0, 50)
        earthquake = (await api.get_earthquakes("country", "11", 3.0, 50))[0]

    assert earthquake.alert_tsunami is True
    assert session.get.call_count == 3


async def test_get_earthquakes_raises_on_client_error(mock_hass) -> None:
    """A communication failure should raise EarthquakeListApiError."""
    import aiohttp

    api = EarthquakeListAPI(mock_hass)

    mock_session = MagicMock()
    mock_session.get.side_effect = aiohttp.ClientError("boom")

    with (
        patch(
            "custom_components.earthquakelist.api.async_get_clientsession",
            return_value=mock_session,
        ),
        pytest.raises(EarthquakeListApiError),
    ):
        await api.get_earthquakes("place", "2042", 3.0, 50)


async def test_request_sets_an_explicit_timeout(mock_hass) -> None:
    """A hung connection must not stall a poll for whatever the session defaults to."""
    api = EarthquakeListAPI(mock_hass)

    with _patch_session({"quakes": []}) as mock_session:
        await api.get_earthquakes("place", "2042", 3.0, 50)

    _, kwargs = mock_session.get.call_args
    assert kwargs["timeout"] is REQUEST_TIMEOUT
    assert kwargs["timeout"].total == 15


async def test_communication_failures_are_not_logged_by_the_api(
    mock_hass, caplog
) -> None:
    """The coordinator logs the first failure and then stays quiet.

    api.py used to log an error of its own on every attempt, so a multi-hour
    outage produced an error line every 15 minutes for the same problem.
    """
    import aiohttp

    api = EarthquakeListAPI(mock_hass)

    mock_session = MagicMock()
    mock_session.get.side_effect = aiohttp.ClientError("boom")

    with (
        caplog.at_level(logging.DEBUG, logger="custom_components.earthquakelist.api"),
        patch(
            "custom_components.earthquakelist.api.async_get_clientsession",
            return_value=mock_session,
        ),
    ):
        with pytest.raises(EarthquakeListApiError, match="boom"):
            await api.get_earthquakes("place", "2042", 3.0, 50)

        assert await api.search_locations("corfu") is None

    warnings = [
        record for record in caplog.records if record.levelno >= logging.WARNING
    ]
    assert warnings == []


@pytest.mark.parametrize("payload", [{"message": ""}, {"quakes": None}, []])
async def test_get_earthquakes_raises_without_a_list_of_quakes(
    mock_hass, payload
) -> None:
    """A changed format must not look like "no earthquakes"."""
    api = EarthquakeListAPI(mock_hass)

    with (
        _patch_session(payload),
        pytest.raises(EarthquakeListApiError, match="Unexpected response"),
    ):
        await api.get_earthquakes("place", "2042", 3.0, 50)


async def test_get_earthquakes_raises_when_the_body_is_not_json(mock_hass) -> None:
    """An HTML error page served with a 200 is a failed fetch, not a crash."""
    api = EarthquakeListAPI(mock_hass)

    with (
        _patch_session("<html>"),
        pytest.raises(EarthquakeListApiError, match="Malformed response"),
    ):
        await api.get_earthquakes("place", "2042", 3.0, 50)
