"""
SOLAR: add 390 kWp of rooftop solar to the site.

The optimiser plans the cooling again, now knowing when the sun shines.
The site only pays for what it still takes from the grid. Spare solar is wasted
(no payment for export). The coordinator then checks the plan with all 100 rooms.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import pyomo.environ as pyo
import config
from optimise_year import read_year, WARM_PENALTY, DEMAND_CHARGE
from coordinate import simulate_site, site_bill

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"


# ---------- STEP 1: optimise one month, with solar ----------
def solve_month(d, air_low=-24, air_high=-20):
    L, W, H = config.LENGTH, config.WIDTH, config.HEIGHT
    leak = config.U_VALUE * 2 * (L*W + L*H + W*H) / 1000
    chicken_store = config.CHICKEN_KG * config.CHICKEN_CP / 3.6e6
    air_store = config.AIR_HEAT_CAPACITY / 3.6e6
    exchange = chicken_store / config.CHICKEN_RESPONSE_HOURS
    rooms = {n: c["rooms"] for n, c in config.CATEGORIES.items()}

    outside, ratio = d.outside_c.to_numpy(), d.ratio.to_numpy()
    other, price = d.other_kw.to_numpy(), d.large_user_r_kwh.to_numpy()
    limit, pv = d.max_cool_kw.to_numpy(), d.pv_kw.to_numpy()
    inside = {n: d[f"inside_{n}"].to_numpy() for n in rooms}

    m = pyo.ConcreteModel()
    m.t = pyo.RangeSet(0, len(d) - 1)
    m.r = pyo.Set(initialize=list(rooms))
    m.cool = pyo.Var(m.r, m.t, bounds=lambda m, r, t: (0, limit[t]))
    m.air = pyo.Var(m.r, m.t, bounds=(air_low, 20))
    m.chicken = pyo.Var(m.r, m.t, bounds=(-30, config.CHICKEN_MAX_C))
    m.too_warm = pyo.Var(m.r, m.t, bounds=(0, 40))
    m.grid = pyo.Var(m.t, bounds=(0, 1000))       # NEW: power bought from the grid
    m.peak = pyo.Var(bounds=(0, 1000))

    last = len(d) - 1
    def air_rule(m, r, t):
        before = m.air[r, last if t == 0 else t-1]
        heat_kw = (leak * (outside[t] - m.air[r, t]) + inside[r][t]
                   + exchange * (m.chicken[r, t] - m.air[r, t]) - m.cool[r, t])
        return air_store * (m.air[r, t] - before) == heat_kw
    m.air_rule = pyo.Constraint(m.r, m.t, rule=air_rule)

    def chicken_rule(m, r, t):
        before = m.chicken[r, last if t == 0 else t-1]
        heat_out_kw = exchange * (m.chicken[r, t] - m.air[r, t])
        return chicken_store * (before - m.chicken[r, t]) == heat_out_kw
    m.chicken_rule = pyo.Constraint(m.r, m.t, rule=chicken_rule)

    m.warm_rule = pyo.Constraint(m.r, m.t,
        rule=lambda m, r, t: m.air[r, t] <= air_high + m.too_warm[r, t])

    # NEW: the grid supplies whatever solar does not
    def grid_rule(m, t):
        load = sum(rooms[r] * (m.cool[r, t]*ratio[t] + other[t]) for r in m.r)
        return m.grid[t] >= load - pv[t]
    m.grid_rule = pyo.Constraint(m.t, rule=grid_rule)
    m.peak_rule = pyo.Constraint(m.t, rule=lambda m, t: m.peak >= m.grid[t])

    m.cost = pyo.Objective(expr=
        sum(m.grid[t] * price[t] for t in m.t)
        + DEMAND_CHARGE * m.peak / config.POWER_FACTOR
        + WARM_PENALTY * sum(rooms[r] * m.too_warm[r, t] for r in m.r for t in m.t))

    solver = pyo.SolverFactory("appsi_highs")
    solver.options["solver"] = "ipm"
    result = solver.solve(m, load_solutions=False)
    if result.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise SystemExit(f"No solution for month {d.month.iloc[0]}")
    m.solutions.load_from(result)

    out = d[["timestamp", "month"]].copy()
    out["grid_kw"] = [pyo.value(m.grid[t]) for t in m.t]
    for r in rooms:
        out[f"air_{r}_c"] = [pyo.value(m.air[r, t]) for t in m.t]
    return out


# ---------- STEP 2: compare the cases ----------
def main():
    d = read_year()
    solar = pd.read_csv(DATA / "solar_1kwp_2023.csv")
    d["pv_kw"] = solar["pv_kw_per_kwp"] * config.SOLAR_KWP
    pv = d.pv_kw.to_numpy()

    print("Planning the cooling with solar...")
    plan = pd.concat([solve_month(d[d.month == n].reset_index(drop=True))
                      for n in range(1, 13)], ignore_index=True)
    plan.to_csv(DATA / "site_solar_plan_2023.csv", index=False, float_format="%.3f")
    old = pd.read_csv(DATA / "site_optimised_2023.csv")     # plan without solar

    loads = pd.read_csv(DATA / "heat_loads_2023.csv")
    tariffs = pd.read_csv(DATA / "tariffs_hourly_2023.csv")
    rooms = config.CATEGORIES
    def targets(p):
        return np.array([p[f"air_{n}_c"] for n, c in rooms.items() for _ in range(c["rooms"])])
    normal = np.full((100, 8760), float(config.ROOM_SETPOINT_C))
    no_limit = np.full(8760, 1e9)
    month = d["month"]
    old_limit = old.groupby("month").site_kw.max().reindex(month).to_numpy()
    new_limit = plan.groupby("month").grid_kw.max().reindex(month).to_numpy() + pv

    # label: (targets, coordinator limit, solar)
    cases = {"1. Normal": (normal, no_limit, 0),
             "2. Normal + solar": (normal, no_limit, 1),
             "3. Smart cooling": (targets(old), old_limit, 0),
             "4. Smart cooling + solar": (targets(plan), new_limit, 1)}

    first = None
    for label, (target, cap, has_solar) in cases.items():
        load, warmest, _ = simulate_site(loads, target, cap)
        grid = np.maximum(load - has_solar*pv, 0)
        cost = site_bill(grid, tariffs)
        first = first or cost
        used = (load - grid).sum()/1000
        wasted = (has_solar*pv).sum()/1000 - used
        print(f"{label:26s} bill R{cost:,.0f} | saving R{first-cost:,.0f} ({(first-cost)/first:.1%})"
              f" | grid {grid.sum()/1000:,.0f} MWh | solar used {used:,.0f}, wasted {wasted:,.0f} MWh"
              f" | grid peak {grid.max():.0f} kW | warmest chicken {warmest:.1f} C")

if __name__ == "__main__":
    main()