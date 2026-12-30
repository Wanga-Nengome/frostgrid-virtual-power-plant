"""Heat entering one cold room of each category, every hour of 2023."""
from pathlib import Path
import numpy as np
import pandas as pd
import config

ROOT = Path(__file__).resolve().parents[1]
WEATHER = ROOT / "data" / "processed" / "weather_2023.csv"
OUTPUT = ROOT / "data" / "processed" / "heat_loads_2023.csv"

def envelope_load(outside_c):
    """Heat leaking through walls, roof and floor, in kW."""
    L, W, H = config.LENGTH, config.WIDTH, config.HEIGHT
    area = 2 * (L*W + L*H + W*H)
    return config.U_VALUE * area * (outside_c - config.ROOM_SETPOINT_C) / 1000

def air(temp_c, vapour_pa):
    """Energy (J/kg of dry air) and density (kg/m3) of moist air."""
    w = 0.622 * vapour_pa / (101325 - vapour_pa)      # water in the air
    energy = 1006*temp_c + w*(2501000 + 1860*temp_c)
    density = 101325 / (287.05*(temp_c + 273.15)*(1 + 1.608*w)) * (1 + w)
    return energy, density

def open_door_load(outside_c, dewpoint_c):
    """Heat entering while the door is open (Gosney-Olama method), in kW."""
    outside_vapour = 611.2*np.exp(17.62*dewpoint_c/(243.12 + dewpoint_c))
    room_t = config.ROOM_SETPOINT_C
    room_vapour = 0.90 * 611.2*np.exp(22.46*room_t/(272.62 + room_t))   # 90% humidity
    h_out, d_out = air(outside_c, outside_vapour)
    h_room, d_room = air(room_t, room_vapour)
    area = config.DOOR_WIDTH * config.DOOR_HEIGHT
    factor = (2 / (1 + (d_room/d_out)**(1/3)))**1.5
    watts = (0.221 * area * (h_out - h_room) * d_room * (1 - d_out/d_room)**0.5
             * (9.81*config.DOOR_HEIGHT)**0.5 * factor)
    return watts * (1 - config.CURTAIN_EFFECTIVENESS) / 1000

def main():
    w = pd.read_csv(WEATHER)
    hour = pd.to_datetime(w["timestamp"]).dt.hour

    # Which hours are working hours or defrost hours? (1 = yes, 0 = no)
    working = ((hour >= config.WORK_START) & (hour < config.WORK_END)).astype(float)
    defrost = hour.isin(config.DEFROST_HOURS).astype(float)
    work_hours = config.WORK_END - config.WORK_START

    out = pd.DataFrame({"timestamp": w["timestamp"], "outside_c": w["temp_c"]})

    # Heat that is the same for all three room types (average kW in each hour)
    out["envelope_kw"] = envelope_load(w["temp_c"])
    out["fans_kw"] = config.FAN_KW
    out["small_heaters_kw"] = config.ANCILLARY_KW * config.ANCILLARY_TO_ROOM
    out["lights_people_kw"] = working * (config.LIGHT_KW*config.LIGHT_HOURS
                                         + config.PERSON_KW*config.PERSON_HOURS) / work_hours
    out["defrost_kw"] = (defrost * config.DEFROST_KW * config.DEFROST_MINUTES/60
                         * config.DEFROST_TO_ROOM)
    shared = out[["envelope_kw", "fans_kw", "small_heaters_kw",
                  "lights_people_kw", "defrost_kw"]].sum(axis=1)

    # Cooling available: compressor rating, less the time lost to defrost
    capacity = np.interp(w["temp_c"], config.AMBIENT_C, config.COOLING_KW)
    available = capacity * (1 - defrost * config.DEFROST_MINUTES/60)

    door_when_open = open_door_load(w["temp_c"], w["dewpoint_c"])

    for name, room in config.CATEGORIES.items():
        open_share = working * room["openings"]*room["minutes"] / (work_hours*60)
        door = door_when_open * open_share
        total = shared + door
        out[f"door_{name}_kw"] = door
        out[f"total_{name}_kw"] = total
        print(f"Room {name}: average {total.mean():.2f} kW | busiest hour {total.max():.2f} kW"
              f" | door share {door.sum()/total.sum():.0%}"
              f" | compressor at most {(total/available).max():.0%} busy")

    assert len(out) == 8760 and not out.isna().any().any()
    out.to_csv(OUTPUT, index=False, float_format="%.3f")

if __name__ == "__main__":
    main()