import random
from functools import lru_cache

from django.test import SimpleTestCase

from routing.planner import Candidate, InfeasibleRoute, plan_fuel_stops, total_cost


def brute_force_cost(stations, dist, rng, start_fuel):
    """Exhaustive DP on integer miles / integer fuel (mpg=1) - independent oracle."""
    stations = sorted(stations)
    INF = float("inf")

    @lru_cache(None)
    def best(i, fuel):
        # standing at stations[i] (i == -1: origin) with `fuel` miles in the tank
        pos = 0 if i < 0 else stations[i][0]
        price = None if i < 0 else stations[i][1]
        opts = []
        buy_range = [0] if i < 0 else range(0, rng - fuel + 1)
        for buy in buy_range:
            f = fuel + buy
            cost = (buy * price) if price is not None else 0
            if pos + f >= dist:
                opts.append(cost)
            for j in range(i + 1, len(stations)):
                d = stations[j][0] - pos
                if d <= f:
                    opts.append(cost + best(j, f - d))
        return min(opts, default=INF)

    return best(-1, start_fuel)


class PlannerTests(SimpleTestCase):
    def test_short_trip_needs_no_stops(self):
        self.assertEqual(plan_fuel_stops([Candidate(1, 100, 3.0)], 400), [])

    def test_buys_only_what_is_needed_before_cheaper_station(self):
        cands = [Candidate(1, 400, 5.0), Candidate(2, 800, 3.0)]
        plan = plan_fuel_stops(cands, 1200, 500, 10, 500)
        # mile 400 (arrive with 100 mi left): need 400 to reach mile 800 -> buy 300 mi = 30 gal @ $5
        # mile 800 (arrive empty): need 400 to finish -> buy 400 mi = 40 gal @ $3
        self.assertEqual([p.candidate.key for p in plan], [1, 2])
        self.assertAlmostEqual(plan[0].gallons, 30)
        self.assertAlmostEqual(plan[1].gallons, 40)
        self.assertAlmostEqual(total_cost(plan), 30 * 5 + 40 * 3)

    def test_fills_up_at_cheap_station_when_nothing_cheaper_ahead(self):
        cands = [Candidate(1, 300, 3.0), Candidate(2, 700, 4.0)]
        plan = plan_fuel_stops(cands, 1100, 500, 10, 500)
        self.assertEqual(plan[0].candidate.key, 1)
        self.assertAlmostEqual(plan[0].miles_of_fuel, 300)  # tops the tank up (200 -> 500)

    def test_infeasible_gap_raises(self):
        with self.assertRaises(InfeasibleRoute):
            plan_fuel_stops([Candidate(1, 100, 3.0)], 1500, 500, 10, 500)

    def test_matches_exhaustive_search_on_random_instances(self):
        rnd = random.Random(7)
        checked = 0
        for _ in range(250):
            rng = rnd.randint(8, 20)
            dist = rnd.randint(rng + 1, rng * 4)
            n = rnd.randint(1, 9)
            st = [(rnd.randint(0, dist), rnd.randint(1, 9)) for _ in range(n)]
            start_fuel = rnd.randint(1, rng)
            oracle = brute_force_cost(tuple(st), dist, rng, start_fuel)
            cands = [Candidate(i, m, p) for i, (m, p) in enumerate(st)]
            try:
                got = total_cost(plan_fuel_stops(cands, dist, rng, 1.0, start_fuel))
            except InfeasibleRoute:
                self.assertEqual(oracle, float("inf"))
                continue
            self.assertAlmostEqual(got, oracle, places=6, msg=f"{st} dist={dist} rng={rng} f0={start_fuel}")
            checked += 1
        self.assertGreater(checked, 100)

    def test_price_tolerance_reduces_stops_within_cost_bound(self):
        rnd = random.Random(3)
        stops_exact = stops_tol = 0
        for _ in range(100):
            dist = rnd.randint(1500, 3000)
            cands = [Candidate(i, rnd.uniform(0, dist), round(rnd.uniform(2.8, 3.6), 3)) for i in range(120)]
            exact = plan_fuel_stops(cands, dist, 500, 10, 500, 0.0)
            tol = plan_fuel_stops(cands, dist, 500, 10, 500, 0.05)
            gallons = sum(p.gallons for p in tol)
            stops_exact, stops_tol = stops_exact + len(exact), stops_tol + len(tol)
            # the cost guarantee holds on every instance...
            self.assertLessEqual(total_cost(tol), total_cost(exact) + 0.05 * gallons + 1e-6)
        # ...and in aggregate the tolerance gives fewer stops
        self.assertLess(stops_tol, stops_exact)

    def test_min_purchase_removes_token_stops_but_keeps_necessary_ones(self):
        # 1-gallon top-up at a cheap first station is dropped when not required
        cands = [Candidate(1, 10, 3.0), Candidate(2, 450, 3.3), Candidate(3, 900, 3.2)]
        exact = plan_fuel_stops(cands, 1300, 500, 10, 500)
        practical = plan_fuel_stops(cands, 1300, 500, 10, 500, 0.0, 5.0)
        self.assertTrue(all(p.gallons >= 5 for p in practical))
        self.assertLessEqual(len(practical), len(exact))
        # route must still be completed: total fuel bought covers trip minus start tank
        self.assertAlmostEqual(sum(p.gallons for p in practical), 1300 / 10 - 50, delta=1e-6)
        # a stop that is physically required survives even if its purchase is small
        need = plan_fuel_stops([Candidate(1, 495, 3.0)], 520, 500, 10, 500, 0.0, 5.0)
        self.assertEqual(len(need), 1)
        self.assertAlmostEqual(need[0].gallons, 2.0)
