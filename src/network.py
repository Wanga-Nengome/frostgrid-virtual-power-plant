"""
NETWORK: what do all 100 cold rooms use and cost in a normal year?

PART 1: simulate each of the 100 rooms and add their electricity together.
PART 2: apply the electricity prices to get the yearly bill.
This is the BASELINE: nothing is optimised yet.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import config                      # our room and equipment settings
from thermal import simulate       # the one-room model from thermal.py

# Where the input files are, and where the result goes
ROOT = Path(__file__).resolve().parents[1]
LOADS = ROOT / "data" / "processed" / "heat_loads_2023.csv"
TARIFFS = ROOT / "data" / "processed" / "tariffs_hourly_2023.csv"
OUTPUT = ROOT / "data" / "processed" / "baseline_site_2023.csv"

# City of Cape Town 2026/27 charges, excluding VAT
DEMAND_CHARGE = 254.76        # Large User: per kVA of each month's peak
CAPACITY_CHARGE = 39.00       # Large User: per kVA of notified demand, monthly
LARGE_SERVICE = 2519.88       # Large User: fixed amount per month
SMALL_SERVICE = 4204.18       # Small Power User 1: fixed amount per month


#electricity used by the whole site 
def site_demand(seed=1):
    """Simulate all 100 rooms one by one and add up their hourly electricity."""
    loads = pd.read_csv(LOADS)             # heat entering the rooms, each hour
    rng = np.random.default_rng(seed)      # random numbers, same on every run
    total = 0                              # running total of electricity
    warmest = -99.0                        # warmest chicken seen so far

    for name, room in config.CATEGORIES.items():       # A, then B, then C
        print(f"Simulating {room['rooms']} rooms of category {name}...")

        for _ in range(room["rooms"]):                 # once for every room
            # Give each room its own timing, so they don't all act together
            start_air = rng.uniform(config.THERMOSTAT_OFF_C, config.THERMOSTAT_ON_C)
            delay = int(rng.integers(0, 106))          # defrost delay, minutes

            r = simulate(loads, name, start_air, delay)    # one room, one year

            total = total + r["energy_kwh"].to_numpy()     # add to the site total
            warmest = max(warmest, r["chicken_c"].max())   # safety check

    print(f"Warmest chicken in any room: {warmest:.1f} C")
    return pd.DataFrame({"timestamp": loads["timestamp"], "site_kwh": total})


#the electricity bill
def main():
    site = site_demand()                        # runs Part 1

    # Put each hour's price next to that hour's electricity
    tariffs = pd.read_csv(TARIFFS)
    site = site.merge(tariffs, on="timestamp")
    assert len(site) == 8760                    # no hours lost

    # Find the highest demand in each month, converted from kW to kVA
    month = pd.to_datetime(site["timestamp"]).dt.month
    monthly_kva = site.groupby(month)["site_kwh"].max() / config.POWER_FACTOR

    # Bill 1: Large User (price changes with the time of day)
    large = {"energy": (site.site_kwh * site.large_user_r_kwh).sum(),
             "demand": DEMAND_CHARGE * monthly_kva.sum(),
             "capacity": CAPACITY_CHARGE * monthly_kva.max() * 12,
             "service": LARGE_SERVICE * 12}

    # Bill 2: Small Power User (same price all day, no demand charge)
    small = {"energy": (site.site_kwh * site.small_user_r_kwh).sum(),
             "service": SMALL_SERVICE * 12}

    site.to_csv(OUTPUT, index=False, float_format="%.4f")  

    print(f"Electricity per year : {site.site_kwh.sum()/1000:,.0f} MWh")
    print(f"Highest hourly demand: {site.site_kwh.max():,.0f} kW")
    for label, bill in [("Large User (time of use)", large), ("Small Power User 1", small)]:
        print(f"{label}: R{sum(bill.values()):,.0f} per year")
        for part, value in bill.items():
            print(f"    {part:9s} R{value:,.0f}")

if __name__ == "__main__":
    main()