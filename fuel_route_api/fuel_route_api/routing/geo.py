"""Geometry helpers: polyline decoding, route densification, spatial matching.

Stations are matched to the route with a KD-tree over 3-D unit-sphere
coordinates, so distances are correct anywhere in the USA (no flat-earth
projection error on cross-country routes).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

EARTH_RADIUS_MI = 3958.7613


def haversine_miles(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * np.arcsin(np.sqrt(a))


def decode_polyline(encoded: str, precision: int = 5) -> np.ndarray:
    """Decode a Google/OSRM encoded polyline into an (n, 2) array of [lat, lon]."""
    factor = 10 ** precision
    coords, index, lat, lon = [], 0, 0, 0
    length = len(encoded)
    while index < length:
        for axis in (0, 1):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis == 0:
                lat += delta
            else:
                lon += delta
        coords.append((lat / factor, lon / factor))
    return np.array(coords, dtype=float)


def encode_polyline(points, precision: int = 5) -> str:
    """Inverse of decode_polyline (used by tests and the demo fixtures)."""
    factor = 10 ** precision
    out, prev_lat, prev_lon = [], 0, 0
    for lat, lon in points:
        ilat, ilon = round(lat * factor), round(lon * factor)
        for delta in (ilat - prev_lat, ilon - prev_lon):
            delta = ~(delta << 1) if delta < 0 else delta << 1
            while delta >= 0x20:
                out.append(chr((0x20 | (delta & 0x1F)) + 63))
                delta >>= 5
            out.append(chr(delta + 63))
        prev_lat, prev_lon = ilat, ilon
    return "".join(out)


def to_xyz(lat, lon) -> np.ndarray:
    lat, lon = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


def miles_to_chord(miles: float) -> float:
    return 2 * math.sin(miles / (2 * EARTH_RADIUS_MI))


def chord_to_miles(chord):
    return 2 * EARTH_RADIUS_MI * np.arcsin(np.clip(np.asarray(chord) / 2, 0, 1))


@dataclass
class DenseRoute:
    lat: np.ndarray
    lon: np.ndarray
    miles: np.ndarray  # cumulative distance from the start of the route
    tree: cKDTree

    @property
    def length(self) -> float:
        return float(self.miles[-1])


def densify(points: np.ndarray, step_miles: float = 0.5) -> DenseRoute:
    """Insert vertices so no two consecutive points are > step_miles apart."""
    if len(points) < 2:
        raise ValueError("A route needs at least two points")
    seg = haversine_miles(points[:-1, 0], points[:-1, 1], points[1:, 0], points[1:, 1])
    cum = np.concatenate(([0.0], np.cumsum(seg)))
    n = np.maximum(1, np.ceil(seg / step_miles)).astype(int)
    seg_idx = np.repeat(np.arange(len(seg)), n)
    offset = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    t = offset / np.repeat(n, n)
    lat = points[seg_idx, 0] + t * (points[seg_idx + 1, 0] - points[seg_idx, 0])
    lon = points[seg_idx, 1] + t * (points[seg_idx + 1, 1] - points[seg_idx, 1])
    miles = cum[seg_idx] + t * seg[seg_idx]
    lat = np.append(lat, points[-1, 0])
    lon = np.append(lon, points[-1, 1])
    miles = np.append(miles, cum[-1])
    return DenseRoute(lat, lon, miles, cKDTree(to_xyz(lat, lon)))


def match_to_route(route: DenseRoute, st_xyz: np.ndarray, corridor_miles: float, scale: float = 1.0):
    """Return (station_indices, miles_along_route, miles_off_route) for stations
    within `corridor_miles` of the route. `scale` converts the geometric route
    length to the routing engine's reported distance."""
    dist, idx = route.tree.query(st_xyz, distance_upper_bound=miles_to_chord(corridor_miles))
    ok = np.isfinite(dist)
    station_idx = np.flatnonzero(ok)
    return station_idx, route.miles[idx[ok]] * scale, chord_to_miles(dist[ok])


def decimate_for_display(points: np.ndarray, max_points: int = 1500) -> np.ndarray:
    if len(points) <= max_points:
        return points
    keep = np.unique(np.linspace(0, len(points) - 1, max_points).astype(int))
    return points[keep]
