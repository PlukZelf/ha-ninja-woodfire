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
# Experimental: enable the local-BLE GATT command path (set target temp, etc).
# Defaults OFF — the counter-echo command mechanism is offline-verified but not
# yet live-confirmed against a grill. See docs/crypto-status.md "23 dec 2026".
CONF_CONTROL_ENABLED = "control_enabled"

# Control path tuning.
CONTROL_COUNTER_TIMEOUT = 6.0   # seconds to wait for the challenge broadcast
CONTROL_CONNECT_TIMEOUT = 20.0  # seconds for the whole connect+command cycle
# Fallback cook duration (seconds) when live state has none; only used if the
# grill is already cooking but reports no set/remaining time.
CONTROL_DEFAULT_COOK_SECONDS = 3600

# Heartbeat interval (seconds): how often the coordinator re-evaluates the
# "recently seen" flag. The grill advertises every few seconds, so a short
# heartbeat keeps the Connected sensor responsive without polling the device.
UPDATE_INTERVAL = 10
