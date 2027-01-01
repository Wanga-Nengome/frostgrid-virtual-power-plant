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
        color=alt.condition(alt.datum[value] >= 0, alt.value("#22D3EE"), alt.value("#F87171")),
        tooltip=["Option", alt.Tooltip(f"{value}:Q", format=fmt)])
    labels = base.mark_text(align="left", dx=4, color="#E8EDF2").encode(text=alt.Text(f"{value}:Q", format=fmt))
    st.altair_chart((bars + labels).properties(height=45 * len(data)), width="stretch")


CYAN, GREEN, AMBER, RED, GREY = "#22D3EE", "#34D399", "#FBBF24", "#F87171", "#94A3B8"

STYLE = """
<style>
.hero {border:1px solid #1F2A37; border-radius:16px; padding:28px; margin-bottom:12px;
       background:linear-gradient(135deg,#06202B 0%,#050505 70%);}
.hero h1 {margin:0; padding:0; font-size:2.6rem; display:flex; align-items:center; gap:14px;}
.hero h1 svg {width:44px; height:44px;}
.tag {color:#22D3EE; font-size:1.15rem; margin:6px 0 10px;}
.chip {display:inline-block; border:1px solid #334155; border-radius:999px; padding:3px 12px;
       margin:8px 6px 0 0; font-size:.82rem; color:#CBD5E1;}
.chip.warn {border-color:#FBBF24; color:#FBBF24;}
.grid {display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr)); gap:14px;
       margin:8px 0 18px;}
.card {background:#0F141A; border:1px solid #1F2A37; border-top:3px solid var(--c,#22D3EE);
       border-radius:12px; padding:18px;}
.card .label {color:#94A3B8; font-size:.85rem;}
.card .big {font-size:1.9rem; font-weight:700; color:var(--c,#E8EDF2); margin:2px 0;}
.card .title {font-size:1.1rem; font-weight:700; margin-bottom:6px;}
.card .note {color:#CBD5E1; font-size:.9rem;}
.card table {width:100%; border-collapse:collapse; font-size:.92rem;}
.card td {padding:5px 0; border:0; border-bottom:1px solid #1F2A37;}
.card td + td {text-align:right; font-weight:600;}
</style>
"""


def cards(items):
    """A row of cards that wraps on small screens. items: (colour, html inside)."""
    inner = "".join(f'<div class="card" style="--c:{c}">{body}</div>' for c, body in items)
    st.markdown(f'<div class="grid">{inner}</div>', unsafe_allow_html=True)


def kpi(label, big, note):
    return (f'<div class="label">{label}</div><div class="big">{big}</div>'
            f'<div class="note">{note}</div>')


def facts(title, rows):
    body = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows)
    return f'<div class="title">{title}</div><table>{body}</table>'


def time_chart(frame, series, colours, y_title, shade=None, height=340):
    """Lines over one day. series: {name in legend: column in frame}."""
    long = pd.concat([pd.DataFrame({"Hour": frame["hour"].to_numpy(), "Line": name,
                                    "Value": frame[col].to_numpy()})
                      for name, col in series.items()])
    lines = alt.Chart(long).mark_line(strokeWidth=2.5).encode(
        x=alt.X("Hour:Q", title="Hour of the day", scale=alt.Scale(domain=[0, 24]),
                axis=alt.Axis(values=list(range(0, 25, 2)))),
        y=alt.Y("Value:Q", title=y_title),
        color=alt.Color("Line:N", title=None, legend=alt.Legend(orient="bottom", labelLimit=300),
                        scale=alt.Scale(domain=list(series), range=colours)),
        tooltip=["Line", "Hour", alt.Tooltip("Value:Q", format=".1f")])
    chart = lines if shade is None else shade + lines
    st.altair_chart(chart.properties(height=height).interactive(bind_y=False), width="stretch")


