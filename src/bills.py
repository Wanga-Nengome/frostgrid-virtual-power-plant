"""
BILLS: every case, both tariffs, with peak demand measured over 30 minutes.

Weather, solar and prices are hourly, so each hour's value is used for both of
its half hours. The cooling demand comes from the minute-by-minute simulation.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import config
import battery
from optimise_year import DEMAND_CHARGE, CAPACITY_CHARGE, SERVICE_CHARGE
from coordinate import simulate_site
from network import SMALL_SERVICE

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
RESULTS = ROOT / "results"

def large_bill(kw, price, month):
    """Large User: time-of-use energy, plus demand on the 30-minute peak."""
    monthly_kva = pd.Series(kw).groupby(month).max() / config.POWER_FACTOR
    return ((kw * 0.5 * price).sum() + DEMAND_CHARGE * monthly_kva.sum()
            + CAPACITY_CHARGE * monthly_kva.max() * 12 + SERVICE_CHARGE * 12)

def small_bill(kw, price):
    """Small Power User 1: one price per kWh and a fixed charge."""
    return (kw * 0.5 * price).sum() + SMALL_SERVICE * 12

def with_battery(load, pv, price, month, size, demand_charge):
    """Run the battery in half-hour steps and return the grid demand in kW."""
    # Inputs are kWh per half hour, so power limit halves and demand charge doubles
    battery.C_RATE = 0.5 * 0.5
    battery.DEMAND_CHARGE = 2 * demand_charge
    grid = [battery.battery_month(load[month == k]*0.5, pv[month == k]*0.5,
                                  price[month == k], size) for k in range(1, 13)]
    return np.concatenate(grid) * 2

def main():
    loads = pd.read_csv(DATA / "heat_loads_2023.csv")
    tariffs = pd.read_csv(DATA / "tariffs_hourly_2023.csv")
    solar = pd.read_csv(DATA / "solar_1kwp_2023.csv")
    plan = pd.read_csv(DATA / "site_optimised_2023.csv")
    solar_plan = pd.read_csv(DATA / "site_solar_plan_2023.csv")

    month_h = solar_plan["month"]
    month = np.repeat(month_h.to_numpy(), 2)                      # half-hour values
    pv_h = (solar["pv_kw_per_kwp"] * config.SOLAR_KWP).to_numpy()
    pv = np.repeat(pv_h, 2)
    large = np.repeat(tariffs["large_user_r_kwh"].to_numpy(), 2)
    small = np.repeat(tariffs["small_user_r_kwh"].to_numpy(), 2)

    def targets(p):
        return np.array([p[f"air_{n}_c"] for n, c in config.CATEGORIES.items()
                         for _ in range(c["rooms"])])
    normal = np.full((100, 8760), float(config.ROOM_SETPOINT_C))
    no_limit = np.full(8760, 1e9)
    smart_limit = plan.groupby("month").site_kw.max().reindex(month_h).to_numpy()
    solar_limit = solar_plan.groupby("month").grid_kw.max().reindex(month_h).to_numpy() + pv_h

    print("Simulating the rooms...")
    demand, hottest = {}, {}
    for name, target, cap in [("normal", normal, no_limit),
                              ("smart", targets(plan), smart_limit),
                              ("smart_solar", targets(solar_plan), solar_limit)]:
        simulate_site(loads, target, cap)
        demand[name] = simulate_site.half_hour
        hottest[name] = np.repeat(simulate_site.hottest, 2)

    # Save the detailed profiles so the dashboard can chart them
    stamp = solar_plan["timestamp"].str[:10].to_numpy()
    pd.DataFrame({"date": np.repeat(stamp, 2),
                  "hour": np.tile(np.arange(48) / 2, len(stamp) // 24),
                  "normal_kw": demand["normal"],
                  "smart_kw": demand["smart_solar"],
                  "solar_kw": pv,
                  "grid_kw": np.maximum(demand["smart_solar"] - pv, 0),
                  "normal_hottest_c": hottest["normal"],
                  "smart_hottest_c": hottest["smart_solar"]}
                 ).to_csv(DATA / "site_profiles_2023.csv", index=False, float_format="%.3f")

    # label: (grid demand under Large User, grid demand under Small User)
    net = lambda load: np.maximum(load - pv, 0)
    cases = {"1. Normal": (demand["normal"],) * 2,
             "2. Normal + solar": (net(demand["normal"]),) * 2,
             "3. Smart cooling": (demand["smart"],) * 2,
             "4. Smart cooling + solar": (net(demand["smart_solar"]),) * 2}
    for size in [250, 500]:
        print(f"Running the {size} kWh battery...")
        cases[f"5. Case 4 + {size} kWh"] = (
            with_battery(demand["smart_solar"], pv, large, month, size, DEMAND_CHARGE),
            with_battery(demand["smart_solar"], pv, small, month, size, 0))

    rows = []
    for label, (kw_large, kw_small) in cases.items():
        rows.append((label, large_bill(kw_large, large, month), small_bill(kw_small, small),
                     kw_large.max(), kw_large.sum()*0.5/1000))
    out = pd.DataFrame(rows, columns=["case", "large_user_r", "small_user_r",
                                      "peak_kw_30min", "grid_mwh"])

    # Two ways to measure the saving
    normal_large = out.large_user_r[0]
    normal_best = min(out.large_user_r[0], out.small_user_r[0])
    best = out[["large_user_r", "small_user_r"]].min(axis=1)
    out["best_tariff"] = np.where(out.large_user_r < out.small_user_r, "Large", "Small")
    out["saving_vs_large_r"] = normal_large - out.large_user_r   # same tariff
    out["saving_vs_best_r"] = normal_best - best                 # cheapest vs cheapest
    out.to_csv(RESULTS / "bills_2023.csv", index=False, float_format="%.0f")

    print(f"\nYearly bills, excluding VAT")
    print(f"{'Case':27s}{'Large User':>13s}{'Small User':>13s}{'Peak kW':>9s}{'Grid MWh':>10s}")
    for r in out.itertuples():
        print(f"{r.case:27s}{'R'+format(r.large_user_r, ',.0f'):>13s}"
              f"{'R'+format(r.small_user_r, ',.0f'):>13s}{r.peak_kw_30min:9.0f}{r.grid_mwh:10,.0f}")

    print(f"\nYearly savings (electricity only, before equipment costs)")
    print(f"{'Case':27s}{'vs Normal on Large User':>26s}{'vs Normal on cheapest':>26s}")
    for r in out[1:].itertuples():
        first = f"R{r.saving_vs_large_r:,.0f} ({r.saving_vs_large_r/normal_large:.1%})"
        second = (f"R{r.saving_vs_best_r:,.0f} ({r.saving_vs_best_r/normal_best:.1%})"
                  f" {r.best_tariff}")
        print(f"{r.case:27s}{first:>26s}{second:>26s}")

if __name__ == "__main__":
    main()