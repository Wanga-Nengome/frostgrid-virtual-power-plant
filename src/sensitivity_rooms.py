"""
SENSITIVITY (rooms): do the conclusions survive different room assumptions?

For each test we change one assumption and rebuild everything: heat loads,
optimised plans, the 100-room simulation, the bills and the NPV.
Your main results are not overwritten. Finished tests are saved and skipped
if you run the script again.
"""
import copy
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import config
import loads as heat
import finance
from optimise_year import read_year, solve_month as plan_without_solar
from solar_site import solve_month as plan_with_solar
from coordinate import simulate_site
from bills import large_bill, small_bill

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
RESULTS = ROOT / "results"
OUTPUT = RESULTS / "sensitivity_rooms.csv"
TEMP_LOADS = RESULTS / "temp_loads.csv"

def doors(factor):
    rooms = copy.deepcopy(config.CATEGORIES)
    for room in rooms.values():
        room["openings"] = room["openings"] * factor
    return {"CATEGORIES": rooms}

# test name: the settings it changes
TESTS = {
    "Base case": {},
    "Chicken response 6 h": {"CHICKEN_RESPONSE_HOURS": 6},
    "Chicken response 24 h": {"CHICKEN_RESPONSE_HOURS": 24},
    "Door openings -50%": doors(0.5),
    "Door openings +50%": doors(1.5),
    "U-value 0.15": {"U_VALUE": 0.15},
    "U-value 0.25": {"U_VALUE": 0.25},
}

def run_test():
    """Rebuild the model with the current settings and return the key results."""
    heat.OUTPUT = TEMP_LOADS                 # keep the main heat loads safe
    heat.main()
    loads = pd.read_csv(TEMP_LOADS)

    # Build the optimiser's year of data from these temporary heat loads
    real_read = pd.read_csv
    pd.read_csv = lambda path, *a, **k: real_read(
        TEMP_LOADS if Path(path).name == "heat_loads_2023.csv" else path, *a, **k)
    d = read_year()
    pd.read_csv = real_read

    pv_h = (pd.read_csv(DATA / "solar_1kwp_2023.csv")["pv_kw_per_kwp"]
            * config.SOLAR_KWP).to_numpy()
    d["pv_kw"] = pv_h

    months = [d[d.month == n].reset_index(drop=True) for n in range(1, 13)]
    smart = pd.concat([plan_without_solar(m, -24, -20) for m in months], ignore_index=True)
    solar = pd.concat([plan_with_solar(m) for m in months], ignore_index=True)

    def targets(p):
        return np.array([p[f"air_{n}_c"] for n, c in config.CATEGORIES.items()
                         for _ in range(c["rooms"])])
    normal = np.full((100, 8760), float(config.ROOM_SETPOINT_C))
    no_limit = np.full(8760, 1e9)
    smart_limit = smart.groupby("month").site_kw.max().reindex(d.month).to_numpy()
    solar_limit = solar.groupby("month").grid_kw.max().reindex(d.month).to_numpy() + pv_h

    demand, warmest = {}, -99.0
    for name, target, cap in [("normal", normal, no_limit),
                              ("smart", targets(smart), smart_limit),
                              ("both", targets(solar), solar_limit)]:
        _, chicken, _ = simulate_site(loads, target, cap)
        demand[name] = simulate_site.half_hour
        warmest = max(warmest, chicken)

    pv = np.repeat(pv_h, 2)
    month = np.repeat(d.month.to_numpy(), 2)
    large = np.repeat(d.large_user_r_kwh.to_numpy(), 2)
    small = np.repeat(d.small_user_r_kwh.to_numpy(), 2)
    def cheapest(kw):
        return min(large_bill(kw, large, month), small_bill(kw, small))

    base = cheapest(demand["normal"])
    save_solar = base - cheapest(np.maximum(demand["normal"] - pv, 0))
    save_smart = base - cheapest(demand["smart"])
    save_both = base - cheapest(np.maximum(demand["both"] - pv, 0))

    def npv(saving, smart_part, has_solar, has_control):
        flows = finance.cash_flows(saving, smart_part, has_solar, has_control, 0, 0.0)
        return finance.value(flows, finance.RATE)

    return {"normal_bill": base, "save_smart": save_smart, "save_both": save_both,
            "npv_solar": npv(save_solar, 0, True, False),
            "npv_smart": npv(save_smart, save_smart, False, True),
            "npv_both": npv(save_both, save_smart, True, True),
            "warmest_chicken": warmest}

def main():
    done = pd.read_csv(OUTPUT) if OUTPUT.exists() else pd.DataFrame(columns=["test"])
    wanted = sys.argv[1:] or list(TESTS)
    for name in wanted:
        if name in set(done["test"]):
            continue
        print(f"\n--- {name} ---")
        original = {key: getattr(config, key) for key in TESTS[name]}
        for key, value in TESTS[name].items():
            setattr(config, key, value)
        try:
            result = {"test": name, **run_test()}
        except SystemExit as problem:
            print("Could not solve:", problem)
            result = {"test": name}
        finally:
            for key, value in original.items():
                setattr(config, key, value)
        done = pd.concat([done, pd.DataFrame([result])], ignore_index=True)
        done.to_csv(OUTPUT, index=False, float_format="%.2f")

    TEMP_LOADS.unlink(missing_ok=True)
    print(f"\n{'Test':24s}{'Smart saves':>13s}{'Both save':>13s}{'NPV solar':>11s}"
          f"{'NPV smart':>11s}{'NPV both':>10s}{'Chicken':>9s}")
    for r in done.itertuples():
        if pd.isna(r.normal_bill):
            print(f"{r.test:24s}  no solution")
            continue
        print(f"{r.test:24s}{'R'+format(r.save_smart, ',.0f'):>13s}"
              f"{'R'+format(r.save_both, ',.0f'):>13s}{r.npv_solar/1e6:10.2f}m"
              f"{r.npv_smart/1e6:10.2f}m{r.npv_both/1e6:9.2f}m{r.warmest_chicken:8.1f}C")

if __name__ == "__main__":
    main()