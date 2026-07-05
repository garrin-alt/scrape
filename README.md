# Riftbound Event Scraper

Scrapes event listings, pairings, and standings from the public API behind
https://locator.riftbound.uvsgames.com/. The site's frontend fetches all of
its data from `https://api.riftbound.uvsgames.com`, and the read-only
endpoints (event search, event detail, round pairings, round standings) work
without authentication, so this talks to that API directly instead of driving
a browser.

## Install

```
pip install -r requirements.txt
```

## Usage

Find Riftbound events near a location:

```
python -m riftbound_scraper search --city "Abu Dhabi" --radius 50
python -m riftbound_scraper search --lat 24.4539 --lon 54.3773 --radius 50
```

Show an event's rounds (and their round ids, needed below):

```
python -m riftbound_scraper event 315067
```

Show pairings or standings for a specific round:

```
python -m riftbound_scraper pairings 307875
python -m riftbound_scraper standings 307875
```

Get pairings + standings for an event in one shot (defaults to the latest
completed round):

```
python -m riftbound_scraper report 315067
python -m riftbound_scraper report 315067 --round 3
```

Add `--json` to any command for raw machine-readable output.

Export pairings + standings for *every* event near a location (every round of
every event) to CSV in one go:

```
python -m riftbound_scraper export-csv --city "Abu Dhabi" --radius 50 --out-dir output
```

Writes `output/pairings.csv` and `output/standings.csv` (filenames
configurable via `--pairings-file`/`--standings-file`). One row per
match/standing per round per event, tagged with `event_id`/`event_name` so
they can be filtered or joined back together.

## How it works

- `GET /api/v2/events/` — search, filtered by `game_slug=riftbound`,
  `latitude`/`longitude`/`num_miles`. Note: the API's `search`/`city`/`address`
  query params are accepted but silently ignored — only the lat/lon/radius
  filter actually works, which is why `search --city` resolves a small
  built-in city table (`riftbound_scraper/cities.py`) to coordinates rather
  than sending the name as a text query. Pass `--lat`/`--lon` for any other
  location.
- `GET /api/v2/events/{id}/` — event detail, including each tournament
  phase's rounds (id, status, whether pairings/standings have been
  generated).
- `GET /api/v2/tournament-rounds/{round_id}/matches/paginated/` — pairings
  for a round (table numbers, players, game score).
- `GET /api/v2/tournament-rounds/{round_id}/standings/` — full standings
  after a round (rank, record, match points, OMW%/GW%).

`riftbound_scraper/client.py` has the `RiftboundClient` class if you want to
use this as a library instead of the CLI.
