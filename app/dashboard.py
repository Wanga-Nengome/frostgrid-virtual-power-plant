"""
FrostGrid dashboard. Run with:  streamlit run app/dashboard.py
It only reads saved results, so run the model scripts first.
"""
import sys
from pathlib import Path
import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))        # so we can use our own scripts
import config
import finance

DATA = ROOT / "data" / "processed"
RESULTS = ROOT / "results"

# The options we compare: label in bills.py, name, solar?, control?, battery kWh
OPTIONS = [("2. Normal + solar", "Solar only", True, False, 0),
           ("3. Smart cooling", "Smart cooling only", False, True, 0),
           ("4. Smart cooling + solar", "Smart + solar", True, True, 0),
           ("5. Case 4 + 250 kWh", "Smart + solar + 250 kWh battery", True, True, 250),
           ("5. Case 4 + 500 kWh", "Smart + solar + 500 kWh battery", True, True, 500)]
ORDER = ["Normal operation"] + [o[1] for o in OPTIONS]
NAMES = {"1. Normal": "Normal operation", **{o[0]: o[1] for o in OPTIONS}}
CONTROL_TODAY = finance.ROOM_HARDWARE * 100 + finance.CENTRAL_SYSTEM
CONTROL_WITH_EXTRA = round(CONTROL_TODAY * (1 + finance.CONTINGENCY), -4)


def money(value):
    """R4,450,000 -> R4.45m"""
    value = round(value / 1e6, 2) + 0.0          # avoids showing "-R0.00m"
    return f"{'-' if value < 0 else ''}R{abs(value):.2f}m"


def evaluate(bills, column, rate, rise):
    """Capital, savings, NPV and payback for every option."""
    rows, flows_by_name = [], {}
    for case, name, solar, control, kwh in OPTIONS:
        smart = bills.loc["3. Smart cooling", column] if control else 0
        flows = finance.cash_flows(bills.loc[case, column], smart, solar, control, kwh, rise)
        rows.append({"Option": name,
                     "Capital": -flows[0],
                     "Saving in year 1": bills.loc[case, column],
                     "Net gain, 20 years": sum(flows),
                     "NPV": finance.value(flows, rate),
                     "Payback (years)": finance.payback(flows, 0)})
        flows_by_name[name] = flows
    return pd.DataFrame(rows).set_index("Option"), flows_by_name


def show_table(table):
    shown = table.copy()
    for col in ["Capital", "Saving in year 1", "Net gain, 20 years", "NPV"]:
        shown[col] = shown[col].map(money)
    st.dataframe(shown, width="stretch")


