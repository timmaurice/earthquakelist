"""What a release ships, and what it declares to HACS."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.earthquakelist import CARD_URL_BASE, async_setup

ROOT = Path(__file__).resolve().parent.parent
INTEGRATION = ROOT / "custom_components" / "earthquakelist"


def test_the_integration_folder_ships_no_tests():
    """The release workflow zips custom_components/earthquakelist as a whole.

    Tests and fixtures used to live in there and reached every user who
    installed the integration. They belong in tests/ at the repo root.
    """
    assert not (INTEGRATION / "tests").exists()
    assert not list(INTEGRATION.rglob("test_*.py"))


def test_hacs_declares_the_core_ci_tests_against():
    """HACS offers the integration to every core at or above this minimum.

    CI resolves and exercises only the current core and fails below
    MINIMUM_CORE, so anything older would be a promise nobody verifies.
    """
    hacs = json.loads((ROOT / "hacs.json").read_text())
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text()
    ci_minimum = re.search(r"MINIMUM_CORE: '([^']+)'", workflow)

    assert ci_minimum, "tests.yml no longer sets MINIMUM_CORE"
    assert hacs.get("homeassistant") == ci_minimum.group(1)


async def test_every_bundle_is_served_and_in_the_release_zip():
    """The card imports MapLibre from a second file next to it.

    A bundle that is not registered as a static path is a 404, and an empty map.
    """
    bundles = {path.name for path in INTEGRATION.glob("*.js")}
    hass = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    integration = SimpleNamespace(version="1.0.0")
    with patch(
        "homeassistant.loader.async_get_integration", AsyncMock(return_value=integration)
    ):
        assert await async_setup(hass, {})

    served = hass.http.async_register_static_paths.call_args.args[0]
    assert {config.url_path for config in served} == {
        f"{CARD_URL_BASE}/{name}" for name in bundles
    }
    assert all(config.cache_headers for config in served)

    release = (ROOT / ".github" / "workflows" / "release.yml").read_text()
    required = release.split("ZIP_REQUIRED: |")[1].split("\n\n")[0].split()
    assert bundles <= set(required)

    # The browser keeps both files for a month, so the import carries the version too.
    version = json.loads((ROOT / "package.json").read_text())["version"]
    card = (INTEGRATION / "earthquakelist-card.js").read_text()
    assert f'import("./earthquakelist-maplibre.js?v={version}")' in card
