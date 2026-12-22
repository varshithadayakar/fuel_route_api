"""Offline US place lookup (city, state -> lat/lon) built from the `zipcodes`
package. Used both to place stations (the price file has no coordinates) and to
resolve "City, ST" inputs without spending an external API call."""
from __future__ import annotations

import re
import threading

US_STATES = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA",
    "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE", "DISTRICT OF COLUMBIA": "DC",
    "FLORIDA": "FL", "GEORGIA": "GA", "HAWAII": "HI", "IDAHO": "ID", "ILLINOIS": "IL",
    "INDIANA": "IN", "IOWA": "IA", "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA",
    "MAINE": "ME", "MARYLAND": "MD", "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN",
    "MISSISSIPPI": "MS", "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV",
    "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY",
    "NORTH CAROLINA": "NC", "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR",
    "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI", "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD",
    "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA",
    "WASHINGTON": "WA", "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY",
}
US_STATE_CODES = frozenset(US_STATES.values())

_lock = threading.Lock()
_index: dict[tuple[str, str], tuple[float, float]] | None = None


def normalize_city(city: str) -> str:
    c = re.sub(r"[^A-Z0-9 ]", "", city.upper()).strip()
    c = re.sub(r"^SAINT ", "ST ", c)
    c = re.sub(r"^MOUNT ", "MT ", c)
    c = re.sub(r"^FORT ", "FT ", c)
    return c.replace(" ", "")  # "DE FOREST" == "DEFOREST"


def _build():
    import zipcodes

    acc: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for z in zipcodes.list_all():
        if not (z.get("lat") and z.get("long")) or z.get("zip_code_type") == "MILITARY":
            continue
        point = (float(z["lat"]), float(z["long"]))
        names = [z["city"], *z.get("acceptable_cities", [])]
        for i, name in enumerate(names):
            if i == 0 or (normalize_city(name), z["state"]) not in acc:
                acc.setdefault((normalize_city(name), z["state"]), []).append(point)
    return {k: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for k, v in acc.items()}


def _get_index():
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                _index = _build()
    return _index


def lookup(city: str, state: str):
    """Centroid (lat, lon) of a US city, or None."""
    return _get_index().get((normalize_city(city), state.strip().upper()))


_PLACE_RE = re.compile(r"^\s*(?P<city>[A-Za-z .'\-]+?)\s*(?:,\s*|\s+)(?P<state>[A-Za-z .]+?)\s*(?:,?\s*(?:USA|US|United States))?\s*$")


def lookup_text(text: str):
    """Resolve 'City, ST' / 'City ST' / 'City, State Name'. Returns
    (lat, lon, label) or None."""
    m = _PLACE_RE.match(text)
    if not m:
        return None
    raw_state = m["state"].strip().upper().rstrip(".")
    state = raw_state if raw_state in US_STATE_CODES else US_STATES.get(raw_state)
    if state is None:
        return None
    hit = lookup(m["city"], state)
    if hit is None:
        return None
    return hit[0], hit[1], f"{m['city'].strip().title()}, {state}"
