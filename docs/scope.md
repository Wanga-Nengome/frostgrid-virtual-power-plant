# FrostGrid: research scope

**Status:** Version 1.1, 29 December 2026. Simulation study; no results yet.

## Title
Mathematical optimisation of energy costs in a network of 100 frozen chicken cold rooms using coordinated pre-cooling and central solar power.

## Research question
Under Cape Town weather, refrigeration performance and electricity tariffs, what combination of room schedules, room-air setpoints, PV capacity and battery capacity minimises the annual cost of refrigerating 100 cold rooms without compromising product temperature?

## Objectives
1. Estimate the hourly and annual electricity demand of the network.
2. Measure how far coordination can shift or reduce peak demand and cost.
3. Measure the value of central solar PV.
4. Test whether a battery improves lifetime economics.
5. Test how tariffs and assumptions change the results.

## Scope
**Included:** three room categories, one-year simulation (2023 weather), refrigeration heat loads, central PV, grid backup, optional battery, two tariffs, capital and operating cost, NPV and payback.

**Excluded:** construction, live equipment control, pipework and component design, freezing of fresh chicken, variable inventory, machine learning, payment for exported electricity.

## Reference system
| Item | Value |
|---|---|
| Rooms | 100, each 6 x 4 x 3 m |
| Panels | 150 mm PU, effective U = 0.18 W/m2.K including joints (assumed) |
| Chicken | 5,000 kg per room, frozen |
| Product limit | -18°C or colder at all times |
| Conventional room air | -22°C |
| Optimised room air | -24 to -20°C; sensitivity -25 to -18°C |
| Doorway | 1.2 x 2.0 m with strip curtains |

R638's general frozen food limit is -12°C. The -18°C limit is a stricter project criterion.

## Room categories (assumed)
| Category | Rooms | Openings per day | Minutes each |
|---|---|---|---|
| A | 40 | 4 | 2 |
| B | 35 | 8 | 3 |
| C | 25 | 12 | 5 |

## Base values
| Input | Base | Sensitivity |
|---|---|---|
| Chicken specific heat | 1.55 kJ/kg.K | 1.77 |
| Freezing point | -2.8°C | context only |
| Chicken response time | 12 h (assumed) | 6 to 72 h |
| Strip curtain effectiveness | 0.80 | up to 0.95 |
| Defrost | two 15-minute cycles a day (assumed) | frequency and energy |
| Fan power | 0.25 kW per room (assumed) | 0.15 to 0.40 |
| Real discount rate | 10% | 8 to 14% |

## Equipment
Copeland ZXL020BE-TFD (R404A, 50 Hz), provisional. Performance below 27°C ambient is held at the 27°C value (assumption). Also test capacity 10% lower. The evaporator is not yet matched.

## Tariffs
City of Cape Town 2026/27: Small Power User 1 (comparator) and Large User Low Voltage time-of-use. Rates exclude VAT. Eligibility and public holiday treatment must be confirmed.

## Scenarios (run on both tariffs)
| Code | Supply | Operation |
|---|---|---|
| S0 | Grid | Conventional |
| S1 | Grid | Optimised |
| S2 | Solar + grid | Conventional |
| S3 | Solar + grid | Optimised |
| S4 | Solar + grid + battery | Optimised |

PV candidates: 100 to 500 kWp. Battery candidates: 0 to 1,000 kWh.

## Method
Linear or mixed-integer optimisation in Pyomo with HiGHS. Minimise energy and demand charges subject to temperature, refrigeration capacity, power, solar and battery limits. Results are reported every 30 minutes. Investment is assessed over 20 years.

## Data quality and limits
Every input is labelled measured, manufacturer rated, published, calculated or assumed. Model outputs are never called measured. Without real cold room logs, the model is verified but not validated. Weather data is hourly, so 30-minute values are interpolated.