LOGO = ROOT / "app" / "logo.svg"
st.set_page_config(page_title="FrostGrid", page_icon=str(LOGO), layout="wide")
needed = [RESULTS / "bills_2023.csv", RESULTS / "sensitivity_money.csv",
          RESULTS / "sensitivity_rooms.csv", DATA / "site_optimised_2023.csv",
          DATA / "site_profiles_2023.csv"]
missing = [p.name for p in needed if not p.exists()]
if missing:
    st.error("Run the model scripts first. Missing: " + ", ".join(missing))
    st.stop()

bills = pd.read_csv(needed[0]).set_index("case")
rooms = pd.read_csv(needed[2])
profiles = pd.read_csv(needed[4])
base_table, _ = evaluate(bills, "saving_vs_best_r", finance.RATE, 0.0)
cheapest = bills[["large_user_r", "small_user_r"]].min(axis=1)

normal, only, both = (bills.loc["1. Normal"], bills.loc["2. Normal + solar"],
                      bills.loc["4. Smart cooling + solar"])
bill_normal = cheapest["1. Normal"]
bill_only = cheapest["2. Normal + solar"]
bill_both = cheapest["4. Smart cooling + solar"]
saving = bill_normal - bill_both
s, b = base_table.loc["Solar only"], base_table.loc["Smart + solar"]
best_npv = base_table["NPV"].idxmax()

st.markdown(STYLE + f"""
<div class="hero">
<h1>{LOGO.read_text()} FrostGrid</h1>
<div class="tag">Intelligent energy optimisation for cold-chain infrastructure</div>
<div>Frozen chicken must stay at {config.CHICKEN_MAX_C} °C or colder, day and night, and the
electricity to do that is expensive. FrostGrid is a computer simulation of 100 cold rooms that
tests whether solar power, smarter cooling and batteries can lower the bill
without letting the chicken warm up.</div>
<span class="chip">Cape Town</span><span class="chip">100 cold rooms</span>
<span class="chip">2023 weather</span><span class="chip">2026/27 tariffs</span>
<span class="chip">20-year assessment</span><span class="chip">Rand, excluding VAT</span>
<span class="chip warn">Research simulation, not measured results</span>
</div>""", unsafe_allow_html=True)

tabs = st.tabs(["Overview", "Compare options", "Investment tool",
                "A day in operation", "Risks", "About"])

