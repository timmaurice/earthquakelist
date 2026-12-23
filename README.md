# Earthquake List Integration for Home Assistant

[![Marketplace / HACS](https://img.shields.io/badge/Marketplace%20%2F%20HACS-Default-41BDF5.svg?style=flat-square)](https://hacs.xyz/docs/marketplace/)
![GitHub release (latest by date)](https://img.shields.io/github/v/release/timmaurice/earthquakelist?style=flat-square)
[![GH-downloads](https://img.shields.io/github/downloads/timmaurice/earthquakelist/total?style=flat-square)](https://github.com/timmaurice/earthquakelist/releases)
[![GH-last-commit](https://img.shields.io/github/last-commit/timmaurice/earthquakelist.svg?style=flat-square)](https://github.com/timmaurice/earthquakelist/commits/main)
[![GH-code-size](https://img.shields.io/github/languages/code-size/timmaurice/earthquakelist.svg?style=flat-square)](https://github.com/timmaurice/earthquakelist)
![GitHub](https://img.shields.io/github/license/timmaurice/earthquakelist?style=flat-square)

This custom integration for Home Assistant fetches earthquake data directly from [earthquakelist.org](https://earthquakelist.org). **It comes bundled with a Lovelace card** to visualize it — no separate frontend install needed.

<img src="https://raw.githubusercontent.com/timmaurice/earthquakelist/main/image.png" alt="Earthquake List Lovelace card monitoring Taiwan: a magnitude badge for a M6.6 near Yilan with distance, depth, offshore and felt-report details, a tsunami-possible badge and a news link, a map whose open marker popup repeats those details, and a list of previous earthquakes marked with impact-level and tsunami icons" width="420">

## Features

- **Global Coverage**: Monitor any place, region or country listed on earthquakelist.org.
- **Configurable Filter**: Set a minimum magnitude and maximum distance to determine which earthquakes match.
- **Detailed Attributes**: Location, time, depth, distance & direction from the monitored point, tsunami and USGS impact-level flags, whether the epicenter was offshore, felt reports, Mercalli intensity, significance, the USGS reference code, related news coverage, and up to 10 recent matching earthquakes.
- **Device per Location**: Creates a dedicated device in Home Assistant for each monitored location.
- **Bundled Lovelace Card**: Magnitude badge, tsunami and USGS impact-level badges, a MapLibre GL map with magnitude-colored markers and detail popups, and a previous-earthquakes list — configurable per place via a GUI editor.
- **Private by default**: the map's tiles are served through Home Assistant itself where possible, so your location is not sent to a third party — see [Map tile privacy](#map-tile-privacy).
- **Localization**: English, German, Spanish, Indonesian, Japanese and Chinese out of the box.

## Localization

Both the integration (config flow, entity names) and the Lovelace card are available in the following languages:

- English
- German
- Spanish (`es`, plus a Latin American variant `es-419`)
- Indonesian
- Japanese
- Chinese (Simplified `zh-Hans`, and Traditional `zh-Hant` for Taiwan)

The non-English translations beyond German were machine-generated — corrections from native speakers are very welcome.

<details>
<summary>Contributing Translations</summary>

This repo has two separate translation sets, both need updating for a new language:

1.  **Integration** (config flow, entity names): in `custom_components/earthquakelist/translations`, copy `en.json` and rename it to your language code (e.g., `fr.json` for French). Home Assistant picks up new translation files automatically — no code changes needed.
2.  **Lovelace card** (editor, card UI): in `frontend/src/translation`, copy `en.json` and rename it to your language code, then import the new file in `frontend/src/localize.ts` and add it to the `translations` object.

Translate all the values in both new files and submit a pull request with your changes.

</details>

## Installation

<!-- ha-marketplace:exclude-start -->

### Marketplace or HACS (Recommended)

This integration is in the default catalog. From Home Assistant 2026.11, find it under **Settings** → **Marketplace**; on earlier versions, in the [Home Assistant Community Store (HACS)](https://hacs.xyz/). The button opens it in whichever of the two your Home Assistant has:

<a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=timmaurice&repository=earthquakelist&category=integration" target="_blank" rel="noreferrer noopener"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open this repository in the Marketplace or HACS of your Home Assistant instance." /></a>

<!-- ha-marketplace:exclude-end -->

After installing from HACS, restart Home Assistant. The Marketplace sets up a new integration without a restart.

<!-- ha-marketplace:exclude-start -->

<details>
<summary>Manual Installation</summary>

1.  Using the tool of your choice, copy the `earthquakelist` folder from `custom_components` in this repository into your Home Assistant's `custom_components` directory.
2.  Restart Home Assistant.

</details>

<!-- ha-marketplace:exclude-end -->

## Configuration

Configuration is done entirely through the Home Assistant UI:

1.  Navigate to **Settings > Devices & Services**.
2.  Click **Add Integration** and search for "Earthquake List".
3.  Search for the place, region or country you want to monitor and select it from the results.
4.  Set the minimum magnitude and maximum distance (in km) used to determine the latest matching earthquake.

These filter values can be changed at any time via the integration's **Configure** option.

## Created Sensors

For each configured location, a device with a single **Latest Earthquake** sensor is created (entity ID `sensor.earthquakelist_<location>_latest_earthquake`). Its state is the magnitude of the latest earthquake matching the configured filter (e.g. `3.5`), with the following attributes:

| Attribute                                 | Description                                                                                                                                                  |
| :---------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `place` / `location`                      | Nearest named place, and the API's human-readable location description.                                                                                      |
| `time`                                    | UTC timestamp of the earthquake.                                                                                                                             |
| `depth_km`                                | Depth of the earthquake, in kilometers.                                                                                                                      |
| `distance_km` / `direction`               | Distance and compass direction from the monitored point (e.g. `45`, `N`).                                                                                    |
| `latitude` / `longitude`                  | Coordinates of the earthquake.                                                                                                                               |
| `alert_level`                             | USGS PAGER _impact_ level (`green`/`yellow`/`orange`/`red`), if one was issued. Distinct from a tsunami alert; `green` means no significant impact expected. |
| `alert_tsunami`                           | USGS flags this for large earthquakes in oceanic regions. Per USGS it does not indicate that a tsunami did or will occur, so the card labels it "possible".  |
| `mmi`                                     | Modified Mercalli Intensity — reported shaking severity, if available.                                                                                       |
| `felt`                                    | Number of "did you feel it?" reports.                                                                                                                        |
| `significance`                            | USGS significance score (a rough combined measure of magnitude, impact, and recency).                                                                        |
| `usgs_code`                               | USGS event reference code.                                                                                                                                   |
| `news_link` / `news_title`                | Link and headline of related news coverage, if any exists.                                                                                                   |
| `offshore`                                | Whether the earthquake's epicenter was offshore.                                                                                                             |
| `local_timezone` / `local_timezone_short` | IANA timezone name and short label (e.g. `Europe/Athens`, `Athens`) for the earthquake's location.                                                           |
| `monitored_place`                         | Display name of the configured location.                                                                                                                     |
| `min_magnitude` / `max_distance`          | The currently configured filter values.                                                                                                                      |
| `earthquakes`                             | List of up to 10 recent matches — powers the Lovelace card's map and list.                                                                                   |

## Lovelace Card

Add a card to any dashboard and select **Earthquake List Card**, or add it via YAML:

```yaml
type: custom:earthquakelist-card
title: Monitored Earthquakes
show_map: true
show_list: true
max_list_items: 5
places:
  - sensor.earthquakelist_corfu_latest_earthquake
  - sensor.earthquakelist_japan_latest_earthquake
```

| Option            | Type       | Default | Description                                                                                                                                                                                                                                                                          |
| ----------------- | ---------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `places`          | `string[]` | —       | Required. One `sensor.earthquakelist_*` entity per place.                                                                                                                                                                                                                            |
| `title`           | `string`   | —       | Optional card title.                                                                                                                                                                                                                                                                 |
| `show_map`        | `boolean`  | `true`  | Show the MapLibre GL map with magnitude-colored markers.                                                                                                                                                                                                                             |
| `max_map_markers` | `number`   | `10`    | Max. number of markers on the map. Independent of `max_list_items`, so the map can show more context than the list — set it to `max_list_items` + 1 to keep the two in step (the list excludes the latest earthquake, which is shown above it).                                      |
| `map_tile_source` | `string`   | `auto`  | Where the base map's tiles come from. `auto` uses Home Assistant's own `map_tiles` proxy when that integration is loaded (HA 2026.9+) and falls back to OpenFreeMap otherwise; `core` forces the proxy; `openfreemap` forces OpenFreeMap. See [Map tile privacy](#map-tile-privacy). |
| `map_theme_mode`  | `string`   | `auto`  | Whether the map uses its light or dark style. `auto` follows your Home Assistant theme; `light` and `dark` pin it regardless, for dashboards that stay on one look.                                                                                                                  |
| `map_lock`        | `boolean`  | `false` | Start with map interaction locked, so dragging across the map scrolls the dashboard instead of panning it — useful on touch screens. The lock button on the map switches this for the current view; markers stay clickable either way.                                               |
| `show_list`       | `boolean`  | `true`  | Show the previous-earthquakes list below the map.                                                                                                                                                                                                                                    |
| `max_list_items`  | `number`   | `5`     | Max. number of entries shown in the previous earthquakes list, up to `9`.                                                                                                                                                                                                            |

### Map tile privacy

The base map needs tiles, and fetching them means telling whoever serves them roughly where
you are looking — a bounding box around the monitored place, on every dashboard render.

Home Assistant 2026.9 added the `map_tiles` integration, which proxies OpenStreetMap tiles
through your own instance. When it is loaded, the card uses it by default and the tile
requests never leave your network. When it is not, the card falls back to
[OpenFreeMap](https://openfreemap.org/) as before.

`map_tile_source` decides this: `auto` (default) prefers the proxy and falls back, `core`
forces the proxy, `openfreemap` forces OpenFreeMap. If a forced proxy turns out to be
unavailable, the card still falls back rather than showing an empty map, and logs a single
warning.

The proxied map is drawn from vector tiles, using the same map styles Home Assistant ships for
its own map card — so labels stay sharp at every zoom level and dark mode is a genuine dark
map rather than a recoloured light one.

## Notifications

An [automation blueprint](blueprints/automation/timmaurice/earthquake_notify.yaml) is included to notify you whenever a monitored location reports a new earthquake, without writing any YAML. It triggers on a genuinely new match (not just a re-poll with the same result), names the strongest one when a single poll brings several, and optionally lets you require a higher minimum magnitude or restrict to tsunami/impact alerts only (a tsunami flag, or a `yellow`/`orange`/`red` impact level; `green` does not count).

<a href="https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftimmaurice%2Fearthquakelist%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Ftimmaurice%2Fearthquake_notify.yaml" target="_blank" rel="noreferrer noopener"><img src="https://my.home-assistant.io/badges/blueprint_import.svg" alt="Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled." /></a>

## Data Source

All data is provided by the public API behind [earthquakelist.org](https://earthquakelist.org). This integration is not affiliated with earthquakelist.org. Each configured location polls independently every 15 minutes.

<!-- ha-marketplace:exclude-start -->

## Development

<details>
<summary>To contribute to the development, you'll need to set up a build environment.</summary>

1.  **Clone the repository:**

    ```bash
    git clone https://github.com/timmaurice/earthquakelist.git
    cd earthquakelist
    ```

2.  **Install dependencies:**

    ```bash
    pip install -r requirements.txt -r requirements-test.txt
    npm ci
    ```

3.  **Run the backend tests:**

    ```bash
    PYTHONPATH=. pytest tests
    ```

4.  **Build the frontend card:**
    This command compiles `frontend/src/earthquakelist-card.ts` into `custom_components/earthquakelist/earthquakelist-card.js`, and MapLibre GL into `earthquakelist-maplibre.js` next to it, which the card loads when it shows a map. Commit both.

    ```bash
    npm run build
    ```

### Local Testing with Docker

To test your changes against a real Home Assistant instance without touching your production setup:

1.  Run `docker compose up -d` to start a local Home Assistant container with this integration mounted.
2.  Access Home Assistant at [http://localhost:8136](http://localhost:8136) (login `admin` / `password`) and complete onboarding if this is the first run.
3.  Add the "Earthquake List" integration and the `earthquakelist-card` to a dashboard to verify your changes.
4.  After editing Python files under `custom_components/earthquakelist/`, run `docker restart ha-earthquakelist-test` to pick up the changes (no rebuild needed).
5.  After editing frontend files, run `npm run build` first, then restart the container the same way.

When you're done, run `docker compose down` to stop the environment. Your configuration persists in the `config/` folder between runs.

#### End-to-end tests

From a fresh clone, `npm ci && npm run build && npm run test:e2e` is all it takes (Playwright's browser: `npx playwright install chromium`). The suite seeds `config/configuration.yaml`, starts the compose Home Assistant, onboards it (admin / password) if it is new, and runs against it. CI runs the same in `.github/workflows/e2e.yml`.

</details>

<!-- ha-marketplace:exclude-end -->

## Contributions

Contributions are welcome! If you find a bug or have a feature request, please open an issue on the GitHub repository.

---

For further assistance or to [report issues](https://github.com/timmaurice/earthquakelist/issues), please visit the [GitHub repository](https://github.com/timmaurice/earthquakelist).

## ☕ Support My Work

[<img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" height="30" />](https://www.buymeacoffee.com/timmaurice)
