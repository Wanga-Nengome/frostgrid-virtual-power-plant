"""Estimate the hourly output of 1 kWp of solar panels from the clean weather file."""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
WEATHER = ROOT / "data" / "processed" / "weather_2023.csv"
OUTPUT = ROOT / "data" / "processed" / "solar_1kwp_2023.csv"

LAT, LON = -34.0, 18.5
TILT = 10          # degrees from flat, facing north
LOSSES = 0.14      # system losses

def sun_position(times_utc):
    """Return the cosines of the sun's angle to flat ground and to the panel."""
    day = times_utc.day_of_year.values
    hour = times_utc.hour.values + times_utc.minute.values / 60
    b = 2 * np.pi * (day - 1) / 365
    # Tilt of the earth towards the sun (radians) and clock correction (minutes)
    dec = (0.006918 - 0.399912*np.cos(b) + 0.070257*np.sin(b)
           - 0.006758*np.cos(2*b) + 0.000907*np.sin(2*b)
           - 0.002697*np.cos(3*b) + 0.00148*np.sin(3*b))
    eot = 229.18 * (0.000075 + 0.001868*np.cos(b) - 0.032077*np.sin(b)
                    - 0.014615*np.cos(2*b) - 0.04089*np.sin(2*b))
    angle = np.radians(15 * (hour + LON/15 + eot/60 - 12))
    lat = np.radians(LAT)
    flat = np.sin(lat)*np.sin(dec) + np.cos(lat)*np.cos(dec)*np.cos(angle)
    # A north-facing panel in the south acts like flat ground at latitude + tilt
    eff = np.radians(LAT + TILT)
    panel = np.sin(eff)*np.sin(dec) + np.cos(eff)*np.cos(dec)*np.cos(angle)
    return flat, panel

def diffuse_share(kt):
    """Erbs method: share of sunshine that is scattered by the sky."""
    middle = 0.9511 - 0.1604*kt + 4.388*kt**2 - 16.638*kt**3 + 12.336*kt**4
    return np.where(kt <= 0.22, 1 - 0.09*kt, np.where(kt <= 0.8, middle, 0.165))

def main():
    # 1. Read the clean weather
    w = pd.read_csv(WEATHER, parse_dates=["timestamp"])
    ghi = w["ghi_w_m2"].values

    # 2. Find the sun's position at the middle of each hour
    middle = pd.DatetimeIndex(w["timestamp"]).tz_convert("UTC") - pd.Timedelta("30min")
    cos_flat, cos_panel = sun_position(middle)
    sun_up = cos_flat > 0.065     # ignore the sun very close to the horizon

    # 3. Split sunshine into direct and scattered parts
    top = 1367 * (1 + 0.033*np.cos(2*np.pi*middle.day_of_year.values/365))
    kt = np.clip(ghi / (top * np.maximum(cos_flat, 0.065)), 0, 1)
    diffuse = np.where(sun_up, ghi * diffuse_share(kt), ghi)
    direct_normal = np.where(sun_up, (ghi - diffuse) / np.maximum(cos_flat, 0.065), 0)

    # 4. Add up what lands on the tilted panel: direct, sky and ground reflection
    tilt = np.radians(TILT)
    on_panel = (direct_normal * np.clip(cos_panel, 0, None)
                + diffuse * (1 + np.cos(tilt)) / 2
                + ghi * 0.25 * (1 - np.cos(tilt)) / 2)

    # 5. Convert to electricity (hot panels produce less)
    cell_temp = w["temp_c"].values + 0.03 * on_panel
    power = on_panel / 1000 * (1 - 0.0029 * (cell_temp - 25)) * (1 - LOSSES)

    out = pd.DataFrame({"timestamp": w["timestamp"],
                        "panel_w_m2": on_panel,
                        "pv_kw_per_kwp": np.clip(power, 0, None)})

    # 6. Check and save
    assert len(out) == 8760, f"Expected 8760 hours, got {len(out)}"
    assert not out.isna().any().any(), "Missing values"
    out.to_csv(OUTPUT, index=False, float_format="%.4f")

    print("Saved", len(out), "rows to", OUTPUT.name)
    print("Annual output:", round(out.pv_kw_per_kwp.sum()), "kWh per kWp")
    print("Highest hour:", round(out.pv_kw_per_kwp.max(), 2), "kW per kWp")

if __name__ == "__main__":
    main()