# ================= OVERVIEW =================
with tabs[0]:
    st.subheader("What was tested")
    cards([
        (AMBER, '<div class="title">Rooftop solar</div><div class="note">'
                f"{config.SOLAR_KWP:.0f} kWp of panels on the cold room roofs make electricity "
                "during the day. Spare power is not sold back.</div>"),
        (CYAN, '<div class="title">Smart cooling</div><div class="note">Rooms are cooled ahead '
               "of time when power is cheap or sunny. The compressors then take turns, so they "
               "do not all draw power at once.</div>"),
        (GREEN, '<div class="title">Battery (optional)</div><div class="note">Stores spare or '
                "cheap electricity for later. Tested at 250 and 500 kWh.</div>"),
    ])

    st.subheader("The two main investments")
    peak_only, peak_both = only["peak_kw_30min"], both["peak_kw_30min"]
    def option_rows(t, bill, peak, grid):
        return [("Paid upfront", money(t["Capital"])), ("Electricity bill a year", money(bill)),
                ("Saved a year", money(bill_normal - bill)),
                ("Payback", f"{t['Payback (years)']} years"),
                ("NPV over 20 years at 10%", money(t["NPV"])),
                ("Peak demand from grid", f"{peak:.0f} kW"),
                ("Bought from grid a year", f"{grid:,.0f} MWh")]
    cards([(AMBER, facts("Solar only", option_rows(s, bill_only, peak_only, only["grid_mwh"]))),
           (CYAN, facts("Smart cooling + solar",
                        option_rows(b, bill_both, peak_both, both["grid_mwh"])))])
    st.markdown(
        f"**Which is better?** On return for the money, **{best_npv.lower()}** has the highest "
        f"NPV. Adding smart cooling costs {money(b['Capital'] - s['Capital'])} more upfront and "
        f"saves a further {money(bill_only - bill_both)} a year, with a "
        f"{peak_only - peak_both:.0f} kW lower peak. NPV is today's value of 20 years of savings "
        "minus all costs, so above zero means it earns more than 10% a year.")

    def name_of(series, high=True):
        return series.idxmax() if high else series.idxmin()
    peaks = pd.Series({NAMES[i]: bills.loc[i, "peak_kw_30min"] for i in bills.index[1:]})
    savings = base_table["Saving in year 1"]
    st.dataframe(pd.DataFrame(
        [("Highest NPV", best_npv, money(base_table.loc[best_npv, "NPV"])),
         ("Highest yearly saving", name_of(savings), money(savings.max())),
         ("Lowest upfront cost", name_of(base_table["Capital"], False),
          money(base_table["Capital"].min())),
         ("Lowest peak demand", name_of(peaks, False), f"{peaks.min():.0f} kW")],
        columns=["If you want", "Choose", "Result"]).set_index("If you want"), width="stretch")

    st.subheader("Smart cooling + solar compared with normal operation")
    solar_made = profiles["solar_kw"].sum() * 0.5 / 1000
    solar_used = (profiles["smart_kw"] - profiles["grid_kw"]).sum() * 0.5 / 1000
    warm_smart = profiles["smart_hottest_c"].max()
    warm_normal = profiles["normal_hottest_c"].max()
    cards([
        (CYAN, kpi("Electricity bill a year", money(bill_both),
                   f"Normal operation: {money(bill_normal)}")),
        (GREEN, kpi("Saved a year", money(saving), f"{saving / bill_normal:.0%} lower bill")),
        (CYAN, kpi("Highest demand from grid", f"{peak_both:.0f} kW",
                   f"{normal['peak_kw_30min'] - peak_both:.0f} kW lower than "
                   f"{normal['peak_kw_30min']:.0f} kW")),
        (CYAN, kpi("Bought from the grid a year", f"{both['grid_mwh']:,.0f} MWh",
                   f"{normal['grid_mwh'] - both['grid_mwh']:,.0f} MWh less, mostly thanks to solar")),
        (AMBER, kpi("Solar made a year", f"{solar_made:,.0f} MWh",
                    f"{solar_used:,.0f} MWh used on site, {solar_made - solar_used:,.0f} MWh unused")),
        (GREEN if warm_smart <= config.CHICKEN_MAX_C else RED,
         kpi("Warmest chicken", f"{warm_smart:.1f} °C", f"Limit {config.CHICKEN_MAX_C} °C")),
    ])

    st.subheader("A day of electricity use")
    day = st.date_input("Choose a day in 2023", pd.Timestamp("2023-07-12"),
                        min_value=pd.Timestamp("2023-01-01"),
                        max_value=pd.Timestamp("2023-12-31"), key="overview_day")
    today = profiles[profiles["date"] == str(day)]
    period = pd.read_csv(needed[3], usecols=["timestamp", "period"])
    period = period[period["timestamp"].str.startswith(str(day))]["period"].to_numpy()
    blocks = pd.DataFrame({"start": range(24), "end": range(1, 25), "period": period})
    shade = alt.Chart(blocks[blocks.period == "peak"]).mark_rect(
        opacity=0.18, color=RED).encode(x="start:Q", x2="end:Q")

    st.markdown("**Cooling demand: normal against smart**")
    time_chart(today, {"Normal cooling": "normal_kw", "Smart cooling": "smart_kw"},
               [GREY, CYAN], "kW", shade)
    st.caption("Red shading marks expensive peak hours (none on Sundays). Smart cooling works "
               "harder when power is cheap or sunny and eases off in peak hours. Its total demand "
               "can be higher than normal at midday, because solar is supplying it.")

    st.markdown("**Where the smart system's electricity comes from**")
    time_chart(today, {"Smart cooling demand": "smart_kw", "Solar generated": "solar_kw",
                       "Bought from grid": "grid_kw"}, [CYAN, AMBER, RED], "kW")
    st.caption("Whatever solar does not cover is bought from the grid. Solar above the demand "
               "line is unused. No battery in this case.")

    st.subheader("Food safety")
    over = int((profiles["smart_hottest_c"] > config.CHICKEN_MAX_C).sum() // 2)
    cards([
        (GREEN if over == 0 else RED, kpi("Smart + solar: warmest chicken",
                                          f"{warm_smart:.1f} °C",
                                          f"{config.CHICKEN_MAX_C - warm_smart:.1f} °C below the limit")),
        (GREY, kpi("Normal operation: warmest chicken", f"{warm_normal:.1f} °C",
                   f"{config.CHICKEN_MAX_C - warm_normal:.1f} °C below the limit")),
        (GREEN if over == 0 else RED, kpi("Hours above the limit (smart + solar)", f"{over}",
                                          f"{1 - over / 8760:.1%} of the year within limit")),
    ])
    daily = profiles.groupby("date", as_index=False)[["smart_hottest_c", "normal_hottest_c"]].max()
    long = pd.concat([pd.DataFrame({"Date": pd.to_datetime(daily["date"]), "Line": name,
                                    "Value": daily[col] if col else float(config.CHICKEN_MAX_C)})
                      for name, col in [("Normal operation", "normal_hottest_c"),
                                        ("Smart + solar", "smart_hottest_c"), ("Limit", None)]])
    st.altair_chart(alt.Chart(long).mark_line().encode(
        x=alt.X("Date:T", title=None),
        y=alt.Y("Value:Q", title="°C", scale=alt.Scale(zero=False)),
        color=alt.Color("Line:N", title=None, legend=alt.Legend(orient="bottom"),
                        scale=alt.Scale(domain=["Normal operation", "Smart + solar", "Limit"],
                                        range=[GREY, CYAN, RED])),
        tooltip=["Line", "Date:T", alt.Tooltip("Value:Q", format=".2f")]
    ).properties(height=300), width="stretch")
    st.caption("Warmest chicken in any of the 100 rooms each day, checked once an hour in the "
               "simulation. This is a modelled result, not a measurement in a real cold room.")

    st.subheader("Assumptions and data sources")
    cards([
        (GREY, facts("Data", [("Weather", "Copernicus ERA5, 2023"),
                              ("Tariffs", "City of Cape Town, 2026/27"),
                              ("Solar panel", "JA Solar, 650 W"),
                              ("Cooling unit", "Copeland ZXL020BE")])),
        (GREY, facts("Money", [("Period", f"{finance.YEARS} years"),
                               ("Discount rate", f"{finance.RATE:.0%}"),
                               ("Yearly upkeep", f"{finance.UPKEEP:.0%} of capital"),
                               ("Electricity price rises", "none in base case")])),
        (AMBER, '<div class="title">Keep in mind</div><div class="note">Not validated against a '
                "real cold room. The smart control cost is an estimate, not a quote. Bills use "
                "the cheaper of two tariffs. The cheaper one for smart + solar has no demand "
                "charge, so its lower peak does not reduce that bill. See the Risks and About "
                "tabs.</div>"),
    ])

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
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(strokeDash=[6, 4], color="#E8EDF2").encode(y="y:Q")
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
        opacity=0.18, color=RED).encode(x="start:Q", x2="end:Q")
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
              "kW", [GREY, CYAN, AMBER])

    st.subheader(f"Temperatures in a category {room} room")
    st.write("The air is cooled before peak hours and drifts up during them. "
             "The chicken changes much more slowly.")
    day_chart({"Room air": smart_plan.loc[pick, f"air_{room}_c"].to_numpy(),
               "Chicken": smart_plan.loc[pick, f"chicken_{room}_c"].to_numpy(),
               "Chicken limit": [config.CHICKEN_MAX_C] * 24},
              "°C", [CYAN, GREEN, RED])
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
