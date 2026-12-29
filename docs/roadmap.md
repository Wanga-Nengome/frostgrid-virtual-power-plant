# FrostGrid: 12-week development roadmap

**Research question:** Can coordinated pre-cooling, central solar PV and battery storage reduce electricity cost and grid peak demand for 100 frozen chicken cold rooms in Cape Town, while keeping the chicken at -18°C or colder?

**Working rules, every week**

- Work on branches and review each other's pull requests.
- Test every calculation before building on it.
- Label every input as measured, manufacturer rated, published, calculated or assumed.
- Never edit raw data.
- Write up the week's method, results and problems before moving on.

---

## Phase 1: Research foundation and data (Weeks 1-2)

### Week 1: Establish the technical foundation

**Objective:** Define exactly what FrostGrid will build and how the software will be organised.

**Work**

- Finalise the research question, objectives and boundaries.
- Review the research scope and list every required model input.
- Agree the room-air range: -24 to -20°C, with a wider -25 to -18°C sensitivity case.
- Finalise the GitHub folder structure and documentation files.
- Set up Python, VS Code, Git Bash and a virtual environment.
- Add dependencies, using Pyomo and highspy for optimisation.
- Agree the branch and pull request workflow.

**Deliverables**

- Final scope document in `docs/`.
- System architecture sketch.
- Development environment working on both laptops.
- Organised repository with a README.

**Platforms:** GitHub, VS Code, Python, Git Bash.

### Week 2: Complete, clean and validate the data

**Objective:** Turn the collected information into consistent model inputs.

**Work**

- Keep the downloaded ERA5 file unchanged in `data/raw/`.
- Download 2023 PVGIS solar data for latitude -34.0, longitude 18.5.
- Convert temperatures from kelvin to °C and solar radiation from J/m² to kWh/m².
- Convert UTC to South African time and align to one hourly calendar.
- Check for missing values, duplicates and incorrect units.
- Review the input register and apply the agreed base values.
- Prepare both tariffs in a form Python can read, including seasons and peak hours.
- Follow up on public holidays, tariff eligibility, evaporator data and costs.
- Check that categories A, B and C total 100 rooms.

**Deliverables**

- Cleaned datasets in `data/processed/`.
- Data-cleaning scripts.
- Assumptions register with test ranges.
- Short data-quality report.

**Platforms:** Python, pandas, Jupyter, PVGIS, Excel.

---

## Phase 2: Prove the method on one room (Weeks 3-5)

### Week 3: Heat loads and equipment check

**Objective:** Find the cooling each category needs and whether the equipment can supply it.

**Work**

- Calculate room geometry and heat gains through walls, roof and floor.
- Calculate door infiltration using the ASHRAE method, including strip curtains.
- Add fan, lighting, people and defrost loads.
- Calculate hourly and peak loads for categories A, B and C.
- Compare peak load with compressor and evaporator capacity.
- Hold 27°C compressor performance constant below 27°C, and record this assumption.
- Test capacity at 10% below the rated values.

**Deliverables**

- Heat-load model and load breakdown charts.
- Equipment suitability note.
- Unit tests for the load calculations.

**Platforms:** Python, NumPy, pandas, pytest.

### Week 4: Cold room thermal model

**Objective:** Model how room air and chicken temperatures change over time.

**Work**

- Represent room air and chicken as separate temperatures.
- Include product thermal mass and air and structure heat storage.
- Use internal time steps of 1 minute and report results every 30 minutes.
- Simulate conventional thermostat control at -22°C.
- Switch the compressor off and measure how long each room can coast.
- Test both room-air ranges to see how much load can be shifted.
- Vary the chicken response time, which is highly uncertain.

**Deliverables**

- Working thermal model.
- Documented governing equations.
- Temperature-response plots.
- Energy-balance checks and unit tests.

**Platforms:** Python, NumPy, SciPy, Matplotlib, pytest.

### Week 5: One-room optimisation

**Objective:** Get the whole method working at a small scale.

**Work**

- Define the decision variables: cooling power in each time step.
- Define the objective: minimise energy and demand charges.
- Add temperature, capacity and power constraints.
- Require the final temperatures to be no warmer than the starting ones, to avoid false savings.
- Optimise one room for one day, then one month.
- Run the optimised schedule through the detailed thermal model to confirm it is safe.
- Compare with conventional control on both tariffs.

**Deliverables**

- Mathematical formulation in `docs/`.
- Working Pyomo model.
- Graph of tariff, compressor power, air temperature and chicken temperature.
- First baseline versus optimised comparison.

