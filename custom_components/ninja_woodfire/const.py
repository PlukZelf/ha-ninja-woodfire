"""Constants for the Ninja Woodfire integration."""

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

# Control path tuning.
CONTROL_COUNTER_TIMEOUT = 6.0   # seconds to wait for the challenge broadcast
CONTROL_CONNECT_TIMEOUT = 20.0  # seconds for the whole connect+command cycle

# Cook modes by the grill's own number (used in commands and in the advert
# header). Derived from the official app's mode translation table.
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
# Slugs for the start_cook action.
COOK_MODE_SLUGS: dict[str, int] = {
    name.lower().replace(" ", "_"): number for number, name in COOK_MODES.items()
}
# The app ends a cook by sending mode 1 with temperature 0 and duration 0.
STOP_MODE = 1

# Cook plan defaults (used by "Start cook" until changed).
DEFAULT_PLAN_MODE = 1  # Grill
DEFAULT_PLAN_TEMP_C = 200
DEFAULT_PLAN_MINUTES = 30

# Heartbeat interval (seconds): how often the coordinator re-evaluates the
# "recently seen" flag. The grill advertises every few seconds, so a short
# heartbeat keeps the Connected sensor responsive without polling the device.
UPDATE_INTERVAL = 10
