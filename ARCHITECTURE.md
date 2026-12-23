# Architecture

The integration runs fully locally inside Home Assistant and talks to the grill
over Bluetooth Low Energy only. There is no cloud and no Ninja account.

## Two paths

**Monitoring (always on, no connection).** The grill continuously broadcasts
its state in Bluetooth advertisements. Home Assistant receives them passively,
the integration decrypts and decodes them, and updates the entities. Nothing is
sent to the grill.

**Control (on demand, short connection).** When you change a setting or press
Start/Stop, the integration opens a Bluetooth connection to the grill, sends one
encrypted cook command, and disconnects. This takes a few seconds.

## Data flow

```text
Monitoring
  grill advertisement (two manufacturer-data payloads)
    -> bluetooth.py      advertisement callback
    -> crypto.py         decrypt each payload
    -> advert_decode.py  unpack bit fields
    -> advert.py         map to NinjaState
    -> coordinator.py    keeps the latest state, tracks presence
    -> sensor.py, binary_sensor.py

Control
  select / number / switch / button / start_cook action
    -> control.py        cook plan (idle) or live adjustment (cooking)
    -> gatt_crypto.py    build and encrypt the cook command
    -> Bluetooth connection: subscribe, authenticate, send, disconnect
```

## Control behaviour

All control actions use the same cook command (mode, temperature, time,
woodfire).

- **Cooking**: a change is sent straight away; the other values are taken from
  the grill's current state.
- **Idle**: changes only update an in-memory cook plan. Start Cook (or the
  `ninja_woodfire.start_cook` action) sends it.
- **Stop Cook** sends the grill's stop command.

The broadcast does not include the woodfire setting, so `control.py` remembers
what Home Assistant last sent.

## Files

```text
custom_components/ninja_woodfire/
  __init__.py        setup, teardown, start_cook action, registry cleanup
  config_flow.py     Bluetooth discovery and manual address entry
  coordinator.py     latest state, presence, passive-scanning repair issue
  bluetooth.py       advertisement listener
  crypto.py          advertisement decryption
  advert_decode.py   bit-field decoder
  advert.py          state mapping
  control.py         cook plan and command sending
  gatt_crypto.py     command encoding and encryption
  entity.py          shared base for control entities
  protocol.py        state types
  sensor.py, binary_sensor.py, number.py, select.py, switch.py, button.py
  diagnostics.py
  services.yaml, strings.json, translations/
  brand/             icons and logos
```

## Safety

- Settings are validated against fixed ranges before anything is sent
  (temperature 40–260 °C, time 1–1440 minutes, known cook modes).
- A grill that is idle is never started by changing a setting; only Start Cook
  or the `start_cook` action starts a cook.
- Start is refused while cooking, Stop is refused while idle.
