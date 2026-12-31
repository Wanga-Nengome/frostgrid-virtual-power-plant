"""All room and equipment settings in one place."""

# ============ ROOM STRUCTURE ============
LENGTH, WIDTH, HEIGHT = 6.0, 4.0, 3.0   # metres
U_VALUE = 0.18                          # panel heat leak, W/m2.K (assumed)
DOOR_WIDTH, DOOR_HEIGHT = 1.2, 2.0      # metres
CURTAIN_EFFECTIVENESS = 0.80            # strip curtain (assumed)

# ============ PRODUCT ============
CHICKEN_KG = 5000                       # per room
CHICKEN_CP = 1550                       # J/kg.K (ASHRAE)
CHICKEN_RESPONSE_HOURS = 12             # assumed, very uncertain
CHICKEN_MAX_C = -18
ROOM_SETPOINT_C = -22

# ============ ROOM CATEGORIES ============
CATEGORIES = {
    "A": {"rooms": 40, "openings": 4,  "minutes": 2},
    "B": {"rooms": 35, "openings": 8,  "minutes": 3},
    "C": {"rooms": 25, "openings": 12, "minutes": 5},
}

# ============ EQUIPMENT 1: CONDENSING UNIT (outside) ============
# Copeland ZXL020BE-TFD: compressor + condenser + condenser fan
# Rated values at -30 C evaporating
AMBIENT_C = [27, 32, 38, 43, 48]        # outside temperature
COOLING_KW = [2.48, 2.37, 2.20, 2.06, 1.91]   # heat it can remove
POWER_KW = [1.58, 1.75, 1.98, 2.21, 2.49]     # electricity it uses

# ============ EQUIPMENT 2: EVAPORATOR (inside, assumed) ============
FAN_KW = 0.25                           # evaporator fans
DEFROST_KW = 2.0                        # defrost heater
DEFROSTS_PER_DAY = 2
DEFROST_MINUTES = 15

# ============ EQUIPMENT 3: LIGHTING (assumed) ============
LIGHT_KW = 0.10
LIGHT_HOURS = 0.5                       # per day

# ============ PEOPLE (heat only, assumed) ============
PERSON_KW = 0.30
PERSON_HOURS = 0.5                      # per day

# ============ EQUIPMENT 4: SMALL HEATERS (assumed) ============
# Door frame, drain pipe and pressure relief valve heaters, always on
ANCILLARY_KW = 0.20                     # per room, test 0 to 0.3

# ============ DAILY SCHEDULE (assumed) ============
WORK_START, WORK_END = 8, 17            # doors and people, every day
DEFROST_HOURS = [2, 22]                 # 02:00 and 22:00

# ============ HEAT THAT STAYS IN THE ROOM (assumed) ============
ANCILLARY_TO_ROOM = 0.50
DEFROST_TO_ROOM = 0.60

# ============ THERMAL MODEL (assumed) ============
AIR_HEAT_CAPACITY = 2.0e6               # air, panels and racking, J/K
THERMOSTAT_ON_C, THERMOSTAT_OFF_C = -21, -23

POWER_FACTOR = 0.90                     # assumed, converts kW to kVA

# ============ ROOFTOP SOLAR ============
# JA Solar JAM72D42-650, 2.465 x 1.134 m, flat-ish rows facing north
PANEL_KW = 0.650
PANELS_PER_ROOF = 6
SOLAR_KWP = PANEL_KW * PANELS_PER_ROOF * 100     # 390 kWp

if __name__ == "__main__":
    total = sum(c["rooms"] for c in CATEGORIES.values())
    assert total == 100, f"Expected 100 rooms, got {total}"
    assert len(AMBIENT_C) == len(COOLING_KW) == len(POWER_KW)
    area = 2 * (LENGTH*WIDTH + LENGTH*HEIGHT + WIDTH*HEIGHT)
    print("Rooms:", total)
    print("Surface area:", area, "m2")
    print("Heat leak per degree:", round(U_VALUE * area, 2), "W")