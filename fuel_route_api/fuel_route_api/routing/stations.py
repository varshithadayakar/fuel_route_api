"""In-memory station index.

The ~7.5k stations are loaded from the database once per process into numpy
arrays (plus their 3-D unit-sphere coordinates) so each request only does a
KD-tree query - no per-request database work.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np

from .geo import to_xyz
from .models import FuelStation


@dataclass
class StationIndex:
    ids: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    price: np.ndarray
    xyz: np.ndarray
    meta: list  # (name, address, city, state) tuples, same order as arrays

    def __len__(self):
        return len(self.ids)


_lock = threading.Lock()
_cached: StationIndex | None = None


def get_index() -> StationIndex:
    global _cached
    if _cached is None:
        with _lock:
            if _cached is None:
                _cached = _load()
    return _cached


def reset_index():
    global _cached
    with _lock:
        _cached = None


def _load() -> StationIndex:
    rows = list(
        FuelStation.objects.values_list(
            "id", "latitude", "longitude", "retail_price", "name", "address", "city", "state"
        )
    )
    if not rows:
        return StationIndex(*(np.array([]),) * 4, np.empty((0, 3)), [])
    ids = np.array([r[0] for r in rows])
    lat = np.array([r[1] for r in rows])
    lon = np.array([r[2] for r in rows])
    price = np.array([float(r[3]) for r in rows])
    return StationIndex(ids, lat, lon, price, to_xyz(lat, lon), [r[4:] for r in rows])
