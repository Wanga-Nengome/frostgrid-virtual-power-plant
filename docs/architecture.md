# FrostGrid: system architecture

```mermaid
flowchart TD
    A[Raw inputs: ERA5, PVGIS, tariffs, input register] --> B[Data cleaning and checks]
    B --> C[Heat load and equipment model]
    C --> D[Thermal model: room air and chicken]
    D --> E[Baseline: conventional control]
    D --> F[Optimiser: Pyomo and HiGHS]
    G[Solar and battery models] --> F
    E --> H[Scenario comparison]
    F --> H
    H --> I[Finance and sensitivity]
    I --> J[Dashboard and report]
    F -. safety check .-> D
```

## Where each part lives
| Folder | Contents |
|---|---|
| `data/raw` | Downloaded files, never edited |
| `data/inputs` | Input register |
| `data/processed` | Cleaned data made by code |
| `src/weather.py` | Unit and time zone conversion |
| `src/loads.py` | Heat loads and equipment performance |
| `src/thermal.py` | Room air and chicken temperatures |
| `src/tariffs.py` | Tariff periods and charges |
| `src/solar_battery.py` | PV and battery |
| `src/optimise.py` | Optimisation model |
| `src/finance.py` | Cash flows, NPV, payback |
| `notebooks` | Exploration and charts |
| `tests` | Automated checks |
| `results` | Figures and tables |
| `app` | Streamlit dashboard |
| `docs` | Scope, roadmap, architecture |

The `src` files are planned and will be written as the weeks progress.

## Data flow rules
- Times are stored in UTC and converted to South African time for tariffs.
- Every optimised schedule is re-run through the thermal model to confirm temperatures.
- Results are produced by code, so they can be reproduced.
