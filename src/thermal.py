"""Room air and chicken temperatures under normal thermostat control, 2023."""
from pathlib import Path
import numpy as np
import pandas as pd
import config

ROOT = Path(__file__).resolve().parents[1]
LOADS = ROOT / "data" / "processed" / "heat_loads_2023.csv"
OUTPUT = ROOT / "data" / "processed" / "baseline_rooms_2023.csv"

def simulate(loads, name, start_air=config.ROOM_SETPOINT_C, delay=0):
    """Step through the year one minute at a time for one room category."""
    hours = pd.to_datetime(loads["timestamp"]).dt.hour.to_numpy()
    outside = loads["outside_c"].to_numpy()
    capacity = np.interp(outside, config.AMBIENT_C, config.COOLING_KW)
    power = np.interp(outside, config.AMBIENT_C, config.POWER_KW)
    # Heat from doors and equipment inside the room (kW)
    inside = (loads[f"door_{name}_kw"] + loads["fans_kw"]
              + loads["small_heaters_kw"] + loads["lights_people_kw"]).to_numpy()
    # Electricity used besides the compressor and defrost (kW)
    other = (config.FAN_KW + config.ANCILLARY_KW
             + (loads["lights_people_kw"] > 0) * config.LIGHT_KW
             * config.LIGHT_HOURS / (config.WORK_END - config.WORK_START)).to_numpy()

    L, W, H = config.LENGTH, config.WIDTH, config.HEIGHT
    leak = config.U_VALUE * 2 * (L*W + L*H + W*H)               # W per degree
    chicken_store = config.CHICKEN_KG * config.CHICKEN_CP       # J per degree
    exchange = chicken_store / (config.CHICKEN_RESPONSE_HOURS * 3600)

    air, chicken = start_air, config.ROOM_SETPOINT_C
    on = False
    rows = []
    # The first 72 hours are run twice: a warm-up that is not recorded
    for i, record in [(i, False) for i in range(72)] + [(i, True) for i in range(len(loads))]:
        energy, running, air_max = 0.0, 0, air
        for minute in range(60):
            now = hours[i]*60 + minute
            defrosting = any(0 <= now - (h*60 + delay) < config.DEFROST_MINUTES
                             for h in config.DEFROST_HOURS)
            if air >= config.THERMOSTAT_ON_C:
                on = True
            elif air <= config.THERMOSTAT_OFF_C:
                on = False
            cooling = on and not defrosting

            heat = leak*(outside[i] - air) + inside[i]*1000
            if defrosting:
                heat += config.DEFROST_KW * config.DEFROST_TO_ROOM * 1000
            from_chicken = exchange * (chicken - air)
            removed = capacity[i]*1000 if cooling else 0

            air += (heat + from_chicken - removed) * 60 / config.AIR_HEAT_CAPACITY
            chicken -= from_chicken * 60 / chicken_store

            kw = (other[i] + (power[i] if cooling else 0)
                  + (config.DEFROST_KW if defrosting else 0))
            energy += kw / 60
            running += cooling
            air_max = max(air_max, air)
        if record:
            rows.append((loads["timestamp"][i], air, air_max, chicken, running/60, energy))

    return pd.DataFrame(rows, columns=["timestamp", "air_c", "air_max_c",
                                       "chicken_c", "compressor_share", "energy_kwh"])

def main():
    loads = pd.read_csv(LOADS)
    results = []
    for name in config.CATEGORIES:
        r = simulate(loads, name)
        r.insert(1, "category", name)
        results.append(r)
        too_warm = (r.chicken_c > config.CHICKEN_MAX_C).sum()
        print(f"Room {name}: warmest air {r.air_max_c.max():.1f} C"
              f" | warmest chicken {r.chicken_c.max():.1f} C"
              f" | hours above limit {too_warm}"
              f" | {r.energy_kwh.sum()/365:.1f} kWh per day")
    pd.concat(results).to_csv(OUTPUT, index=False, float_format="%.3f")

if __name__ == "__main__":
    main()