"""Orchestrates one trip: resolve places -> ONE routing call -> match stations
-> optimise fuel stops -> build the response payload."""
from __future__ import annotations

import hashlib
import time

from django.conf import settings
from django.core.cache import cache

from .clients import Geocoder, OSRMClient
from .geo import decimate_for_display, densify, match_to_route
from .planner import Candidate, InfeasibleRoute, plan_fuel_stops, total_cost
from .stations import get_index


class NoStationData(Exception):
    pass


def _cache_key(start: str, finish: str, corridor) -> str:
    raw = f"{' '.join(start.lower().split())}|{' '.join(finish.lower().split())}|{corridor}"
    return "trip:" + hashlib.sha1(raw.encode()).hexdigest()


def plan_trip(start: str, finish: str, corridor_miles: float | None = None,
              geocoder: Geocoder | None = None, osrm: OSRMClient | None = None) -> dict:
    cfg = settings.FUEL_ROUTE
    key = _cache_key(start, finish, corridor_miles)
    cached = cache.get(key)
    if cached is not None:
        return {**cached, "meta": {**cached["meta"], "cached": True, "map_api_calls": 0, "elapsed_ms": 0}}

    t0 = time.perf_counter()
    geocoder, osrm = geocoder or Geocoder(), osrm or OSRMClient()
    origin, dest = geocoder.resolve(start), geocoder.resolve(finish)
    route = osrm.route(origin, dest)  # <- the single routing call

    index = get_index()
    if len(index) == 0:
        raise NoStationData("No fuel stations loaded. Run: python manage.py load_stations")

    dense = densify(route.points)
    scale = route.distance_miles / dense.length if dense.length else 1.0
    rng, mpg = cfg["VEHICLE_RANGE_MILES"], cfg["VEHICLE_MPG"]
    start_fuel = cfg["START_FUEL_MILES"]

    corridors = [corridor_miles] if corridor_miles else [cfg["CORRIDOR_MILES"], *cfg["CORRIDOR_FALLBACK_MILES"]]
    plan, used_corridor, last_error = None, None, None
    for corridor in corridors:
        idx, along, off = match_to_route(dense, index.xyz, corridor, scale)
        cands = [Candidate(int(i), float(min(a, route.distance_miles)), float(index.price[i]))
                 for i, a in zip(idx, along)]
        try:
            plan = plan_fuel_stops(cands, route.distance_miles, rng, mpg, start_fuel,
                                   cfg["PRICE_TOLERANCE"], cfg["MIN_PURCHASE_GALLONS"])
            used_corridor = corridor
            off_by_station = dict(zip(idx.tolist(), off.tolist()))
            break
        except InfeasibleRoute as exc:
            last_error = exc
    if plan is None:
        raise last_error

    stops = []
    for p in plan:
        i = p.candidate.key
        name, address, city, state = index.meta[i]
        stops.append({
            "station_id": int(index.ids[i]),
            "name": name, "address": address, "city": city, "state": state,
            "latitude": round(float(index.lat[i]), 5), "longitude": round(float(index.lon[i]), 5),
            "location_precision": "city-centroid",
            "price_per_gallon": round(p.candidate.price, 3),
            "route_mile": round(p.candidate.mile, 1),
            "miles_off_route": round(off_by_station[i], 1),
            "fuel_on_arrival_gallons": round(p.arrival_fuel_miles / mpg, 2),
            "gallons_purchased": round(p.gallons, 2),
            "cost_usd": round(p.cost, 2),
        })

    geometry = decimate_for_display(route.points)
    payload = {
        "start": {"query": start, "label": origin.label, "latitude": origin.lat, "longitude": origin.lon},
        "finish": {"query": finish, "label": dest.label, "latitude": dest.lat, "longitude": dest.lon},
        "route": {
            "distance_miles": round(route.distance_miles, 1),
            "duration_hours": round(route.duration_hours, 2),
            "geometry": {"type": "LineString", "coordinates": [[round(lo, 5), round(la, 5)] for la, lo in geometry]},
        },
        "fuel_stops": stops,
        "fuel_summary": {
            "total_fuel_cost_usd": round(total_cost(plan), 2),
            "total_gallons_purchased": round(sum(p.gallons for p in plan), 2),
            "trip_gallons_needed": round(route.distance_miles / mpg, 2),
            "assumptions": {
                "vehicle_range_miles": rng, "miles_per_gallon": mpg,
                "starts_with_full_tank": start_fuel >= rng,
                "starting_fuel_is_billed": False,
                "station_search_corridor_miles": used_corridor,
                "price_tolerance_per_gallon": cfg["PRICE_TOLERANCE"],
                "min_purchase_gallons_per_stop": cfg["MIN_PURCHASE_GALLONS"],
            },
        },
        "meta": {
            "cached": False,
            "map_api_calls": geocoder.external_calls + osrm.external_calls,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000),
        },
    }
    cache.set(key, payload, cfg["CACHE_SECONDS"])
    return payload
