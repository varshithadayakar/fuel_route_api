# Loom walkthrough (target 4:30 - limit 5:00)

**0:00 - Intro (20s)** "Hi, I'm <name>. This is my Django solution for the fuel-route assessment: give it a start and finish in the USA and it returns the route, the cheapest fuel stops for a 500-mile range, and the total fuel cost at 10 mpg."

**0:20 - Demo in Postman (90s)**
1. `GET /api/route/?start=New York, NY&finish=Los Angeles, CA`. Point out: `route.distance_miles`, `fuel_stops` (price, gallons, cost, route mile), `fuel_summary.total_fuel_cost_usd`, and `meta.map_api_calls` = **1** with `elapsed_ms`.
2. Re-send the same request: `cached: true`, 0 API calls.
3. Open `map_url` in the browser: route, numbered fuel stops, summary panel.
4. Show an error: outside-USA coordinates -> clear 400.

**1:50 - Code overview (2m 30s)**
* `services.py` - the flow: resolve places (offline gazetteer, no call) -> **one OSRM call** -> match stations -> plan -> cache.
* `geo.py` - densify route + KD-tree on unit-sphere coordinates: finds stations in the corridor and their mile marker in milliseconds, accurate coast to coast.
* `planner.py` - the optimiser: buy just enough to reach a cheaper station, else fill up and move to the cheapest in range. Show `tests/test_planner.py`: compared against an exhaustive search on 250 random cases.
* `load_stations` - the CSV has no coordinates, so I place stations by city centroid (offline), dedupe by OPIS id, drop Canadian rows.

**4:20 - Trade-offs (30s)** "Assumptions are in the README: full tank at the start, city-level station positions, small price tolerance to avoid token 1-gallon stops. With more time: street-level geocoding and a self-hosted OSRM. Thanks for watching."
