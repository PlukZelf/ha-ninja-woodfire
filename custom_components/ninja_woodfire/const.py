"""Constants for the Ninja Woodfire integration."""

from dataclasses import dataclass

DOMAIN = "ninja_woodfire"

# Advertised name prefix
BLE_NAME_PREFIX = "NCEU"

# GATT UUIDs
NINJA_SERVICE_UUID = "0000fcbb-0000-1000-8000-00805f9b34fb"
# Command/control characteristics (confirmed via HCI log + live Frida capture).
GATT_WRITE_UUID = "0000b002-0000-1000-8000-00805f9b34fb"      # app -> device writes
GATT_NOTIFY_UUID = "0000b003-0000-1000-8000-00805f9b34fb"     # device -> app notify
GATT_INDICATE_UUID = "0000b004-0000-1000-8000-00805f9b34fb"   # device -> app indicate (broadcast)

# Advertisement company id (both grill AD structures use this).
COMPANY_ID = 0x0C4F

# Config entry keys
CONF_ADDRESS = "address"
CONF_NAME = "name"
CONF_CONNECT_ENABLED = "connect_enabled"
CONF_DASHBOARD = "dashboard"

# Control path tuning.
CONTROL_COUNTER_TIMEOUT = 6.0   # seconds to wait for the challenge broadcast
CONTROL_CONNECT_TIMEOUT = 20.0  # seconds for the whole connect+command cycle

# Cook modes by the grill's own number (used in commands and in the advert
# header). Derived from the official app's mode translation table; Air Crisp
# and Broil exist in the app but not on the Woodfire Pro Connect XL.
COOK_MODES: dict[int, str] = {
    1: "Grill",
    2: "Smoke",
    3: "Air Crisp",
    4: "Bake",
    5: "Roast",
    6: "Broil",
    7: "Dehydrate",
    8: "Reheat",
}


@dataclass(frozen=True)
class ModeLimits:
    """What the grill's own panel allows for a cook mode (measured live)."""

    temp_min: int
    temp_max: int
    temp_step: int
    minutes_min: int
    minutes_max: int
    # Smoke always uses woodfire; the grill does not allow turning it off.
    woodfire_always: bool = False
    # Grill has three levels instead of a free temperature.
    levels: dict[str, int] | None = None

    def fit_temp(self, celsius: int) -> int:
        """Nearest temperature the grill allows in this mode."""
        if self.levels:
            return min(self.levels.values(), key=lambda t: abs(t - celsius))
        celsius = max(self.temp_min, min(self.temp_max, celsius))
        steps = round((celsius - self.temp_min) / self.temp_step)
        return min(self.temp_max, self.temp_min + steps * self.temp_step)

    def fit_minutes(self, minutes: int) -> int:
        return max(self.minutes_min, min(self.minutes_max, minutes))

    def temp_allowed(self, celsius: int) -> bool:
        return self.fit_temp(celsius) == celsius


# The modes of the Woodfire Pro Connect XL, with the limits of its panel.
MODE_LIMITS: dict[int, ModeLimits] = {
    1: ModeLimits(204, 265, 1, 1, 60, levels={"LO": 204, "MED": 235, "HI": 265}),
    2: ModeLimits(55, 210, 5, 10, 720, woodfire_always=True),  # 55 = "CLD"
    4: ModeLimits(120, 210, 10, 1, 240),
    5: ModeLimits(120, 220, 5, 1, 240),
    7: ModeLimits(40, 90, 5, 10, 720),
    8: ModeLimits(130, 210, 5, 1, 60),
}
GRILL_MODE = 1
GRILL_LEVELS = MODE_LIMITS[GRILL_MODE].levels

# Slugs for the start_cook action (supported modes only).
COOK_MODE_SLUGS: dict[str, int] = {
    COOK_MODES[number].lower().replace(" ", "_"): number for number in MODE_LIMITS
}
# The app ends a cook by sending mode 1 with temperature 0 and duration 0.
STOP_MODE = 1

# Cook plan defaults (used by "Start cook" until changed).
DEFAULT_PLAN_MODE = 1  # Grill
DEFAULT_PLAN_TEMP_C = 204  # Grill LO
DEFAULT_PLAN_MINUTES = 30

# Heartbeat interval (seconds): how often the coordinator re-evaluates the
# "recently seen" flag. The grill advertises every few seconds, so a short
# heartbeat keeps the Connected sensor responsive without polling the device.
UPDATE_INTERVAL = 10


# Probe food/doneness presets, as the grill shows them (Europe), live
# confirmed 24-12-2026. Probe block field 5 is the food, field 6 the position
# in that food's doneness list (from 0). Temperatures in °C, from the app.
PROBE_PRESETS: dict[int, tuple[str, tuple[tuple[str, int], ...]]] = {
    1: ("Beef", (
        # The grill numbers these 1-9; the temperature in the option name
        # already tells the two of each doneness apart.
        ("Rare", 42), ("Rare", 44), ("Med Rare", 47), ("Med Rare", 50),
        ("Medium", 53), ("Medium", 56), ("Med Well", 59), ("Med Well", 62),
        ("Well", 65),
    )),
    2: ("Chicken", (("Well", 74),)),
    3: ("Pork", (("Medium", 65), ("Med Well", 70), ("Well", 75))),
    4: ("Fish", (("Med Rare", 45), ("Medium", 50), ("Med Well", 55), ("Well", 60))),
    5: ("Lamb", (
        ("Rare", 55), ("Med Rare", 60), ("Medium", 65), ("Med Well", 70), ("Well", 75),
    )),
}

# Manual probe target range on the grill (°C), and the default when a probe is
# switched to a manual target without a value.
PROBE_TARGET_MIN = 40
PROBE_TARGET_MAX = 99
PROBE_TARGET_DEFAULT = 75

# Option names for the probe preset selects: "Off", "Manual", then every preset
# as "<food> <doneness> (<temp>)" mapped to (food, doneness position), with
# the temperature in °C or °F to match Home Assistant's unit system.
PROBE_OFF = "Off"
PROBE_MANUAL = "Manual"


def probe_preset_name(food_id: int, index: int, fahrenheit: bool = False) -> str | None:
    """Option name of a preset, or None if the grill sent an unknown one."""
    food = PROBE_PRESETS.get(food_id)
    if food is None or not 0 <= index < len(food[1]):
        return None
    level, temp = food[1][index]
    shown = f"{round(temp * 9 / 5 + 32)} °F" if fahrenheit else f"{temp} °C"
    return f"{food[0]} {level} ({shown})"


def probe_preset_options(fahrenheit: bool = False) -> dict[str, tuple[int, int]]:
    """Every preset's option name mapped to (food, doneness position)."""
    return {
        probe_preset_name(food_id, index, fahrenheit): (food_id, index)
        for food_id, (_food, levels) in PROBE_PRESETS.items()
        for index in range(len(levels))
    }
