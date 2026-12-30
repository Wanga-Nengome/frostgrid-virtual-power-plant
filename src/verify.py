"""
VERIFY: do the savings survive in the detailed, minute-by-minute model?

The optimiser planned each room type's air temperature for every hour.
Here all 100 rooms follow that plan with an ordinary thermostat (1 C either side),
and we check the chicken temperature and the bill again.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import config
from network import DEMAND_CHARGE, CAPACITY_CHARGE, LARGE_SERVICE

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"

def follow_plan(loads, name, target, start_air, delay):
    """One room for one year, with the thermostat set to the planned temperature."""
    hours = pd.to_datetime(loads["timestamp"]).dt.hour.to_numpy()
    outside = loads["outside_c"].to_numpy()
    capacity = np.interp(outside, config.AMBIENT_C, config.COOLING_KW)
    power = np.interp(outside, config.AMBIENT_C, config.POWER_KW)
    inside = (loads[f"door_{name}_kw"] + loads["fans_kw"]
              + loads["small_heaters_kw"] + loads["lights_people_kw"]).to_numpy()
    other = (config.FAN_KW + config.ANCILLARY_KW
             + (loads["lights_people_kw"] > 0) * config.LIGHT_KW
             * config.LIGHT_HOURS / (config.WORK_END - config.WORK_START)).to_numpy()

    L, W, H = config.LENGTH, config.WIDTH, config.HEIGHT
    leak = config.U_VALUE * 2 * (L*W + L*H + W*H)
    store = config.CHICKEN_KG * config.CHICKEN_CP
    exchange = store / (config.CHICKEN_RESPONSE_HOURS * 3600)

    air, chicken, on = start_air, config.ROOM_SETPOINT_C, False
    energy, warmest = np.zeros(len(loads)), -99.0
    # The first 72 hours are a warm-up that is not recorded
    for i, record in [(i, False) for i in range(72)] + [(i, True) for i in range(len(loads))]:
        used = 0.0
        for minute in range(60):
            now = hours[i]*60 + minute
            defrosting = any(0 <= now - (h*60 + delay) < config.DEFROST_MINUTES
                             for h in config.DEFROST_HOURS)
            if air >= target[i] + 1:
                on = True
            elif air <= target[i] - 1:
                on = False
            cooling = on and not defrosting

            heat = leak*(outside[i] - air) + inside[i]*1000
            if defrosting:
                heat += config.DEFROST_KW * config.DEFROST_TO_ROOM * 1000
            from_chicken = exchange * (chicken - air)
            removed = capacity[i]*1000 if cooling else 0
            air += (heat + from_chicken - removed) * 60 / config.AIR_HEAT_CAPACITY
            chicken -= from_chicken * 60 / store
            used += (other[i] + (power[i] if cooling else 0)
                     + (config.DEFROST_KW if defrosting else 0)) / 60
        if record:
            energy[i] = used
            warmest = max(warmest, chicken)
    return energy, warmest

def site_bill(kw, tariffs):
    """Yearly Large User bill for an hourly demand profile."""
    month = pd.to_datetime(tariffs["timestamp"]).dt.month
    monthly_kva = pd.Series(kw).groupby(month.to_numpy()).max() / config.POWER_FACTOR
    return ((kw * tariffs.large_user_r_kwh).sum() + DEMAND_CHARGE * monthly_kva.sum()
            + CAPACITY_CHARGE * monthly_kva.max() * 12 + LARGE_SERVICE * 12)

def main():
    loads = pd.read_csv(DATA / "heat_loads_2023.csv")
    tariffs = pd.read_csv(DATA / "tariffs_hourly_2023.csv")
    plan = pd.read_csv(DATA / "site_optimised_2023.csv")
    normal = pd.read_csv(DATA / "baseline_site_2023.csv")     # from network.py

    rng = np.random.default_rng(1)          # same room timings as the baseline
    total, warmest = np.zeros(8760), -99.0
    for name, room in config.CATEGORIES.items():
        print(f"Checking {room['rooms']} rooms of category {name}...")
        target = plan[f"air_{name}_c"].to_numpy()
        for _ in range(room["rooms"]):
            start_air = rng.uniform(config.THERMOSTAT_OFF_C, config.THERMOSTAT_ON_C)
            delay = int(rng.integers(0, 106))
            energy, chicken = follow_plan(loads, name, target, start_air, delay)
            total += energy
            warmest = max(warmest, chicken)

    before = site_bill(normal.site_kwh.to_numpy(), tariffs)
    after = site_bill(total, tariffs)
    print(f"Warmest chicken : {warmest:.1f} C (limit {config.CHICKEN_MAX_C} C)")
    print(f"Electricity     : {normal.site_kwh.sum()/1000:,.0f} -> {total.sum()/1000:,.0f} MWh")
    print(f"Highest demand  : {normal.site_kwh.max():,.0f} -> {total.max():,.0f} kW")
    print(f"Yearly bill     : R{before:,.0f} -> R{after:,.0f}")
    print(f"Verified saving : R{before - after:,.0f} ({(before - after)/before:.1%})")

if __name__ == "__main__":
    main()