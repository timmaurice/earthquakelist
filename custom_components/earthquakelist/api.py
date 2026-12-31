"""API client for earthquakelist.org."""

from __future__ import annotations

import asyncio
import json
import logging
import math
from dataclasses import replace
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import API_URL, DEFAULT_HISTORY_LIMIT, DEFAULT_USER_AGENT
from .parser import (
    EarthquakeData,
    SearchResult,
    parse_details,
    parse_earthquakes,
    parse_geo_id,
    parse_search_results,
)

_LOGGER = logging.getLogger(__name__)

# The API is a small JSON endpoint; without an explicit timeout a hung connection
# would stall a poll until whatever the shared session happens to default to.
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)
# The API rejects a request with a filter outside of these.
UPSTREAM_MAGNITUDES = (2, 9)
UPSTREAM_DISTANCES = (10, 300)
# Alerts are only in the details of a quake, one request each. Weaker quakes have
# none, and after a week they no longer change.
DETAILS_MIN_MAGNITUDE = 4.5
DETAILS_SETTLED_AFTER = timedelta(days=7)
# How long a new quake without its details is held back, see _add_details.
DETAILS_AWAITED_FOR = timedelta(hours=1)


class EarthquakeListApiError(Exception):
    """Raised when the earthquakelist.org API cannot be reached or fails."""


