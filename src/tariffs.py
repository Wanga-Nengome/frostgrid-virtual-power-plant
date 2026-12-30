"""Make an hourly electricity price list for 2023 using Cape Town 2026/27 tariffs."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "processed" / "tariffs_hourly_2023.csv"

# Large User Low Voltage, R/kWh excluding VAT: (high season, low season)
LARGE_USER = {"peak": (7.7970, 3.6258),
              "standard": (2.4492, 2.3302),
              "off-peak": (1.8549, 1.8549)}
SMALL_USER = 2.9406          # Small Power User 1, same price all day
HIGH_SEASON = [6, 7, 8]      # June to August

def period(t):
    """Return peak, standard or off-peak for one hour."""
    hour, day = t.hour, t.day_of_week      # Monday = 0, Sunday = 6
    if day <= 4:                         # weekdays
        if 7 <= hour < 9 or 18 <= hour < 21:
            return "peak"
        if 6 <= hour < 22:
            return "standard"
    elif day == 5:                       # Saturday
        if 7 <= hour < 12 or 18 <= hour < 20:
            return "standard"
    elif 18 <= hour < 20:                # Sunday
        return "standard"
    return "off-peak"

def main():
    times = pd.date_range("2023-01-01", periods=8760, freq="h", tz="Africa/Johannesburg")
    rows = []
    for t in times:                      # go through the year one hour at a time
        p = period(t)
        season = "high" if t.month in HIGH_SEASON else "low"
        price = LARGE_USER[p][0 if season == "high" else 1]
        rows.append((t, season, p, price, SMALL_USER))

    out = pd.DataFrame(rows, columns=["timestamp", "season", "period",
                                      "large_user_r_kwh", "small_user_r_kwh"])
    assert len(out) == 8760
    out.to_csv(OUTPUT, index=False)

    print("Saved", len(out), "rows to", OUTPUT.name)
    print(out["period"].value_counts().to_string())

if __name__ == "__main__":
    main()