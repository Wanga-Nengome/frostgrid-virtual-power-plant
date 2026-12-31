
"""
FINANCE: does each option repay what it costs over 20 years?

HOW TO READ THE RESULTS
  Capital          : paid on day one, including 10% contingency.
  Net, no discount : all savings minus all costs over 20 years.
  NPV at 10%       : same, but later money counts for less. Above 0 = worthwhile.
  Payback          : years to get the money back. "never" = not within 20 years.

TWO BASELINES
  Large User       : normal operation on the time-of-use tariff.
  Cheapest tariff  : normal operation on whichever tariff costs less (fairer).

ASSUMPTIONS TO CHECK
  - All rand values exclude VAT. Run bills.py first.
  - Smart control costs (R1.6M with contingency) are estimates, not supplier quotes.
  - Upkeep is 3% of capital a year for solar, control and battery.
  - Battery: 10% capacity added in years 5 and 15, replaced in year 10.
  - Solar and battery inverters are replaced in year 15.
  - Savings come from one weather year (2023) and 2026/27 tariffs.
  - Price rises (4% case) apply to savings only, not to future costs.

NOT INCLUDED
  - Tax benefits, loan interest and resale value of equipment.
  - Payment for exported solar electricity.
  - A bigger grid connection or City approval costs.
  - Replacing control hardware during the 20 years.

LIMITS OF THE SAVINGS
  - The optimiser knows the whole year in advance, so real savings may be lower.
  - The cold room model has not been checked against a real cold room.
"""


from pathlib import Path
import pandas as pd
import config

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

YEARS, RATE = 20, 0.10
CONTINGENCY = 0.10              # extra on all first-day costs
UPKEEP = 0.03                   # yearly, share of capital cost

# Solar
SOLAR_R_PER_W = 12.75           # installed, including its inverter
FRAMES_R_PER_W = 1.00           # extra roof frames over cold rooms (estimate)
SOLAR_INVERTER_R_PER_W = 1.50   # replacement in year 15 (estimate)
SOLAR_AGEING = 0.005            # output lost each year (assumed)

# Smart control (estimates, not quotes)
ROOM_HARDWARE = 10000           # sensors, relays, communication, installation
CENTRAL_SYSTEM = 454545         # controller, software, logging, integration

# Battery
BATTERY_R_PER_KWH = 5000        # GreenCape 2026 installed cost
BATTERY_INVERTER_R_PER_KW = 2000
AUGMENT_SHARE, AUGMENT_YEARS = 0.10, (5, 15)
BATTERY_REPLACE_YEAR = 10
INVERTER_REPLACE_YEAR = 15


def cash_flows(saving, smart_saving, solar, control, battery_kwh, rise):
    """Money in and out, year 0 to year 20."""
    solar_w = config.SOLAR_KWP * 1000 if solar else 0
    kw = battery_kwh * 0.5
    solar_cost = solar_w * (SOLAR_R_PER_W + FRAMES_R_PER_W)
    control_cost = ROOM_HARDWARE * 100 + CENTRAL_SYSTEM if control else 0
    battery_cost = battery_kwh * BATTERY_R_PER_KWH + kw * BATTERY_INVERTER_R_PER_KW
    capital = solar_cost + control_cost + battery_cost

    solar_saving = saving - smart_saving if solar else 0    # part that ages
    other_saving = saving - solar_saving

    flows = [-capital * (1 + CONTINGENCY)]
    for year in range(1, YEARS + 1):
        income = ((other_saving + solar_saving * (1 - SOLAR_AGEING)**(year - 1))
                  * (1 + rise)**(year - 1))
        cost = UPKEEP * capital
        if year in AUGMENT_YEARS:
            cost += AUGMENT_SHARE * battery_kwh * BATTERY_R_PER_KWH
        if year == BATTERY_REPLACE_YEAR:
            cost += battery_kwh * BATTERY_R_PER_KWH
        if year == INVERTER_REPLACE_YEAR:
            cost += solar_w * SOLAR_INVERTER_R_PER_W + kw * BATTERY_INVERTER_R_PER_KW
        flows.append(income - cost)
    return flows


def value(flows, rate):
    """Today's value of all the cash flows."""
    return sum(f / (1 + rate)**year for year, f in enumerate(flows))


def payback(flows, rate):
    """First point where the money is recovered and stays recovered, in years."""
    total, result = 0, None
    for year, f in enumerate(flows):
        before = total
        total += f / (1 + rate)**year
        if total < 0:
            result = None
        elif result is None and year > 0:
            result = year - 1 + (-before) / (total - before)
    return "never" if result is None else f"{result:.1f}"


def main():
    bills = pd.read_csv(RESULTS / "bills_2023.csv")
    # label in bills.py, short name, solar?, control?, battery kWh
    options = [("2. Normal + solar", "Solar only", True, False, 0),
               ("3. Smart cooling", "Smart cooling only", False, True, 0),
               ("4. Smart cooling + solar", "Smart + solar", True, True, 0),
               ("5. Case 4 + 250 kWh", "Smart + solar + 250 kWh", True, True, 250),
               ("5. Case 4 + 500 kWh", "Smart + solar + 500 kWh", True, True, 500)]
    bills = bills.set_index("case")
    smart = bills.loc["3. Smart cooling"]

    rows = []
    for baseline, column in [("Large User", "saving_vs_large_r"),
                             ("cheapest tariff", "saving_vs_best_r")]:
        for rise in (0.0, 0.04):
            print(f"\nBaseline: normal on {baseline} | electricity price rise {rise:.0%} a year")
            print(f"{'Option':25s}{'Capital':>9s}{'Net, no discount':>18s}{'NPV at 10%':>12s}"
                  f"{'Payback':>9s}{'at 10%':>8s}")
            for case, name, solar, control, kwh in options:
                flows = cash_flows(bills.loc[case, column], smart[column] if control else 0,
                                   solar, control, kwh, rise)
                capital = -flows[0]
                net, npv = value(flows, 0), value(flows, RATE)
                simple, discounted = payback(flows, 0), payback(flows, RATE)
                print(f"{name:25s}{capital/1e6:8.2f}m{net/1e6:17.2f}m{npv/1e6:11.2f}m"
                      f"{simple:>9s}{discounted:>8s}")
                rows.append((baseline, rise, name, capital, net, npv, simple, discounted))

    pd.DataFrame(rows, columns=["baseline", "price_rise", "option", "capital_r",
                                "net_20yr_r", "npv_10pct_r", "payback_years",
                                "discounted_payback_years"]
                 ).to_csv(RESULTS / "finance_2023.csv", index=False, float_format="%.2f")

if __name__ == "__main__":
    main()