"""
OPTIMISE THE YEAR: plan the cooling of all 100 rooms for every hour of 2023.

The rooms are handled as three groups (40 A, 35 B, 25 C), solved together one
month at a time, so the site's monthly peak demand can be priced.

The same model is run twice:
  Normal    : room air is held at -22 C (warmer only if the compressor cannot cope).
  Optimised : room air may move between -24 and -20 C.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import pyomo.environ as pyo
import config

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"

# Large User charges, excluding VAT
DEMAND_CHARGE = 254.76      # R per kVA of the month's peak
CAPACITY_CHARGE = 39.00     # R per kVA of notified demand, per month
SERVICE_CHARGE = 2519.88    # R per month

WARM_PENALTY = 1000         # not money: discourages air above the upper limit

MODES = {"Normal": (-22, -22), "Optimised": (-24, -20)}


# ---------- STEP 1: gather the data for the whole year ----------
def read_year():
    loads = pd.read_csv(DATA / "heat_loads_2023.csv")
    d = loads.merge(pd.read_csv(DATA / "tariffs_hourly_2023.csv"), on="timestamp")
    assert len(d) == 8760
    stamp = pd.to_datetime(d["timestamp"])
    d["month"] = stamp.dt.month

    # Rooms defrost at different times, spread over two hours after each start
    hours = [(h + extra) % 24 for h in config.DEFROST_HOURS for extra in (0, 1)]
    d["defrost_share"] = stamp.dt.hour.isin(hours) * config.DEFROST_MINUTES / 60 / 2

    capacity = np.interp(d.outside_c, config.AMBIENT_C, config.COOLING_KW)
    d["max_cool_kw"] = capacity * (1 - d.defrost_share)
    d["ratio"] = np.interp(d.outside_c, config.AMBIENT_C, config.POWER_KW) / capacity
    d["other_kw"] = (config.FAN_KW + config.ANCILLARY_KW
                     + d.defrost_share * config.DEFROST_KW)
    for name in config.CATEGORIES:
        d[f"inside_{name}"] = (d[f"door_{name}_kw"] + d.fans_kw + d.small_heaters_kw
                               + d.lights_people_kw
                               + d.defrost_share * config.DEFROST_KW * config.DEFROST_TO_ROOM)
    return d


# ---------- STEP 2: optimise one month ----------
def solve_month(d, air_low, air_high):
    L, W, H = config.LENGTH, config.WIDTH, config.HEIGHT
    # All values in kW per degree (heat flow) or kWh per degree (storage)
    leak = config.U_VALUE * 2 * (L*W + L*H + W*H) / 1000
    chicken_store = config.CHICKEN_KG * config.CHICKEN_CP / 3.6e6
    air_store = config.AIR_HEAT_CAPACITY / 3.6e6
    exchange = chicken_store / config.CHICKEN_RESPONSE_HOURS
    rooms = {n: c["rooms"] for n, c in config.CATEGORIES.items()}

    outside, ratio = d.outside_c.to_numpy(), d.ratio.to_numpy()
    other, price = d.other_kw.to_numpy(), d.large_user_r_kwh.to_numpy()
    limit = d.max_cool_kw.to_numpy()
    inside = {n: d[f"inside_{n}"].to_numpy() for n in rooms}

    m = pyo.ConcreteModel()
    m.t = pyo.RangeSet(0, len(d) - 1)
    m.r = pyo.Set(initialize=list(rooms))

    # DECISIONS
    m.cool = pyo.Var(m.r, m.t, bounds=lambda m, r, t: (0, limit[t]))
    m.air = pyo.Var(m.r, m.t, bounds=(air_low, 20))
    m.chicken = pyo.Var(m.r, m.t, bounds=(-30, config.CHICKEN_MAX_C))
    m.too_warm = pyo.Var(m.r, m.t, bounds=(0, 40))      # degrees above air_high
    m.peak = pyo.Var(bounds=(0, 1000))                  # site peak this month, kW

    # RULES. Hour "t-1" of the first hour is the last hour of the month, so the
    # month ends as it began and no stored cold is used up for free.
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

    def site_kw(m, t):
        return sum(rooms[r] * (m.cool[r, t]*ratio[t] + other[t]) for r in m.r)
    m.peak_rule = pyo.Constraint(m.t, rule=lambda m, t: m.peak >= site_kw(m, t))

    # GOAL: lowest energy cost plus demand charge
    m.cost = pyo.Objective(expr=
        sum(site_kw(m, t) * price[t] for t in m.t)
        + DEMAND_CHARGE * m.peak / config.POWER_FACTOR
        + WARM_PENALTY * sum(rooms[r] * m.too_warm[r, t] for r in m.r for t in m.t))

    solver = pyo.SolverFactory("appsi_highs")
    solver.options["solver"] = "ipm"      # steadier for this problem
    result = solver.solve(m, load_solutions=False)
    if result.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise SystemExit(f"No solution for month {d.month.iloc[0]}: {result.solver.termination_condition}")
    m.solutions.load_from(result)

    out = d[["timestamp", "month", "period", "large_user_r_kwh"]].copy()
    out["site_kw"] = [pyo.value(site_kw(m, t)) for t in m.t]
    for r in rooms:
        out[f"cool_{r}_kw"] = [pyo.value(m.cool[r, t]) for t in m.t]
        out[f"air_{r}_c"] = [pyo.value(m.air[r, t]) for t in m.t]
        out[f"chicken_{r}_c"] = [pyo.value(m.chicken[r, t]) for t in m.t]
    return out


# ---------- STEP 3: run the year and compare ----------
def bill(p):
    monthly_kva = p.groupby("month").site_kw.max() / config.POWER_FACTOR
    return {"energy": (p.site_kw * p.large_user_r_kwh).sum(),
            "demand": DEMAND_CHARGE * monthly_kva.sum(),
            "capacity": CAPACITY_CHARGE * monthly_kva.max() * 12,
            "service": SERVICE_CHARGE * 12}

def main():
    d = read_year()
    totals = {}
    for label, (low, high) in MODES.items():
        print(f"Solving {label}...")
        months = [solve_month(d[d.month == n].reset_index(drop=True), low, high)
                  for n in range(1, 13)]
        p = pd.concat(months, ignore_index=True)
        p.to_csv(DATA / f"site_{label.lower()}_2023.csv", index=False, float_format="%.3f")

        b = bill(p)
        totals[label] = sum(b.values())
        air = p[[f"air_{r}_c" for r in config.CATEGORIES]]
        chicken = p[[f"chicken_{r}_c" for r in config.CATEGORIES]]
        print(f"  Electricity      : {p.site_kw.sum()/1000:,.0f} MWh")
        print(f"  Highest demand   : {p.site_kw.max():,.0f} kW")
        print(f"  Used in peak hrs : {p[p.period == 'peak'].site_kw.sum()/1000:,.0f} MWh")
        print(f"  Warmest air      : {air.max().max():.1f} C")
        print(f"  Warmest chicken  : {chicken.max().max():.1f} C")
        print(f"  Yearly bill      : R{sum(b.values()):,.0f}"
              f"  (energy R{b['energy']:,.0f}, demand R{b['demand']:,.0f})")

    saving = totals["Normal"] - totals["Optimised"]
    print(f"Saving: R{saving:,.0f} per year ({saving/totals['Normal']:.1%})")

if __name__ == "__main__":
    main()