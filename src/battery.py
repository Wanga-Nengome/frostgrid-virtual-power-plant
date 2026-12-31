"""
BATTERY: is it worth adding a battery to smart cooling with solar?

We take the site's hourly demand (all 100 rooms, coordinated) and let a battery
charge from spare solar or cheap power, and discharge when it saves the most.
The cooling plan itself is not changed.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import pyomo.environ as pyo
import config
from optimise_year import DEMAND_CHARGE
from coordinate import simulate_site, site_bill

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"

SIZES_KWH = [250, 500, 750, 1000]
C_RATE = 0.5                 # power = half the capacity per hour
ROUND_TRIP = 0.85            # energy returned / energy stored
SOC_MIN, SOC_MAX = 0.10, 0.90

COST_PER_KWH = 5500          # R, benchmark
UPKEEP = 0.015               # yearly, share of the cost
REPLACE_YEAR = 10
YEARS, RATE = 20, 0.10


# ---------- STEP 1: the site's demand with smart cooling and solar ----------
def site_load():
    loads = pd.read_csv(DATA / "heat_loads_2023.csv")
    plan = pd.read_csv(DATA / "site_solar_plan_2023.csv")
    pv = (pd.read_csv(DATA / "solar_1kwp_2023.csv")["pv_kw_per_kwp"] * config.SOLAR_KWP).to_numpy()
    month = plan["month"]
    targets = np.array([plan[f"air_{n}_c"] for n, c in config.CATEGORIES.items()
                        for _ in range(c["rooms"])])
    limit = plan.groupby("month").grid_kw.max().reindex(month).to_numpy() + pv
    load, _, _ = simulate_site(loads, targets, limit)
    return load, pv, month.to_numpy()


# ---------- STEP 2: run the battery for one month ----------
def battery_month(load, pv, price, size):
    n = len(load)
    power = size * C_RATE
    one_way = ROUND_TRIP ** 0.5                  # loss on the way in and out

    m = pyo.ConcreteModel()
    m.t = pyo.RangeSet(0, n - 1)
    m.charge = pyo.Var(m.t, bounds=(0, power))
    m.discharge = pyo.Var(m.t, bounds=(0, power))
    m.stored = pyo.Var(m.t, bounds=(SOC_MIN*size, SOC_MAX*size))
    m.grid = pyo.Var(m.t, bounds=(0, 5000))
    m.peak = pyo.Var(bounds=(0, 5000))

    # What is in the battery (the month ends as it began)
    def stored_rule(m, t):
        before = m.stored[n-1 if t == 0 else t-1]
        return m.stored[t] == before + m.charge[t]*one_way - m.discharge[t]/one_way
    m.stored_rule = pyo.Constraint(m.t, rule=stored_rule)

    # The grid supplies what solar and the battery do not
    m.grid_rule = pyo.Constraint(m.t, rule=lambda m, t:
        m.grid[t] >= load[t] - pv[t] + m.charge[t] - m.discharge[t])
    # The battery may not send power back to the grid
    m.use_rule = pyo.Constraint(m.t, rule=lambda m, t:
        m.discharge[t] <= max(load[t] - pv[t], 0))
    m.peak_rule = pyo.Constraint(m.t, rule=lambda m, t: m.peak >= m.grid[t])

    m.cost = pyo.Objective(expr=sum(m.grid[t]*price[t] for t in m.t)
                           + DEMAND_CHARGE * m.peak / config.POWER_FACTOR)

    solver = pyo.SolverFactory("appsi_highs")
    solver.options["solver"] = "ipm"
    result = solver.solve(m, load_solutions=False)
    if result.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise SystemExit("No battery solution")
    m.solutions.load_from(result)
    return np.array([pyo.value(m.grid[t]) for t in m.t])


# ---------- STEP 3: compare the sizes ----------
def main():
    load, pv, month = site_load()
    tariffs = pd.read_csv(DATA / "tariffs_hourly_2023.csv")
    price = tariffs["large_user_r_kwh"].to_numpy()

    without = site_bill(np.maximum(load - pv, 0), tariffs)
    print(f"No battery   : bill R{without:,.0f}")

    annuity = (1 - (1 + RATE)**-YEARS) / RATE        # today's value of R1 a year
    for size in SIZES_KWH:
        grid = np.concatenate([battery_month(load[month == k], pv[month == k],
                                             price[month == k], size)
                               for k in range(1, 13)])
        bill = site_bill(grid, tariffs)
        saving = without - bill
        cost = size * COST_PER_KWH
        npv = (saving - UPKEEP*cost)*annuity - cost - cost/(1 + RATE)**REPLACE_YEAR
        print(f"{size:5d} kWh    : bill R{bill:,.0f} | saves R{saving:,.0f} a year"
              f" | costs R{cost:,.0f} | peak {grid.max():.0f} kW | NPV R{npv:,.0f}")

if __name__ == "__main__":
    main()