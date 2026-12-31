"""
SENSITIVITY (money): do the conclusions survive different cost assumptions?

One value is changed at a time. All results are NPV over 20 years, compared with
normal operation on its cheapest tariff, with no electricity price rises.
"""
from pathlib import Path
import pandas as pd
import finance

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

# label in bills.py, short name, solar?, control?, battery kWh
OPTIONS = [("2. Normal + solar", "Solar", True, False, 0),
           ("3. Smart cooling", "Smart", False, True, 0),
           ("4. Smart cooling + solar", "Smart+solar", True, True, 0),
           ("5. Case 4 + 250 kWh", "+250 kWh", True, True, 250)]

# test name: the finance settings it changes
TESTS = {
    "Base case": {},
    "Control cost R1.0m": {"ROOM_HARDWARE": 7500, "CENTRAL_SYSTEM": 250000},
    "Control cost R3.0m": {"ROOM_HARDWARE": 22500, "CENTRAL_SYSTEM": 750000},
    "Solar 20% cheaper": {"SOLAR_R_PER_W": 12.75 * 0.8},
    "Solar 20% dearer": {"SOLAR_R_PER_W": 12.75 * 1.2},
    "Discount rate 8%": {"RATE": 0.08},
    "Discount rate 14%": {"RATE": 0.14},
}

def npv(bills, case, solar, control, kwh):
    smart = bills.loc["3. Smart cooling", "saving_vs_best_r"] if control else 0
    flows = finance.cash_flows(bills.loc[case, "saving_vs_best_r"], smart,
                               solar, control, kwh, 0.0)
    return finance.value(flows, finance.RATE)

def main():
    bills = pd.read_csv(RESULTS / "bills_2023.csv").set_index("case")

    print("NPV in R millions")
    print(f"{'Test':22s}" + "".join(f"{o[1]:>13s}" for o in OPTIONS) + "   Best")
    rows = []
    for test, changes in TESTS.items():
        original = {name: getattr(finance, name) for name in changes}
        for name, new in changes.items():
            setattr(finance, name, new)                 # change the assumption

        values = {o[1]: npv(bills, o[0], o[2], o[3], o[4]) for o in OPTIONS}
        best = max(values, key=values.get)
        print(f"{test:22s}" + "".join(f"{v/1e6:13.2f}" for v in values.values())
              + f"   {best}")
        rows.append({"test": test, **values, "best": best})

        for name, old in original.items():
            setattr(finance, name, old)                 # put it back

    pd.DataFrame(rows).to_csv(RESULTS / "sensitivity_money.csv",
                              index=False, float_format="%.0f")

    # What would the control system have to cost for smart cooling to break even?
    base = npv(bills, "3. Smart cooling", False, True, 0)
    cost_now = finance.ROOM_HARDWARE * 100 + finance.CENTRAL_SYSTEM
    per_rand = (finance.CONTINGENCY + 1
                + finance.UPKEEP * finance.value([0] + [1]*finance.YEARS, finance.RATE))
    print(f"\nSmart cooling alone breaks even if the control system costs "
          f"R{(cost_now + base/per_rand)/1e6:.2f}m or less.")

if __name__ == "__main__":
    main()