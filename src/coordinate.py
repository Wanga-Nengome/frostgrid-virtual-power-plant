"""
COORDINATE: stop too many compressors from running at the same time.

All 100 rooms are simulated together, minute by minute. Each month has a site
power limit: the peak the optimiser planned. If too many rooms want to cool,
the warmest ones (compared with their target) go first and the rest wait.

Four cases are compared, so we know where any saving really comes from.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import config
from network import DEMAND_CHARGE, CAPACITY_CHARGE, LARGE_SERVICE

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"

URGENT_C = 3.0           # this far above target, a room may always cool
MIN_RUN = 3              # minutes a compressor must run once started (assumed)
MIN_REST = 3             # minutes it must rest once stopped (assumed)

def simulate_site(loads, targets, limit_kw, seed=1):
    """All rooms for one year. targets: planned air temperature (rooms x hours)."""
    stamp = pd.to_datetime(loads["timestamp"])
    hours = stamp.dt.hour.to_numpy()
    outside = loads["outside_c"].to_numpy()
    capacity = np.interp(outside, config.AMBIENT_C, config.COOLING_KW) * 1000
    power = np.interp(outside, config.AMBIENT_C, config.POWER_KW)

    names = [n for n, c in config.CATEGORIES.items() for _ in range(c["rooms"])]
    count = len(names)
    inside = np.array([(loads[f"door_{n}_kw"] + loads["fans_kw"]
                        + loads["small_heaters_kw"] + loads["lights_people_kw"]) * 1000
                       for n in names])
    other = (config.FAN_KW + config.ANCILLARY_KW
             + (loads["lights_people_kw"] > 0) * config.LIGHT_KW
             * config.LIGHT_HOURS / (config.WORK_END - config.WORK_START)).to_numpy()

    # Each room's own timing (same random values as network.py and verify.py)
    rng = np.random.default_rng(seed)
    air, delay = np.zeros(count), np.zeros(count, dtype=int)
    for k in range(count):
        air[k] = rng.uniform(config.THERMOSTAT_OFF_C, config.THERMOSTAT_ON_C)
        delay[k] = rng.integers(0, 106)

    L, W, H = config.LENGTH, config.WIDTH, config.HEIGHT
    leak = config.U_VALUE * 2 * (L*W + L*H + W*H)
    store = config.CHICKEN_KG * config.CHICKEN_CP
    exchange = store / (config.CHICKEN_RESPONSE_HOURS * 3600)

    chicken = np.full(count, float(config.ROOM_SETPOINT_C))
    on = np.zeros(count, dtype=bool)
    site, warmest = np.zeros(len(loads)), -99.0
    half_hour = np.zeros((len(loads), 2))       # average kW in each half hour
    hottest = np.zeros(len(loads))              # warmest chicken in any room, each hour
    running = np.zeros(count, dtype=bool)       # is each compressor on now?
    timer = np.full(count, 60)                  # minutes since it last switched
    starts = np.zeros((count, len(loads)), dtype=int)   # starts per hour

    # The first 72 hours are a warm-up that is not recorded
    for i, record in [(i, False) for i in range(72)] + [(i, True) for i in range(len(loads))]:
        used = 0.0
        for minute in range(60):
            since = [hours[i]*60 + minute - (h*60 + delay) for h in config.DEFROST_HOURS]
            defrosting = np.any([(s >= 0) & (s < config.DEFROST_MINUTES) for s in since], axis=0)

            # What each thermostat wants
            gap = air - targets[:, i]
            on = np.where(gap >= 1, True, np.where(gap <= -1, False, on))
            # Compressor protection: finish a minimum run, or a minimum rest
            must_run = running & (timer < MIN_RUN) & ~defrosting
            must_rest = ~running & (timer < MIN_REST)
            cooling = (on | must_run) & ~defrosting & ~must_rest

            # The coordinator: how many compressors fit under the limit?
            fixed_kw = count*other[i] + defrosting.sum()*config.DEFROST_KW
            allowed = max(int((limit_kw[i] - fixed_kw) / power[i]), 0)
            if cooling.sum() > allowed:
                urgent = cooling & (must_run | (gap > URGENT_C)
                                    | (chicken > config.CHICKEN_MAX_C - 0.5))
                waiting = np.flatnonzero(cooling & ~urgent)
                spare = max(allowed - urgent.sum(), 0)
                first = waiting[np.argsort(-gap[waiting])][:spare]
                cooling = urgent.copy()
                cooling[first] = True

            # Remember what each compressor did, for the protection rules
            if record:
                starts[:, i] += cooling & ~running
            timer = np.where(cooling != running, 1, timer + 1)
            running = cooling

            # Update the temperatures of all rooms
            heat = leak*(outside[i] - air) + inside[:, i]
            heat += defrosting * config.DEFROST_KW * config.DEFROST_TO_ROOM * 1000
            from_chicken = exchange * (chicken - air)
            air = air + (heat + from_chicken - cooling*capacity[i]) * 60 / config.AIR_HEAT_CAPACITY
            chicken = chicken - from_chicken * 60 / store
            used += (fixed_kw + cooling.sum()*power[i]) / 60
            if record:
                half_hour[i, minute // 30] += (fixed_kw + cooling.sum()*power[i]) / 30
        if record:
            site[i] = used
            hottest[i] = chicken.max()
            warmest = max(warmest, chicken.max())
    simulate_site.half_hour = half_hour.ravel()
    simulate_site.hottest = hottest
    return site, warmest, starts.max()

def site_bill(kw, tariffs):
    """Yearly Large User bill for an hourly demand profile."""
    month = pd.to_datetime(tariffs["timestamp"]).dt.month.to_numpy()
    monthly_kva = pd.Series(kw).groupby(month).max() / config.POWER_FACTOR
    return ((kw * tariffs.large_user_r_kwh).sum() + DEMAND_CHARGE * monthly_kva.sum()
            + CAPACITY_CHARGE * monthly_kva.max() * 12 + LARGE_SERVICE * 12)

def main():
    loads = pd.read_csv(DATA / "heat_loads_2023.csv")
    tariffs = pd.read_csv(DATA / "tariffs_hourly_2023.csv")
    plan = pd.read_csv(DATA / "site_optimised_2023.csv")
    month = pd.to_datetime(loads["timestamp"]).dt.month

    rooms = config.CATEGORIES
    normal = np.full((100, 8760), float(config.ROOM_SETPOINT_C))
    planned = np.array([plan[f"air_{n}_c"] for n, c in rooms.items() for _ in range(c["rooms"])])
    no_limit = np.full(8760, 1e9)
    limit = plan.groupby("month").site_kw.max().reindex(month).to_numpy()

    cases = {"1. Normal": (normal, no_limit),
             "2. Normal + coordinator": (normal, limit),
             "3. Optimised": (planned, no_limit),
             "4. Optimised + coordinator": (planned, limit)}

    first = None
    for label, (targets, cap) in cases.items():
        kw, warmest, starts = simulate_site(loads, targets, cap)
        cost = site_bill(kw, tariffs)
        first = first or cost
        print(f"{label:27s} bill R{cost:,.0f} | saving {(first-cost)/first:5.1%}"
              f" | peak {kw.max():3.0f} kW | {kw.sum()/1000:,.0f} MWh | warmest chicken {warmest:.1f} C"
              f" | most starts in an hour {starts}")

if __name__ == "__main__":
    main()