def bar(data, value, title, order=ORDER, fmt=",.2f"):
    """Horizontal bar chart with the number written on each bar."""
    base = alt.Chart(data).encode(
        y=alt.Y("Option:N", sort=order, title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X(f"{value}:Q", title=title))
    bars = base.mark_bar().encode(
        color=alt.condition(alt.datum[value] >= 0, alt.value("#0B6E99"), alt.value("#C0392B")),
        tooltip=["Option", alt.Tooltip(f"{value}:Q", format=fmt)])
    labels = base.mark_text(align="left", dx=4).encode(text=alt.Text(f"{value}:Q", format=fmt))
    st.altair_chart((bars + labels).properties(height=45 * len(data)), width="stretch")


st.set_page_config(page_title="FrostGrid", page_icon="❄️", layout="wide")
needed = [RESULTS / "bills_2023.csv", RESULTS / "sensitivity_money.csv",
          RESULTS / "sensitivity_rooms.csv", DATA / "site_optimised_2023.csv"]
missing = [p.name for p in needed if not p.exists()]
if missing:
    st.error("Run the model scripts first. Missing: " + ", ".join(missing))
    st.stop()

bills = pd.read_csv(needed[0]).set_index("case")
rooms = pd.read_csv(needed[2])
base_table, _ = evaluate(bills, "saving_vs_best_r", finance.RATE, 0.0)
cheapest = bills[["large_user_r", "small_user_r"]].min(axis=1)

st.title("❄️ FrostGrid")
st.markdown("**What should a cold storage business with 100 frozen chicken rooms invest in?**")
st.caption("A simulation for Cape Town using 2023 weather and 2026/27 electricity tariffs. "
           "Rand values exclude VAT. The model has not been checked against a real cold room.")

tabs = st.tabs(["Overview", "Compare options", "Investment tool",
                "A day in operation", "Risks", "About"])

# ================= OVERVIEW =================
with tabs[0]:
    best_return = base_table["NPV"].idxmax()
    both = bills.loc["4. Smart cooling + solar"]
    normal = bills.loc["1. Normal"]

    left, right = st.columns(2)
    with left.container(border=True):
        st.markdown("#### 💰 Best return on money")
        st.markdown(f"### {best_return}")
        st.write(f"NPV {money(base_table.loc[best_return, 'NPV'])} · pays back in "
                 f"{base_table.loc[best_return, 'Payback (years)']} years")
    with right.container(border=True):
        low = base_table.loc["Smart + solar"]
        st.markdown("#### ⚡ Lower bill and peak, without a battery")
        st.markdown("### Smart cooling + solar")
        st.write(f"Saves {money(low['Saving in year 1'])} a year · NPV {money(low['NPV'])}")

    a, b, c, d = st.columns(4)
    saving = cheapest["1. Normal"] - cheapest["4. Smart cooling + solar"]
    a.metric("Yearly bill: normal", money(cheapest["1. Normal"]))
    b.metric("Yearly bill: smart + solar", money(cheapest["4. Smart cooling + solar"]),
             f"-{saving / cheapest['1. Normal']:.0%}", delta_color="inverse")
    c.metric("Peak demand", f"{both['peak_kw_30min']:.0f} kW",
             f"{both['peak_kw_30min'] - normal['peak_kw_30min']:.0f} kW", delta_color="inverse")
    d.metric("Electricity from the grid", f"{both['grid_mwh']:,.0f} MWh",
             f"{both['grid_mwh'] - normal['grid_mwh']:,.0f} MWh", delta_color="inverse")

    warmest = rooms.set_index("test").loc["Base case", "warmest_chicken"]
    if warmest <= config.CHICKEN_MAX_C:
        st.success(f"Food safety (base case): warmest chicken {warmest:.1f} °C, "
                   f"limit {config.CHICKEN_MAX_C} °C.")
    else:
        st.error(f"Food safety: warmest chicken {warmest:.1f} °C is above the limit.")
    st.info("Smart control cost is an assumption, not a supplier quote. "
            "See the Risks tab for what could change these results.")

# ================= COMPARE =================
with tabs[1]:
    st.subheader("Yearly electricity bill")
    st.write("Each option on whichever of the two tariffs is cheaper for it.")
    yearly = pd.DataFrame({"Option": [NAMES[i] for i in cheapest.index],
                           "Bill": cheapest.to_numpy() / 1e6})
    bar(yearly, "Bill", "R millions a year")

    st.subheader("Value of each investment (NPV at 10%)")
    st.write("Above zero means it repays its cost and earns more than 10% a year.")
    bar(base_table.reset_index().assign(NPVm=lambda t: t.NPV / 1e6),
        "NPVm", "R millions", ORDER[1:])
    show_table(base_table)
    st.caption("Against normal operation on its cheapest tariff, with no price rises.")

# ================= INVESTMENT TOOL =================
with tabs[2]:
    st.write("Change the assumptions. The answer updates immediately.")
    c1, c2, c3 = st.columns(3)
    solar_w = c1.number_input("Solar, installed (R per watt)", 5.0, 30.0, 12.75, 0.25)
    control = c1.number_input("Smart control system (R, including contingency)",
                              0, 8_000_000, int(CONTROL_WITH_EXTRA), 100_000)
    battery = c2.number_input("Battery (R per kWh)", 1000, 12000, 5000, 250)
    upkeep = c2.slider("Upkeep (% of capital per year)", 0.0, 6.0, 3.0, 0.5) / 100
    rate = c3.slider("Discount rate (%)", 0, 20, 10) / 100
    rise = c3.slider("Electricity price rise per year (%)", 0, 10, 0) / 100
    baseline = st.radio("Compare with normal operation on",
                        ["Cheapest tariff", "Large User tariff"], horizontal=True)

    # Use the chosen values, then put the originals back
    names = ["SOLAR_R_PER_W", "ROOM_HARDWARE", "CENTRAL_SYSTEM",
             "BATTERY_R_PER_KWH", "UPKEEP"]
    original = {n: getattr(finance, n) for n in names}
    before_extra = control / (1 + finance.CONTINGENCY)
    new = [solar_w, before_extra * 0.7 / 100, before_extra * 0.3, battery, upkeep]
    for n, value in zip(names, new):
        setattr(finance, n, value)
    column = "saving_vs_best_r" if baseline == "Cheapest tariff" else "saving_vs_large_r"
    table, flows = evaluate(bills, column, rate, rise)
    for n, value in original.items():
        setattr(finance, n, value)

    winner = table["NPV"].idxmax()
    if table["NPV"].max() > 0:
        st.success(f"Best investment with these values: **{winner}** "
                   f"(NPV {money(table.loc[winner, 'NPV'])})")
    else:
        st.warning("None of the options repays its cost with these values.")
    show_table(table)

    st.subheader("Money over 20 years (not discounted)")
    st.write("Where a line crosses zero, the investment has paid for itself.")
    cash = pd.concat([pd.DataFrame({"Year": range(len(f)), "Option": name,
                                    "Total": pd.Series(f).cumsum() / 1e6})
                      for name, f in flows.items()])
    lines = alt.Chart(cash).mark_line(point=True).encode(
        x=alt.X("Year:Q"), y=alt.Y("Total:Q", title="R millions"),
        color=alt.Color("Option:N", sort=ORDER[1:],
                        legend=alt.Legend(orient="bottom", columns=3, labelLimit=260)),
        tooltip=["Option", "Year", alt.Tooltip("Total:Q", format=".2f")])
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(strokeDash=[6, 4]).encode(y="y:Q")
    st.altair_chart((lines + zero).properties(height=380), width="stretch")

# ================= A DAY =================
with tabs[3]:
    normal_plan = pd.read_csv(DATA / "site_normal_2023.csv")
    smart_plan = pd.read_csv(DATA / "site_optimised_2023.csv")
    solar = pd.read_csv(DATA / "solar_1kwp_2023.csv")

    c1, c2 = st.columns(2)
    day = c1.date_input("Day", pd.Timestamp("2023-07-12"),
                        min_value=pd.Timestamp("2023-01-01"),
                        max_value=pd.Timestamp("2023-12-31"))
    room = c2.selectbox("Room category", list(config.CATEGORIES),
                        help="A has the fewest door openings, C the most.")
    pick = normal_plan["timestamp"].str.startswith(str(day)).to_numpy()
    hours = list(range(24))
    peak = pd.DataFrame({"start": hours, "end": [h + 1 for h in hours],
                         "period": smart_plan.loc[pick, "period"].to_numpy()})
    shade = alt.Chart(peak[peak.period == "peak"]).mark_rect(
        opacity=0.15, color="#C0392B").encode(x="start:Q", x2="end:Q")
    hour_axis = alt.X("Hour:Q", title="Hour of the day", scale=alt.Scale(domain=[0, 24]))

    def day_chart(series, y_title, colours):
        long = pd.concat([pd.DataFrame({"Hour": hours, "Line": name, "Value": values})
                          for name, values in series.items()])
        lines = alt.Chart(long).mark_line(point=True).encode(
            x=hour_axis, y=alt.Y("Value:Q", title=y_title, scale=alt.Scale(zero=False)),
            color=alt.Color("Line:N", title=None, legend=alt.Legend(orient="bottom"),
                            scale=alt.Scale(domain=list(series), range=colours)),
            tooltip=["Line", "Hour", alt.Tooltip("Value:Q", format=".1f")])
        st.altair_chart((shade + lines).properties(height=330), width="stretch")

    st.subheader("Site demand and solar")
    st.write("Red shading marks expensive peak hours (none on Sundays). "
             "Smart cooling moves demand out of them.")
    day_chart({"Normal demand": normal_plan.loc[pick, "site_kw"].to_numpy(),
               "Smart cooling demand": smart_plan.loc[pick, "site_kw"].to_numpy(),
               "Solar output": solar.loc[pick, "pv_kw_per_kwp"].to_numpy() * config.SOLAR_KWP},
              "kW", ["#8C9BA5", "#0B6E99", "#E6A100"])

    st.subheader(f"Temperatures in a category {room} room")
    st.write("The air is cooled before peak hours and drifts up during them. "
             "The chicken changes much more slowly.")
    day_chart({"Room air": smart_plan.loc[pick, f"air_{room}_c"].to_numpy(),
               "Chicken": smart_plan.loc[pick, f"chicken_{room}_c"].to_numpy(),
               "Chicken limit": [config.CHICKEN_MAX_C] * 24},
              "°C", ["#0B6E99", "#1E8449", "#C0392B"])
    st.caption("These two charts use the optimiser's simplified hourly model, "
               "without solar-aware planning.")

# ================= RISKS =================
with tabs[4]:
    st.subheader("If the rooms are different from what we assumed")
    for r in rooms.itertuples():
        if pd.isna(r.normal_bill):
            st.error(f"{r.test}: no cooling plan can keep the chicken within the limit.")
        elif r.warmest_chicken > config.CHICKEN_MAX_C:
            st.error(f"{r.test}: the chicken reaches {r.warmest_chicken:.1f} °C.")
    shown = rooms.rename(columns={
        "test": "Test", "normal_bill": "Normal bill", "save_smart": "Smart saves",
        "save_both": "Smart + solar saves", "npv_solar": "NPV solar",
        "npv_smart": "NPV smart", "npv_both": "NPV smart + solar",
        "warmest_chicken": "Warmest chicken (°C)"}).set_index("Test")
    for col in shown.columns[:-1]:
        shown[col] = shown[col].map(lambda v: "no solution" if pd.isna(v) else money(v))
    st.dataframe(shown, width="stretch")

    st.subheader("If costs are different from what we assumed (NPV)")
    costs = pd.read_csv(needed[1])
    costs["test"] = costs["test"].replace({
        "Control cost R1.0m": "Control cost R1.1m",
        "Control cost R3.0m": "Control cost R3.3m"})
    costs = costs.rename(columns={"test": "Test", "Solar": "Solar only",
                                  "Smart": "Smart only", "Smart+solar": "Smart + solar",
                                  "+250 kWh": "+ 250 kWh battery",
                                  "best": "Best"}).set_index("Test")
    for col in costs.columns[:-1]:
        costs[col] = costs[col].map(money)
    st.dataframe(costs, width="stretch")
    st.caption("Control costs here include 10% contingency.")

# ================= ABOUT =================
with tabs[5]:
    st.markdown(f"""
#### Question
Can coordinated pre-cooling, solar and batteries reduce electricity cost and peak demand
for 100 frozen chicken cold rooms without letting the chicken get warmer than
{config.CHICKEN_MAX_C} °C?

#### Method
1. Calculate the heat entering each room, every hour.
2. Simulate room air and chicken temperatures minute by minute.
3. Plan the cooling with mathematical optimisation (Pyomo and HiGHS).
4. Coordinate the 100 rooms so they do not all run at once.
5. Add solar and batteries, calculate bills, then 20-year cash flows.

#### Main assumptions
- 40, 35 and 25 rooms with low, medium and high door use
- {config.CHICKEN_KG:,} kg of chicken per room, {config.CHICKEN_RESPONSE_HOURS} hour temperature response
- {config.SOLAR_KWP:.0f} kWp of rooftop solar (estimated from ERA5 weather data)
- No payment for exported solar

#### Limitations
- Not validated against a real cold room.
- The optimiser knows the whole year's weather in advance.
- Tax benefits, loan costs, resale value and grid connection upgrades are left out.
""")
    st.caption("Weather data: Copernicus Climate Change Service (ERA5).")
