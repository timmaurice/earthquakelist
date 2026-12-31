"""What the canary and the fixture refresh share: the requests and the fetching.

The fixtures (tests/fixtures) are answers of earthquakelist.org/api/v1 as they were
recorded. QUERIES says which request each one is the answer to, in the form
the integration sends it (custom_components/earthquakelist/api.py).
"""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.earthquakelist import api as api_module
from custom_components.earthquakelist.const import (
    API_URL,
    DEFAULT_USER_AGENT,
)

FIXTURES = ROOT / "tests" / "fixtures"

# fixture -> path and query. A place with its few quakes (the unit tests pin that
# one), and a country with plenty: the canary needs quakes to look at, and a
# country is what has them at any time.
QUERIES: dict[str, tuple[str, dict[str, str]]] = {
    "search_corfu.json": ("search", {"q": "Corfu"}),
    "search_greece.json": ("search", {"q": "Greece"}),
    "earthquakes_corfu.json": (
        "quakes",
        {"area": "place:2042", "list": "latest", "min": "3", "distance": "50"},
    ),
    "earthquakes_japan.json": (
        "quakes",
        {"area": "country:11", "list": "latest", "min": "3"},
    ),
}
# The list each path answers with.
LISTS = {"search": "results", "quakes": "quakes"}


class FetchError(Exception):
    """The API could not be reached; that says nothing about its format."""


class FormatError(Exception):
    """The API answered, but not with JSON."""


def keys(payload: dict[str, Any]) -> set[str]:
    """Return every key of a payload's records, nested ones as `a.b`."""
    found: set[str] = set()

    def walk(value: object, prefix: str) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                found.add(f"{prefix}{key}")
                walk(inner, f"{prefix}{key}.")
        elif isinstance(value, list):
            for inner in value:
                walk(inner, prefix)

    for name in LISTS.values():
        walk(payload.get(name), "")
    return found


def make_session() -> aiohttp.ClientSession:
    """Return a session that sends what the integration sends."""
    return aiohttp.ClientSession(
        headers={"User-Agent": DEFAULT_USER_AGENT},
        timeout=api_module.REQUEST_TIMEOUT,
    )


async def fetch(
    session: aiohttp.ClientSession, path: str, params: dict[str, str]
) -> Any:
    """Return the decoded answer of `path` to `params`."""
    try:
        async with session.get(f"{API_URL}{path}", params=params) as response:
            response.raise_for_status()
            body = await response.read()
            charset = response.get_encoding()
    except (aiohttp.ClientError, TimeoutError) as err:
        msg = f"{path} {params}: {err}"
        raise FetchError(msg) from err
    try:
        return json.loads(body.decode(charset))
    except ValueError as err:
        msg = f"{path} {params}: the answer is not JSON ({err}): {body[:80]!r}"
        raise FormatError(msg) from err


def api_over(session: aiohttp.ClientSession) -> api_module.EarthquakeListAPI:
    """Return the integration's own client, sending through `session`.

    The client asks Home Assistant for its shared session; here that is `session`.
    """
    api_module.async_get_clientsession = lambda _hass: session
    return api_module.EarthquakeListAPI(types.SimpleNamespace())  # type: ignore[arg-type]