**Platforms:** Python, Pyomo, HiGHS, Jupyter.

**Checkpoint:** If savings are tiny or limits are broken, find out why before continuing.

---

## Phase 3: Scale up and compare (Weeks 6-9)

### Week 6: Baseline annual simulation

**Objective:** Establish how 100 cold rooms behave without coordination.

**Work**

- Simulate a full year of conventional operation.
- Model 40 category A, 35 category B and 25 category C rooms.
- Vary door and defrost timing so rooms do not move in artificial lockstep.
- Calculate annual energy, peak demand and cost on both tariffs.
- Check temperature compliance and energy balances.

**Deliverables**

- Full-year baseline results.
- Combined demand profile.
- Baseline cost report.
- Verification notes.

**Platforms:** Python, pandas, NumPy, Matplotlib, pytest.

### Week 7: Coordinated optimisation

**Objective:** Schedule all 100 rooms together.

**Work**

- Represent the three categories with continuous cooling power.
- Optimise against the combined demand.
- Solve month by month, carrying temperatures forward.
- Check separately whether individual rooms can follow the schedule without restarting together.
- Compare coordinated with conventional operation.

**Deliverables**

- Coordinated optimisation model.
- First optimised full year.
- Demand, peak and cost comparison.

**Platforms:** Python, Pyomo, HiGHS, pandas.

### Week 8: Solar integration

**Objective:** Measure what central solar adds.

**Work**

- Scale the 1 kWp PVGIS output to 100-500 kWp.
- Add solar to both conventional and optimised operation.
- Calculate grid imports, solar used on site and solar wasted.
- Assume no payment for exported electricity.
- Check the demand peak in each month.

**Deliverables**

- Solar model.
- Sizing comparison.
- Charts of demand and solar generation.

**Platforms:** Python, Pyomo, HiGHS, Matplotlib.

### Week 9: Battery and complete scenarios

**Objective:** Measure what storage adds and compare every case.

**Work**

- Model charging, discharging, state of charge and losses.
- Enforce power and usable-capacity limits, with no simultaneous charge and discharge.
- Test battery sizes from 0 to 1,000 kWh.
- Run the five scenarios on both tariffs:
  - S0: grid only, conventional.
  - S1: grid only, optimised.
  - S2: solar and grid, conventional.
  - S3: solar and grid, optimised.
  - S4: solar, grid and battery, optimised.
- Check temperature compliance in every run.

**Deliverables**

- Battery model and tests.
- Scenario comparison dataset.
- PV and battery sizing results.
- Tariff comparison.

**Platforms:** Python, Pyomo, HiGHS, pandas, Plotly.

---

## Phase 4: Assessment and release (Weeks 10-12)

### Week 10: Financial assessment

**Objective:** Decide whether the system is economically worthwhile.

**Work**

- Estimate PV, battery, inverter, control and installation costs.
- Estimate maintenance and replacement costs.
- Calculate annual savings against the baseline.
- Build 20-year cash flows at a 10% real discount rate.
- Calculate NPV and simple and discounted payback.
- Keep the VAT basis consistent.

**Deliverables**

- Financial model.
- Capital and operating cost breakdown.
- Investment comparison.

**Platforms:** Python, pandas, Excel for independent checks.

### Week 11: Sensitivity, verification and report

**Objective:** Establish how far the conclusions can be trusted.

**Work**

- Vary door use, insulation and chicken thermal properties.
- Vary equipment capacity, battery efficiency and costs.
- Vary discount rate and electricity price escalation.
- Run all automated tests and energy balances.
- Validate against real temperature logs if you can obtain them; otherwise state that the model is not validated.
- Assemble the report from the weekly write-ups.

**Deliverables**

- Sensitivity analysis.
- Verification and testing report.
- Final assumptions register.
- Full report draft.

**Platforms:** Python, pytest, pandas, Matplotlib.

### Week 12: Dashboard and release

**Objective:** Package the research into a usable, reproducible deliverable.

**Work**

- Build a dashboard from the real simulation outputs.
- Add scenario selection and comparison.
- Show demand, temperature, solar, battery and financial results with units and assumptions.
- Finalise the README, documentation and report.
- Have another person reproduce the results from the instructions.
- Make the repository public once private data and copyrighted files are removed.

**Deliverables**

- FrostGrid dashboard.
- Final results and figures.
- Research report.
- Version 1.0 GitHub release.

**Platforms:** Streamlit, Plotly, Python, GitHub.

---

**If time runs short:** simplify the dashboard first, not testing or sensitivity analysis.
