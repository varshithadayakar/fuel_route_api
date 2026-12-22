import numpy as np
from django.core.cache import cache
from django.test import TestCase
from unittest import mock

from routing.clients import LocationError, Location, RouteResult, RoutingError
from routing.geo import haversine_miles
from routing.models import FuelStation
from routing.stations import reset_index

A, B = (41.88, -87.63), (34.05, -118.24)  # Chicago -> Los Angeles


def straight_route(a, b, n=400):
    lats, lons = np.linspace(a[0], b[0], n), np.linspace(a[1], b[1], n)
    pts = np.column_stack((lats, lons))
    dist = float(haversine_miles(pts[:-1, 0], pts[:-1, 1], pts[1:, 0], pts[1:, 1]).sum()) * 1.1
    return RouteResult(dist, dist / 60, pts)


class ApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # stations every ~150 miles along the straight line, alternating prices
        for k, t in enumerate(np.linspace(0.02, 0.98, 14)):
            FuelStation.objects.create(
                opis_id=k + 1, name=f"STOP {k}", address="I-80", city="Town", state="NE", rack_id=1,
                retail_price=f"{3.0 + (k % 4) * 0.4:.3f}",
                latitude=A[0] + t * (B[0] - A[0]), longitude=A[1] + t * (B[1] - A[1]))

    def setUp(self):
        cache.clear()
        reset_index()

    def _get(self, **params):
        with mock.patch("routing.clients.OSRMClient.route", side_effect=lambda s, e: straight_route(
                (s.lat, s.lon), (e.lat, e.lon))) as m:
            resp = self.client.get("/api/route/", params)
        return resp, m

    def test_happy_path(self):
        resp, osrm = self._get(start="Chicago, IL", finish="Los Angeles, CA")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(osrm.call_count, 1)
        self.assertEqual(body["meta"]["map_api_calls"], 0 + 0)  # mock bypasses counters; places are offline
        self.assertGreater(len(body["fuel_stops"]), 1)
        self.assertEqual(body["route"]["geometry"]["type"], "LineString")
        summed = sum(s["cost_usd"] for s in body["fuel_stops"])
        self.assertAlmostEqual(summed, body["fuel_summary"]["total_fuel_cost_usd"], delta=0.05 * len(body["fuel_stops"]))
        gallons = sum(s["gallons_purchased"] for s in body["fuel_stops"])
        # starts full (50 gal), so purchased fuel = trip fuel - starting tank (arrival at end with ~0)
        self.assertAlmostEqual(gallons, body["fuel_summary"]["trip_gallons_needed"] - 50, delta=0.2)
        # never more than 500 miles between consecutive fills
        marks = [0] + [s["route_mile"] for s in body["fuel_stops"]] + [body["route"]["distance_miles"]]
        self.assertTrue(all(b - a <= 500.01 for a, b in zip(marks, marks[1:])))
        self.assertIn("/api/map/?", body["map_url"])

    def test_second_call_is_served_from_cache(self):
        self._get(start="Chicago, IL", finish="Los Angeles, CA")
        resp, osrm = self._get(start="chicago, il", finish="Los Angeles,  CA")
        self.assertEqual(osrm.call_count, 0)
        self.assertTrue(resp.json()["meta"]["cached"])

    def test_map_page_renders(self):
        self._get(start="Chicago, IL", finish="Los Angeles, CA")  # warm cache
        resp = self.client.get("/api/map/", {"start": "Chicago, IL", "finish": "Los Angeles, CA"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "leaflet")

    def test_validation_errors(self):
        self.assertEqual(self.client.get("/api/route/", {"start": "Chicago, IL"}).status_code, 400)

    def test_unknown_location_is_400(self):
        with mock.patch("routing.clients.Geocoder._nominatim", side_effect=LocationError("nope")):
            resp = self.client.get("/api/route/", {"start": "Atlantis", "finish": "Chicago, IL"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["error"], "location_not_found")

    def test_outside_usa_coordinates_rejected(self):
        resp = self.client.get("/api/route/", {"start": "51.5,-0.12", "finish": "Chicago, IL"})  # London
        self.assertEqual(resp.status_code, 400)

    def test_routing_outage_is_502(self):
        with mock.patch("routing.clients.OSRMClient.route", side_effect=RoutingError("down")):
            resp = self.client.get("/api/route/", {"start": "Chicago, IL", "finish": "Denver, CO"})
        self.assertEqual(resp.status_code, 502)

    def test_gap_without_stations_is_422(self):
        FuelStation.objects.all().delete()
        FuelStation.objects.create(opis_id=1, name="LONELY", address="x", city="Town", state="NE",
                                   retail_price="3.5", latitude=41.0, longitude=-90.0)
        reset_index()
        resp, _ = self._get(start="Chicago, IL", finish="Los Angeles, CA")
        self.assertEqual(resp.status_code, 422)

    def test_trip_within_one_tank_has_no_stops(self):
        resp, _ = self._get(start="Chicago, IL", finish="Omaha, NE")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["fuel_stops"], [])
        self.assertEqual(resp.json()["fuel_summary"]["total_fuel_cost_usd"], 0)
