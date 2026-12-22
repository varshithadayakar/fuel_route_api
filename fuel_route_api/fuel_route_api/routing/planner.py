"""Cost-optimal refuelling plan along a fixed route.

Classic "gas station problem" solved exactly with a greedy that is provably
optimal for a single route with a linear price-per-gallon and a fixed tank:

  * at a station, if a *cheaper* station is reachable on a full tank, buy only
    enough fuel to reach it;
  * otherwise fill the tank and drive to the cheapest station in range.

Runs in O(n * k) for n candidate stations (k = stations inside one range
window), which is microseconds for a cross-country route. Correctness is
checked against an exhaustive DP in tests/test_planner.py.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

EPS = 1e-9


class InfeasibleRoute(Exception):
    def __init__(self, gap_start: float, gap_end: float):
        self.gap_start, self.gap_end = gap_start, gap_end
        super().__init__(
            f"No reachable fuel station between mile {gap_start:.0f} and mile {gap_end:.0f} of the route"
        )


@dataclass(frozen=True)
class Candidate:
    key: int          # caller's identifier (e.g. index into a station table)
    mile: float       # distance from route start
    price: float      # $ / gallon


@dataclass
class Purchase:
    candidate: Candidate
    miles_of_fuel: float   # fuel bought, expressed as driving miles
    gallons: float
    cost: float
    arrival_fuel_miles: float


def _plan_core(
    candidates: list[Candidate],
    route_miles: float,
    max_range: float = 500.0,
    mpg: float = 10.0,
    start_fuel: float | None = None,
    price_tolerance: float = 0.0,
) -> list[Purchase]:
    """`price_tolerance` ($/gal) treats prices within that margin as equal, which
    avoids pointless 1-gallon top-ups at near-identical prices. 0 = exact optimum;
    with tolerance t the extra cost is bounded by t * gallons purchased."""
    fuel = max_range if start_fuel is None else min(start_fuel, max_range)
    stations = sorted(candidates, key=lambda c: (c.mile, c.price))
    miles = [s.mile for s in stations]

    if route_miles <= fuel + EPS:
        return []

    purchases: list[Purchase] = []
    pos = 0.0
    cur: Candidate | None = None  # None == trip origin (cannot buy fuel there)
    cur_arrival = fuel

    while True:
        if route_miles - pos <= fuel + EPS:
            break

        reach = max_range if cur else fuel
        lo = bisect_right(miles, pos + EPS) if cur else bisect_right(miles, pos - EPS)
        hi = bisect_right(miles, pos + reach + EPS)
        window = stations[lo:hi]

        if cur is None:
            # At the origin we cannot buy: head for the first reachable station.
            if not window:
                raise InfeasibleRoute(0.0, min(route_miles, pos + reach + 1))
            nxt = window[0]
            fuel -= nxt.mile - pos
            pos, cur = nxt.mile, nxt
            cur_arrival = fuel
            continue

        cheaper = next((s for s in window if s.price < cur.price - price_tolerance - EPS), None)
        dest_in_reach = route_miles - pos <= max_range + EPS

        if dest_in_reach and (cheaper is None or cheaper.mile > route_miles):
            target_miles, nxt = route_miles - pos, None
            buy = max(0.0, target_miles - fuel)
        elif cheaper is not None:
            target_miles, nxt = cheaper.mile - pos, cheaper
            buy = max(0.0, target_miles - fuel)
        else:
            if not window:
                raise InfeasibleRoute(pos, min(route_miles, pos + max_range + 1))
            floor = min(s.price for s in window)
            # among (near-)cheapest stations in range, take the farthest -> fewest stops
            best = max((s for s in window if s.price <= floor + price_tolerance + EPS), key=lambda s: s.mile)
            buy = max_range - fuel
            target_miles, nxt = best.mile - pos, best

        if buy > EPS:
            purchases.append(Purchase(cur, buy, buy / mpg, buy / mpg * cur.price, cur_arrival))
        fuel += buy - target_miles
        if nxt is None:
            break
        pos, cur = nxt.mile, nxt
        cur_arrival = fuel

    return purchases


def plan_fuel_stops(
    candidates: list[Candidate],
    route_miles: float,
    max_range: float = 500.0,
    mpg: float = 10.0,
    start_fuel: float | None = None,
    price_tolerance: float = 0.0,
    min_purchase_gallons: float = 0.0,
    stop_penalty: float = 5.0,
) -> list[Purchase]:
    """Public entry point. With min_purchase_gallons > 0 a second, practical pass
    drops stops that would only buy a token amount of fuel (e.g. 1.4 gal) by
    re-planning without them. A drop is kept only if the route stays drivable and
    cost + stop_penalty * (number of stops) improves, i.e. a stop is worth ~$5 of
    the driver's time."""
    plan = _plan_core(candidates, route_miles, max_range, mpg, start_fuel, price_tolerance)
    banned: set[int] = set()
    keep: set[int] = set()  # stops we tried to drop but that are structurally needed
    while True:
        tiny = [p for p in plan if p.gallons < min_purchase_gallons and p.candidate.key not in keep]
        if not tiny:
            return plan
        victim = min(tiny, key=lambda p: p.gallons).candidate.key
        pool = [c for c in candidates if c.key not in banned and c.key != victim]
        try:
            trial = _plan_core(pool, route_miles, max_range, mpg, start_fuel, price_tolerance)
        except InfeasibleRoute:
            keep.add(victim)
            continue
        # accept only if it really helps once each stop is valued at `stop_penalty` dollars
        if total_cost(trial) + stop_penalty * len(trial) < total_cost(plan) + stop_penalty * len(plan) - 1e-9:
            banned.add(victim)
            plan = trial
        else:
            keep.add(victim)


def total_cost(purchases: list[Purchase]) -> float:
    return sum(p.cost for p in purchases)
