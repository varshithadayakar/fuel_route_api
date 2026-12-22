"""Offline demo: runs the real pipeline on the real station data, substituting a
waypoint polyline for the single OSRM call (useful when the public OSRM server
is unreachable). Usage: python manage.py shell < docs/demo_offline.py"""
import json, time
from unittest import mock
import numpy as np
from routing import gazetteer
from routing.clients import RouteResult
from routing.geo import haversine_miles
from routing.services import plan_trip
from django.core.cache import cache

def via(*cities):
    pts = []
    for c in cities:
        lat, lon, _ = gazetteer.lookup_text(c)
        pts.append((lat, lon))
    dense = []
    for (a, b) in zip(pts, pts[1:]):
        n = 60
        dense += [(a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t) for t in np.linspace(0, 1, n, endpoint=False)]
    dense.append(pts[-1])
    arr = np.array(dense)
    d = float(haversine_miles(arr[:-1,0], arr[:-1,1], arr[1:,0], arr[1:,1]).sum()) * 1.12
    return RouteResult(d, d/62, arr)

TRIPS = {
  ("New York, NY", "Los Angeles, CA"): ["New York, NY","Pittsburgh, PA","Columbus, OH","Indianapolis, IN","St. Louis, MO","Oklahoma City, OK","Albuquerque, NM","Phoenix, AZ","Los Angeles, CA"],
  ("Chicago, IL", "Dallas, TX"): ["Chicago, IL","St. Louis, MO","Tulsa, OK","Dallas, TX"],
  ("Seattle, WA", "Miami, FL"): ["Seattle, WA","Boise, ID","Denver, CO","Kansas City, MO","Nashville, TN","Atlanta, GA","Miami, FL"],
}
for (s, f), way in TRIPS.items():
    cache.clear()
    with mock.patch("routing.clients.OSRMClient.route", return_value=via(*way)):
        t = time.perf_counter(); r = plan_trip(s, f); ms = (time.perf_counter()-t)*1000
    print(f"\n=== {s} -> {f}: {r['route']['distance_miles']} mi | {len(r['fuel_stops'])} stops | "
          f"${r['fuel_summary']['total_fuel_cost_usd']} | {ms:.0f} ms (incl. first-call overhead)")
    for st in r["fuel_stops"]:
        print(f"  mile {st['route_mile']:>7} {st['name'][:28]:<28} {st['city']:<16}{st['state']} ${st['price_per_gallon']:.3f}  buy {st['gallons_purchased']:>6} gal = ${st['cost_usd']:>7}  (off-route {st['miles_off_route']} mi)")
    print("  corridor used:", r["fuel_summary"]["assumptions"]["station_search_corridor_miles"], "mi")
    with mock.patch("routing.clients.OSRMClient.route", return_value=via(*way)):
        t = time.perf_counter(); cache.clear(); plan_trip(s, f); print(f"  warm (stations indexed) latency: {(time.perf_counter()-t)*1000:.0f} ms")
        t = time.perf_counter(); plan_trip(s, f); print(f"  cached latency: {(time.perf_counter()-t)*1000:.2f} ms")