class EarthquakeListAPI:
    """API client for earthquakelist.org."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the API client."""
        self.hass = hass
        self._headers = {"User-Agent": DEFAULT_USER_AGENT}
        self._details: dict[str, dict[str, Any]] = {}

    async def search_locations(self, query: str) -> list[SearchResult] | None:
        """Search for places, regions or countries by name.

        Returns an empty list when the search yields no matches, and
        None when the request itself failed.
        """
        query = query.strip()
        # The API rejects a single character.
        if len(query) < 2:
            return []

        try:
            payload = await self._request("search", {"q": query}, "results")
        except EarthquakeListApiError as err:
            # The config flow turns None into its cannot_connect error and shows it
            # to the user, so there is nothing to log at error level here.
            _LOGGER.debug("Location search failed: %s", err)
            return None

        return parse_search_results(payload["results"])

    async def get_geo_id(self, location: SearchResult) -> str | None:
        """Look up the id of a search result.

        None when it has no page of its own: the search links small places to the
        page of their region. Raises EarthquakeListApiError on a failed request.
        """
        return parse_geo_id(await self._fetch(location.url), location.geo_type)

    async def get_earthquakes(
        self,
        geo_type: str,
        geo_id: str,
        min_magnitude: float,
        max_distance: int,
        limit: int = DEFAULT_HISTORY_LIMIT,
    ) -> list[EarthquakeData]:
        """Fetch the most recent earthquakes matching the given criteria.

        Returns an empty list when the request succeeded but no earthquake
        matched the filter. Raises EarthquakeListApiError on a communication
        failure. Results are ordered latest first.

        The API only takes whole magnitudes from 2 to 9 and distances from 10 to
        300 km, so it gets the nearest wider filter and the exact one is applied
        here. Above 300 km it gets no distance at all: that covers a whole region
        or country. Around a place it is everything within 300 km and the stronger
        earthquakes up to 1,250 km away.
        """
        lowest, highest = UPSTREAM_MAGNITUDES
        upstream_min_magnitude = min(max(math.floor(min_magnitude), lowest), highest)
        nearest, farthest = UPSTREAM_DISTANCES
        params: dict[str, Any] = {"area": f"{geo_type}:{geo_id}", "list": "latest"}
        if max_distance <= farthest:
            params["distance"] = max(max_distance, nearest)

        async def fetch(magnitude: int) -> dict[str, EarthquakeData]:
            payload = await self._request(
                "quakes", {**params, "min": magnitude}, "quakes"
            )
            return {
                earthquake.id: earthquake
                for earthquake in parse_earthquakes(payload["quakes"])
                if (
                    earthquake.magnitude is None
                    or earthquake.magnitude >= min_magnitude
                )
                and (
                    earthquake.distance_km is None
                    # Measured from the nearest town then, not from a set point.
                    or (geo_type != "place" and "distance" not in params)
                    or earthquake.distance_km <= max_distance
                )
            }

        found = await fetch(upstream_min_magnitude)
        # shortcut: the API returns 25 quakes and has no pages. When too few of them
        # pass a filter like 3.9, the stronger ones (M4+) fill the list up; an older
        # M3.9 can be missing. Upgrade when the API takes fractions.
        if (
            len(found) < limit
            and upstream_min_magnitude < min_magnitude
            and upstream_min_magnitude < highest
        ):
            found |= await fetch(upstream_min_magnitude + 1)

        earthquakes = sorted(
            found.values(),
            key=lambda earthquake: (
                earthquake.time.timestamp() if earthquake.time else 0
            ),
            reverse=True,
        )
        return await self._add_details(earthquakes[:limit])

    async def _add_details(
        self, earthquakes: list[EarthquakeData]
    ) -> list[EarthquakeData]:
        """Add the alerts to the earthquakes strong enough to have any.

        A new earthquake whose details failed to load is left out until a later
        poll: automations look at an earthquake once, when it appears in the list,
        and would miss a tsunami flag that comes after it.
        """
        strong = [
            earthquake
            for earthquake in earthquakes
            if (earthquake.magnitude or 0) >= DETAILS_MIN_MAGNITUDE
        ]
        details = await asyncio.gather(*map(self._get_details, strong))
        # Replaced, not updated, so quakes that left the list leave the cache.
        self._details = {
            earthquake.id: detail
            for earthquake, detail in zip(strong, details, strict=True)
            if detail is not None
        }
        awaited_since = dt_util.utcnow() - DETAILS_AWAITED_FOR
        result = []
        for earthquake in earthquakes:
            if earthquake.id in self._details:
                earthquake = replace(earthquake, **self._details[earthquake.id])
            elif earthquake in strong:
                if earthquake.time and earthquake.time > awaited_since:
                    continue
                earthquake = replace(earthquake, alert_tsunami=None)
            result.append(earthquake)
        return result

    async def _get_details(self, earthquake: EarthquakeData) -> dict[str, Any] | None:
        """Return the details of an earthquake, the last known ones on a failure."""
        known = self._details.get(earthquake.id)
        if (
            known is not None
            and earthquake.time is not None
            and dt_util.utcnow() - earthquake.time > DETAILS_SETTLED_AFTER
        ):
            return known

        try:
            return parse_details(await self._request(f"quakes/{earthquake.id}"))
        except EarthquakeListApiError as err:
            # The quake itself is known, so this must not fail the whole poll.
            _LOGGER.debug("No details for earthquake %s: %s", earthquake.id, err)
            return known

    async def _fetch(self, url: str, params: dict[str, Any] | None = None) -> str:
        """Perform a GET request against earthquakelist.org and return the body.

        Raises EarthquakeListApiError instead of logging: the coordinator logs the
        first failure and stays quiet afterwards, so logging here as well turned a
        long outage into an error line every 15 minutes.
        """
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                url,
                params=params,
                headers=self._headers,
                timeout=REQUEST_TIMEOUT,
            ) as response:
                response.raise_for_status()
                return await response.text()
        except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as err:
            raise EarthquakeListApiError(
                f"Error communicating with earthquakelist.org: {err}"
            ) from err

    async def _request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        list_key: str | None = None,
    ) -> dict[str, Any]:
        """Return the JSON object the API answers with.

        `list_key` names the list it must have, so that a changed format is an
        error and not an empty result.
        """
        body = await self._fetch(f"{API_URL}{path}", params)
        try:
            data = json.loads(body)
        except ValueError as err:
            # A proxy or an outage page answers 200 with HTML.
            raise EarthquakeListApiError(
                f"Malformed response from earthquakelist.org: {err}"
            ) from err

        if not isinstance(data, dict) or (
            list_key and not isinstance(data.get(list_key), list)
        ):
            _LOGGER.debug("Unexpected earthquakelist.org response: %s", data)
            raise EarthquakeListApiError("Unexpected response from earthquakelist.org")

        return data
