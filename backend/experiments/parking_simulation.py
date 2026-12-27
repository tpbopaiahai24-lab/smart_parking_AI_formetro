"""Compare parking search, coordinated assignments, and demand-based pricing.

Run from backend/: ``python -m experiments.parking_simulation``.
All rates and geometry are explicit simulation assumptions, not measured field results.
"""
from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass
from statistics import mean


@dataclass
class DriverResult:
    search_minutes: float
    distance_km: float
    failed_arrival: bool


def _facility(capacity, arrival_rate, rng):
    occupied = min(capacity, max(0, round(capacity * rng.uniform(.48, .88))))
    return {"capacity": capacity, "occupied": occupied, "arrival_rate": arrival_rate}


def simulate_search(drivers=500, seed=7):
    """Simulate drivers with random search vs a current-availability recommender.

    Each driver has an arrival-time departure event probability while travelling.
    Searching costs 1.2 minutes and 0.35 km per inspected bay. A recommendation
    costs the facility travel time and can fail if the last free bay is taken.
    """
    rng = random.Random(seed)
    facilities = [_facility(c, .04 + i * .006, rng) for i, c in enumerate((80, 120, 65))]
    results = {"without_recommender": [], "with_recommender": []}
    starting = [dict(f) for f in facilities]
    policy_states = {"without_recommender": [dict(f) for f in starting],
                     "with_recommender": [dict(f) for f in starting]}
    for _ in range(drivers):
        for guided in (False, True):
            key = "with_recommender" if guided else "without_recommender"
            fs = policy_states[key]
            if guided:
                travel_times = (.08, .14, .21)
                # Arrival-time guidance: estimate free bays after forecast arrivals
                # during the trip and prefer that forecast to today's raw count.
                options = [((f["capacity"] - f["occupied"] - f["arrival_rate"] * travel_times[i] * 2.0)
                            / (travel_times[i] * 60 + 2.0), i)
                           for i, f in enumerate(fs) if f["occupied"] < f["capacity"]]
                if not options:
                    results[key].append(DriverResult(0, 0, True)); continue
                _, chosen = max(options, key=lambda x: (x[0], -x[1]))
                travel = (0.08, 0.14, 0.21)[chosen]
                f = fs[chosen]
                failed = rng.random() < min(.65, f["arrival_rate"] * travel * 2.0)
                if not failed:
                    f["occupied"] += 1
                results[key].append(DriverResult(
                    travel * 60 + (rng.uniform(1, 3) if not failed else 4),
                    travel + (rng.uniform(.04, .12) if not failed else .2), failed))
            else:
                order = list(range(len(fs))); rng.shuffle(order)
                elapsed = distance = 0.0; failed = True
                for i in order:
                    f = fs[i]
                    travel = (0.08, 0.14, 0.21)[i]
                    elapsed += travel * 60; distance += travel
                    bays = f["capacity"] - f["occupied"]
                    for _bay in range(bays):
                        elapsed += 1.2; distance += .0058
                        if rng.random() > f["arrival_rate"] * .04:
                            f["occupied"] += 1; failed = False; break
                    if not failed: break
                results[key].append(DriverResult(elapsed, distance, failed))
    def summary(items):
        return {"drivers": len(items), "mean_search_minutes": round(mean(x.search_minutes for x in items), 2),
                "mean_distance_km": round(mean(x.distance_km for x in items), 3),
                "failed_arrival_rate": round(mean(x.failed_arrival for x in items), 4)}
    return {key: summary(value) for key, value in results.items()}


def hungarian(cost):
    """Minimum-cost one-to-one assignment; rectangular matrix, O(n^3)."""
    n, m = len(cost), len(cost[0]) if cost else 0
    if not n: return []
    if n > m: raise ValueError("Need at least as many bays as arriving drivers")
    u, v, p, way = [0.0]*(n+1), [0.0]*(m+1), [0]*(m+1), [0]*(m+1)
    for i in range(1, n+1):
        p[0] = i; j0 = 0; minv = [float("inf")]*(m+1); used = [False]*(m+1)
        while True:
            used[j0] = True; i0 = p[j0]; delta = float("inf"); j1 = 0
            for j in range(1, m+1):
                if not used[j]:
                    cur = cost[i0-1][j-1] - u[i0] - v[j]
                    if cur < minv[j]: minv[j], way[j] = cur, j0
                    if minv[j] < delta: delta, j1 = minv[j], j
            for j in range(m+1):
                if used[j]: u[p[j]] += delta; v[j] -= delta
                else: minv[j] -= delta
            j0 = j1
            if p[j0] == 0: break
        while True:
            j1 = way[j0]; p[j0] = p[j1]; j0 = j1
            if j0 == 0: break
    ans = [None]*n
    for j in range(1, m+1):
        if p[j]: ans[p[j]-1] = j-1
    return ans


def assignment_demo(seed=7):
    rng = random.Random(seed); drivers = 8; bays = 12
    costs = [[rng.uniform(1, 20) for _ in range(bays)] for _ in range(drivers)]
    chosen = hungarian(costs)
    return {"drivers": drivers, "available_bays": bays, "unique_bays_assigned": len(set(chosen)),
            "assignment": chosen, "total_cost": round(sum(costs[i][j] for i, j in enumerate(chosen)), 2)}


def pricing_simulation(days=60, seed=7, capacity=100, base_price=4.0, elasticity=.35):
    """Toy demand elasticity comparison; price, revenue, and occupancy are simulated."""
    rng = random.Random(seed)
    fixed, dynamic, dynamic_prices = [], [], []
    for day in range(days):
        demand = max(0, round(rng.gauss(78, 16)))
        fixed.append(min(capacity, demand))
        # Price steps up for projected busy periods; elasticity is an assumption.
        price = base_price * (1.35 if demand > capacity * .85 else .8 if demand < capacity * .55 else 1)
        arrivals = round(demand * (base_price / price) ** elasticity)
        dynamic.append(min(capacity, max(0, arrivals)))
        dynamic_prices.append(price)
    return {"days": days, "capacity": capacity, "assumed_base_price": base_price,
            "assumed_demand_elasticity": elasticity,
            "fixed_price_mean_occupancy": round(mean(fixed) / capacity, 3),
            "dynamic_price_mean_occupancy": round(mean(dynamic) / capacity, 3),
            "fixed_price_over_capacity_days": sum(x == capacity for x in fixed),
            "dynamic_price_over_capacity_days": sum(x == capacity for x in dynamic),
            "fixed_price_mean_revenue": round(mean(fixed) * base_price, 2),
            "dynamic_price_mean_revenue": round(mean(o * p for o, p in zip(dynamic, dynamic_prices)), 2),
            "dynamic_price_mean_rate": round(mean(dynamic_prices), 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drivers", type=int, default=500)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    if args.drivers <= 0: parser.error("--drivers must be positive")
    print(json.dumps({"search": simulate_search(args.drivers, args.seed),
                      "fair_assignment": assignment_demo(args.seed),
                      "pricing": pricing_simulation(seed=args.seed),
                      "notice": "Illustrative simulation only; replace assumptions with local measurements."}, indent=2))


if __name__ == "__main__": main()
