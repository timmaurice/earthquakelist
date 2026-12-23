"""Diagnostics support for the Earthquake List integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .coordinator import EarthquakeConfigEntry
from .sensor import _earthquake_to_dict

# Most people monitor the town they live in, and the file is made to be attached to a
# public issue. So everything that names the place goes, and everything that locates a
# quake next to it: `max_distance` turns quake positions into a circle around the place.
TO_REDACT = {
    # Config entry; `country_code` is only in entries created by older versions.
    "title",
    "unique_id",
    "geo_id",
    "place",
    "display_name",
    "country_code",
    # Earthquakes (`place` as well)
    "id",
    "usgs_code",
    "location",
    "latitude",
    "longitude",
    "distance_km",
    "direction",
    "local_timezone",
    "local_timezone_short",
    "news_link",
    "news_title",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EarthquakeConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry.

    A bug report about a stale or empty sensor needs the filter, the state of the
    last poll and which fields the quakes came with. Redacted fields stay visible as
    such, so a missing one can still be told apart.
    """
    # Home Assistant offers the download for an entry that failed to set up too,
    # and runtime_data is only assigned once setup succeeds.
    coordinator = getattr(entry, "runtime_data", None)

    diagnostics: dict[str, Any] = {
        "entry": {
            "title": entry.title,
            "unique_id": entry.unique_id,
            "version": entry.version,
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
    }

    if coordinator is None:
        diagnostics["coordinator"] = None
        return async_redact_data(diagnostics, TO_REDACT)

    earthquakes = coordinator.data or []
    diagnostics["coordinator"] = {
        "last_update_success": coordinator.last_update_success,
        "update_interval": str(coordinator.update_interval),
        "earthquake_count": len(earthquakes),
        "earthquakes": [_earthquake_to_dict(quake) for quake in earthquakes],
    }
    return async_redact_data(diagnostics, TO_REDACT)
