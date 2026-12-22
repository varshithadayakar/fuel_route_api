# Fuel Route API (Django)

Given a **start** and **finish** location in the USA, the API returns

* the driving route (GeoJSON) and a **map link** (interactive Leaflet page),
* the **cost-optimal fuel stops** along the way (vehicle range 500 mi, so long trips need several),
* the **total money spent on fuel** (10 mpg).

Built with Django 6.1 + Django REST Framework. Routing: **OSRM** (free, no key). Fuel prices: the supplied CSV.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_stations        # imports data/fuel-prices-for-be-assessment.csv
python manage.py runserver
```

```bash
curl "http://localhost:8000/api/route/?start=New%20York,%20NY&finish=Los%20Angeles,%20CA"
```

Open the `map_url` from the response in a browser for the map. Run the tests with `python manage.py test`.

## API

`GET /api/route/?start=...&finish=...` (or `POST` with JSON `{"start": "...", "finish": "..."}`)

| param | description |
|---|---|
| `start`, `finish` | `City, ST` (resolved offline, **no external call**), a street address (Nominatim), or `lat,lon` |
| `corridor_miles` | optional, 1–100. How far from the route a station may be (default 10, auto-widens if the route is otherwise undrivable) |

Response (see `docs/sample_response.json`): `route` (distance, duration, GeoJSON geometry), `fuel_stops[]`
(name, address, price/gal, route mile, gallons bought, cost, lat/lon), `fuel_summary.total_fuel_cost_usd`,
`map_url`, and `meta` (`map_api_calls`, `elapsed_ms`, `cached`).

Errors: `400` bad/unknown/non-US location, `422` no station within range on part of the route, `502` routing service down.

## How it works (and why it is fast)

1. **Locations** - `City, ST` inputs are resolved from an offline gazetteer, so they cost **zero** API calls.
2. **One routing call** - a single OSRM request returns the route geometry + distance. Typical total: **1 external call** (3 at most if both inputs are free-text addresses).
3. **Stations on the route** - ~6.6k stations are held in memory with their 3-D coordinates; a KD-tree over the (densified) route finds stations within the corridor and their position along the route in milliseconds (no per-request DB queries, no per-station API calls).
4. **Optimal stops** - exact greedy algorithm for the single-route refuelling problem (`routing/planner.py`): buy just enough to reach a cheaper station if one is in range, otherwise fill up and go to the cheapest station in range. Verified against an exhaustive DP on 250 random instances (`tests/test_planner.py`).
5. **Caching** - full results are cached, so a repeat request makes 0 external calls (~0.2 ms).

Measured locally on the real data set (routing call stubbed): 4-10 ms to plan a 1,000-3,000 mile trip, ~0.2 ms when cached. In production the latency is dominated by the single OSRM round-trip.

## Assumptions (please read)

* **The CSV has no coordinates.** Stations are placed at the centroid of their city (offline US gazetteer; 6,626/6,626 US stations placed). That is why the default corridor is 10 miles and why each stop carries `location_precision: city-centroid`. Swapping in street-level geocoding only touches `load_stations`.
* The vehicle **starts with a full tank** (the first 500 miles are not billed) and arrives with ~0 fuel. Total cost = fuel bought at the listed stations.
* Duplicate OPIS IDs in the CSV (name variants) are collapsed to the cheapest listing; the 620 Canadian rows are ignored (USA only).
* **Practical tuning** (`config/settings.py`): prices within **$0.05/gal** count as equal and stops buying **< 5 gal** are dropped when that is cheaper once a stop is valued at ~$5. On the demo routes this cut stops by 25-40% (NYC-LA 12 -> 9, Seattle-Miami 18 -> 11) for +0.07-0.3% cost. Set `PRICE_TOLERANCE=0 MIN_PURCHASE_GALLONS=0` for the strict mathematical optimum.
* The public OSRM demo server is rate-limited; set `OSRM_BASE_URL` to a self-hosted instance for production.

## Layout

```
config/            settings, urls
routing/planner.py     fuel-stop optimiser (pure python, unit tested)
routing/geo.py         polyline decode, route densify, KD-tree matching
routing/clients.py     OSRM + Nominatim clients, call counting
routing/gazetteer.py   offline city lookup
routing/services.py    request orchestration + caching
routing/views.py       DRF endpoint + map page
routing/management/commands/load_stations.py
docs/                  sample response, Postman collection, offline demo
```
