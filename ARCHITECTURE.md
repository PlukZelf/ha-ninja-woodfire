# Architecture

The integration runs fully locally inside Home Assistant and talks to the grill
over Bluetooth Low Energy only. There is no cloud and no Ninja account.

## Two paths

**Monitoring (always on, no connection).** The grill continuously broadcasts
its state in Bluetooth advertisements. Home Assistant receives them, the
integration decrypts and decodes them, and updates the entities. Nothing is
sent to the grill.

**Control (on demand, short connection).** When you change a setting during a
cook or press Start/Stop, the integration opens a Bluetooth connection to the
grill, sends one encrypted cook command, and disconnects. This takes a few
seconds.

## Data flow

```text
Monitoring
  grill advertisement (two manufacturer-data payloads, company id 0x0C4F)
    -> bluetooth.py      advertisement callback, pairs the two payloads
    -> crypto.py         decrypt each payload
    -> advert_decode.py  unpack bit fields
    -> advert.py         map to NinjaState (state, temperatures, timer, probes)
    -> coordinator.py    keeps the latest state, tracks presence
    -> sensor.py, binary_sensor.py, and the control entities' displayed values

Control
  select / number / switch / button / start_cook action
    -> control.py        cook plan (idle) or live adjustment (cooking)
    -> gatt_crypto.py    build and encrypt the messages
    -> short GATT connection (see "Command cycle")
```

## Monitoring details

- The grill splits each status update over the advertisement (20-byte payload)
  and the scan response (23-byte payload). The scan response only reaches
  adapters that scan **actively**. The coordinator pairs the two halves that
  arrive within a few seconds of each other. After 30 unpaired 20-byte halves
  in a row it raises a Repair issue (`passive_scanning_<entry id>`) explaining
  how to enable active scanning; the issue is removed after the next complete
  broadcast.
- Home Assistant's Bluetooth stack merges manufacturer data per company id, so
  the payloads are read from the raw advertisement data (`service_info.raw`),
  with `manufacturer_data` only as a fallback.
- Presence is advertisement recency: the grill counts as on and in range while
  a complete broadcast was decoded in the last 25 seconds. A heartbeat every
  10 seconds re-evaluates this. The Connected binary sensor, State `Off` and
  the availability of all other entities follow from it (`entity.py`), so no
  old values are shown. Losing and finding the grill is logged once, at info
  level.
- The Connect switch stops and starts listening to the grill.

## Control

All control actions send the same cook command: mode, target temperature,
duration, woodfire and the targets of probe 1 and 2.

- **Cooking** (State is Igniting, Preheating, Add food, Cooking, Turn food, Resting or Close lid):
  a change is sent straight away; the other values are taken from the grill's
  broadcast, including woodfire and the probe targets (every re-send carries
  the live probe targets, otherwise they would be cleared). A duration change
  sets a new countdown; other changes send the time that is left, so the timer
  does not restart.
- **Idle** (including Done): changes only update an in-memory cook plan.
  Start Cook (or the `ninja_woodfire.start_cook` action) sends it; probe
  targets are only sent for probes that are plugged in. The plan resets to
  Grill LO, 30 minutes, woodfire off, no probe targets when Home Assistant
  restarts.
- **Stop Cook** sends the stop command of the official app: mode 1,
  temperature 0, duration 0. Mode 1 is also Grill, so stop is a separate code
  path, not recognised by its mode.
- **Power On** sends the same stop command while the grill is off: it wakes
  the grill without starting a cook. A switched-off grill that is plugged in
  keeps broadcasting; header field 2 is 3 when it is off and 9 during the
  "bye" before the display goes dark (4 idle, 5–7 seen while on), and State
  is then `Off`. There is no command to switch the grill off.

### Command cycle

1. Connect to the grill (needs an adapter that can make connections).
2. Subscribe to its notify and indicate characteristics.
3. Write the authentication message.
4. The grill broadcasts a message whose header carries a fresh counter.
5. Write the cook command, echoing that counter.
6. Disconnect.

All key material is derived from the grill's Bluetooth address. One cycle runs
at a time per grill (a lock), with a 20-second timeout for the whole cycle.

## Validation

- Values are checked against the limits of the grill's own panel for each mode
  (`const.MODE_LIMITS`: temperature range and step, Grill levels, cook time,
  Smoke always with woodfire) before anything is sent. A mode change moves the
  temperature and time into the new mode's range.
- A grill that is idle is never started by changing a setting; only Start Cook
  or the `start_cook` action starts a cook.
- Start is refused while cooking, Stop is refused while idle, and woodfire
  cannot be changed during a cook (the grill itself refuses that too).

## Dashboard card

`frontend.py` serves `frontend/ninja-woodfire-card.js` and the brand icons
under `/ninja_woodfire/`, and loads the card on every dashboard (the version
in its URL makes browsers fetch a new card after an update). The websocket
command `ninja_woodfire/grills` returns each grill with its entities, keyed by
the fixed key in their unique ID, so the card works whatever the entity IDs
are. The card draws its own markup in a shadow root and only calls the
standard services (`select.select_option`, `number.set_value`,
`switch.turn_on/off`, `button.press`), so all checks stay in the integration.

- **Changes during a cook** are shown at once and sent one second after the
  last press, one command at a time. The card falls back to the grill's value
  when a command fails or the grill has not confirmed it within 15 seconds.
- **Extra sensors** (card options `sensors` and `sensors_show`) are read only.
  Their temporary name and target are kept in Home Assistant's per-user
  frontend storage (key `ninja_woodfire_sensors`) for 24 hours, not in the
  integration.

## Notifications blueprint

`blueprints/automation/ninja_woodfire/grill_notifications.yaml` is separate
from the integration: users import it themselves. It finds the grill's
entities through the chosen device and sends each notification to every chosen
phone. Notification tags are per grill, so two grills do not replace each
other's notifications.

## Files

```text
custom_components/ninja_woodfire/
  __init__.py        setup, teardown, start_cook action, registry cleanup
  config_flow.py     Bluetooth discovery, manual address entry, options (name, dashboard link)
  dashboards.py      dashboard pages to pick from in the options
  coordinator.py     latest state, presence, passive-scanning repair issue
  bluetooth.py       advertisement listener
  crypto.py          advertisement decryption
  advert_decode.py   bit-field decoder
  advert.py          state mapping
  control.py         cook plan and command sending
  gatt_crypto.py     command encoding and encryption
  const.py           cook modes, mode limits, probe presets
  entity.py          shared bases for all entities and for control entities
  protocol.py        state types
  sensor.py, binary_sensor.py, number.py, select.py, switch.py, button.py
  diagnostics.py     diagnostics download (address masked)
  frontend.py        serves the dashboard card, grills websocket command
  frontend/          the dashboard card (ninja-woodfire-card.js)
  services.yaml, strings.json, translations/
  brand/             icons and logos
```
