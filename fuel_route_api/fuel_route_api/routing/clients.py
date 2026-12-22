"""Thin clients for the free map services.

Routing : OSRM (open-source routing machine, public demo server, no API key).
Geocode : Nominatim (OpenStreetMap) - only used for inputs that the offline
          gazetteer cannot resolve (street addresses, unusual place names).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import requests
from django.conf import settings

from . import gazetteer
from .geo import decode_polyline

METERS_PER_MILE = 1609.344

# Rough bounding box of the 50 states (incl. Alaska / Hawaii).
_US_BOX = (18.0, 72.0, -180.0, -66.0)


class LocationError(Exception):
    """The start / finish input could not be resolved to a US location."""


class RoutingError(Exception):
    """The routing service failed or found no drivable route."""


@dataclass
class Location:
    lat: float
    lon: float
    label: str
    source: str  # "coordinates" | "gazetteer" | "nominatim"


@dataclass
class RouteResult:
    distance_miles: float
    duration_hours: float
    points: np.ndarray  # (n, 2) lat, lon


def _cfg():
    return settings.FUEL_ROUTE


def _in_us(lat, lon):
    return _US_BOX[0] <= lat <= _US_BOX[1] and _US_BOX[2] <= lon <= _US_BOX[3]


_COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


class Geocoder:
    """Resolves user input to a Location, counting external calls made."""

    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.external_calls = 0

    def resolve(self, text: str) -> Location:
        text = (text or "").strip()
        if not text:
            raise LocationError("Location is empty")

        m = _COORD_RE.match(text)
        if m:
            lat, lon = float(m[1]), float(m[2])
            if not _in_us(lat, lon):
                raise LocationError(f"Coordinates '{text}' are outside the USA")
            return Location(lat, lon, f"{lat:.4f}, {lon:.4f}", "coordinates")

        hit = gazetteer.lookup_text(text)
        if hit:
            return Location(hit[0], hit[1], hit[2], "gazetteer")

        return self._nominatim(text)

    def _nominatim(self, text: str) -> Location:
        cfg = _cfg()
        self.external_calls += 1
        try:
            resp = self.session.get(
                cfg["NOMINATIM_URL"],
                params={"q": text, "format": "jsonv2", "countrycodes": "us", "limit": 1},
                headers={"User-Agent": cfg["USER_AGENT"]},
                timeout=cfg["HTTP_TIMEOUT"],
            )
            resp.raise_for_status()
            results = resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise LocationError(f"Could not geocode '{text}' ({type(exc).__name__})") from exc
        if not results:
            raise LocationError(f"Could not find '{text}' in the USA")
        lat, lon = float(results[0]["lat"]), float(results[0]["lon"])
        if not _in_us(lat, lon):
            raise LocationError(f"'{text}' is not in the USA")
        return Location(lat, lon, results[0].get("display_name", text)[:120], "nominatim")


class OSRMClient:
    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.external_calls = 0

    def route(self, start: Location, end: Location) -> RouteResult:
        cfg = _cfg()
        url = (
            f"{cfg['OSRM_BASE_URL']}/route/v1/driving/"
            f"{start.lon:.6f},{start.lat:.6f};{end.lon:.6f},{end.lat:.6f}"
        )
        self.external_calls += 1
        try:
            resp = self.session.get(
                url,
                params={"overview": "simplified", "geometries": "polyline", "steps": "false"},
                headers={"User-Agent": cfg["USER_AGENT"]},
                timeout=cfg["HTTP_TIMEOUT"],
            )
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise RoutingError(f"Routing service unavailable ({type(exc).__name__})") from exc
        if data.get("code") != "Ok" or not data.get("routes"):
            raise RoutingError(data.get("message") or f"No drivable route found ({data.get('code')})")
        best = data["routes"][0]
        return RouteResult(
            distance_miles=best["distance"] / METERS_PER_MILE,
            duration_hours=best["duration"] / 3600,
            points=decode_polyline(best["geometry"]),
        )
