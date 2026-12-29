"""Clean the raw ERA5 file and save an hourly weather file in South African time."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "processed" / "weather_2023.csv"

def main():
    # 1. Read the raw file
    raw_file = next((ROOT / "data" / "raw").glob("reanalysis-era5*.csv"))
    raw = pd.read_csv(raw_file)
    time_col = "valid_time" if "valid_time" in raw.columns else "time"

    # 2. Change UTC to South African time
    times = pd.to_datetime(raw[time_col], utc=True).dt.tz_convert("Africa/Johannesburg")

    # 3. Convert the units
    clean = pd.DataFrame({
        "timestamp": times,
        "temp_c": raw["t2m"] - 273.15,
        "dewpoint_c": raw["d2m"] - 273.15,
        "ghi_w_m2": raw["ssrd"].clip(lower=0) / 3600,
        "cloud_cover": raw["tcc"],
    }).sort_values("timestamp")

    # 4. Keep 2023 only
    clean = clean[clean["timestamp"].dt.year == 2023].reset_index(drop=True)

    # 5. Check the data
    assert len(clean) == 8760, f"Expected 8760 hours, got {len(clean)}"
    assert not clean["timestamp"].duplicated().any(), "Duplicate timestamps"
    assert not clean.isna().any().any(), "Missing values"

    # 6. Save the clean file
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    clean.to_csv(OUTPUT, index=False, float_format="%.2f")

    print("Saved", len(clean), "rows to", OUTPUT.name)
    print("Temperature range:", round(clean.temp_c.min(), 1), "to", round(clean.temp_c.max(), 1), "C")
    print("Annual sunshine:", round(clean.ghi_w_m2.sum() / 1000), "kWh/m2")

if __name__ == "__main__":
    main()