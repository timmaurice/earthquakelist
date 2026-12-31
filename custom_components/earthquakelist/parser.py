"""Parsing helpers for the earthquakelist.org API responses."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin

from .const import BASE_URL

DIRECTIONS = {
    "↑": "N",
    "↗": "NE",
    "→": "E",
    "↘": "SE",
    "↓": "S",
    "↙": "SW",
    "←": "W",
    "↖": "NW",
}
MMI_LEVELS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")
# `facts` are sentences: "Shaking up to light (IV)", "Reported by 2,036 people".
MMI_FACT = re.compile(r"^Shaking up to .*\(([IVX]+)\)")
FELT_FACT = re.compile(r"^Reported by ([\d,]+) ")
USGS_EVENT = re.compile(r"/eventpage/(\w+)")


def _to_float(value: Any) -> float | None:
    """Safely convert a value to a finite float (json accepts NaN and Infinity)."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _to_int(value: Any) -> int | None:
    """Safely convert a value to int."""
    number = _to_float(value)
    return None if number is None else int(number)


def _to_datetime(value: Any) -> datetime | None:
    """Safely convert an ISO 8601 time to an aware datetime."""
    try:
        time = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return time if time.tzinfo else time.replace(tzinfo=UTC)


def _to_str(value: Any) -> str | None:
    """Convert a value to str, and an empty one to None."""
    return str(value) if value else None


def _to_absolute_url(value: Any) -> str | None:
    """Make a site-relative link from the API absolute.

    The API returns paths like "/earthquake/244/kushiro-japan/", which a browser
    would resolve against the Home Assistant instance rather than earthquakelist.org.
    """
    link = _to_str(value)
    return urljoin(BASE_URL, link) if link else None


@dataclass(slots=True)
class SearchResult:
    """A single location search result."""

    name: str
    geo_type: str
    url: str
    description: str | None = None

    @property
    def display_name(self) -> str:
        """Name qualified with region/country, e.g. "Athens (Attica, Greece)".

        `description` reads like "Place in Ionian Islands, Greece"; the part after
        " in " names the region/country. A country keeps its plain name.
        """
        if self.geo_type == "country":
            return self.name
        _, sep, qualifier = (self.description or "").partition(" in ")
        qualifier = qualifier.strip()
        return f"{self.name} ({qualifier})" if sep and qualifier else self.name


@dataclass(slots=True)
class EarthquakeData:
    """Structured data for a single earthquake."""

    id: str
    magnitude: float | None = None
    time: datetime | None = None
    location_text: str | None = None
    location_lat: float | None = None
    location_lng: float | None = None
    depth_km: float | None = None
    distance_km: float | None = None
    direction: str | None = None
    place_name: str | None = None
    alert_level: str | None = None
    # None: could not be looked up.
    alert_tsunami: bool | None = False
    mmi: float | None = None
    felt: int | None = None
    usgs_code: str | None = None
    news_link: str | None = None


def parse_search_results(data: Any) -> list[SearchResult]:
    """Parse the `results` of the search."""
    if not isinstance(data, list):
        return []

    results: list[SearchResult] = []
    for item in data:
        if not isinstance(item, dict):
            continue

        name = item.get("name")
        geo_type = item.get("type")
        url = _to_absolute_url(item.get("url"))
        if not isinstance(name, str) or not isinstance(geo_type, str) or not url:
            continue

        kind = geo_type.capitalize()
        region = _to_str(item.get("in"))
        results.append(
            SearchResult(
                name=name,
                geo_type=geo_type,
                url=url,
                description=f"{kind} in {region}" if region else kind,
            )
        )

    return results


def parse_geo_id(page: str, geo_type: str) -> str | None:
    """Read the id of a location from its page; the search does not return it."""
    match = re.search(rf'data-area="{re.escape(geo_type)}:(\d+)"', page)
    return match[1] if match else None


def parse_earthquakes(data: Any) -> list[EarthquakeData]:
    """Parse the `quakes` of an earthquake list."""
    if not isinstance(data, list):
        return []

    earthquakes: list[EarthquakeData] = []
    for item in data:
        earthquake = parse_earthquake(item)
        if earthquake is not None:
            earthquakes.append(earthquake)

    return earthquakes


def _find_fact(pattern: re.Pattern[str], facts: Any) -> str | None:
    """Return what `pattern` captures in the first fact it matches."""
    for fact in facts if isinstance(facts, list) else []:
        if isinstance(fact, str) and (match := pattern.search(fact)):
            return match[1]
    return None


def _location_text(item: dict[str, Any]) -> str | None:
    """Return the nearest place with its areas, e.g. "Kushiro, Hokkaido, Japan".

    Without the distance the API has as text: that is in miles for some countries.
    """
    areas = item.get("in")
    names = [
        area.get("name")
        for area in (areas if isinstance(areas, list) else [])
        if isinstance(area, dict)
    ]
    return ", ".join(str(name) for name in (item.get("place"), *names) if name) or None


def parse_earthquake(item: Any) -> EarthquakeData | None:
    """Parse a single earthquake of an earthquake list."""
    if not isinstance(item, dict) or not item.get("id"):
        return None

    felt = _find_fact(FELT_FACT, item.get("facts"))
    mmi = _find_fact(MMI_FACT, item.get("facts"))

    return EarthquakeData(
        id=str(item["id"]),
        magnitude=_to_float(item.get("magnitude")),
        time=_to_datetime(item.get("time")),
        location_text=_location_text(item),
        location_lat=_to_float(item.get("latitude")),
        location_lng=_to_float(item.get("longitude")),
        depth_km=_to_float(item.get("depthKm")),
        distance_km=_to_float(item.get("distanceKm")),
        direction=DIRECTIONS.get(str(item.get("arrow"))),
        place_name=_to_str(item.get("place")),
        mmi=float(MMI_LEVELS.index(mmi) + 1) if mmi in MMI_LEVELS else None,
        felt=_to_int(felt.replace(",", "")) if felt else None,
        news_link=_to_absolute_url(item.get("path")),
    )


def parse_details(data: dict[str, Any]) -> dict[str, Any]:
    """Return the EarthquakeData fields that only the details of a quake have."""
    losses = data.get("losses")
    tsunami = data.get("tsunami")
    sources = data.get("sources")
    usgs = next(
        (
            match[1]
            for source in (sources if isinstance(sources, list) else [])
            if isinstance(source, dict)
            and (match := USGS_EVENT.search(str(source.get("url"))))
        ),
        None,
    )
    return {
        "alert_level": _to_str(losses.get("level"))
        if isinstance(losses, dict)
        else None,
        # `official` matches the tsunami flag of USGS, `possible` is the site's own
        # estimate, which can be there before an official statement is.
        "alert_tsunami": isinstance(tsunami, dict)
        and bool(tsunami.get("official") or tsunami.get("possible")),
        "usgs_code": usgs,
    }
