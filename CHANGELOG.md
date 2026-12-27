# Changelog

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog, and this project follows semantic versioning (0.x releases).

## Unreleased

### Changed

- Option **Dashboard with the card**: pick the page from a list, with the pages
  that have the card on top. A page that is not found gives a
  warning; tick **Use anyway** to use it all the same.

## 0.11.0

### Added

- Dashboard card: hide an extra sensor for now, for example the probes of a
  thermometer you are not using. It comes back when you want, or by itself
  after 24 hours.
- Option **Dashboard with the card** under Configure: the grill's device page
  gets a link to that page.

### Changed

- Dashboard card: a **Done** button closes the name and target of an extra
  sensor, instead of a check mark.
- Sensors are unavailable when the grill is unplugged or out of range. They kept
  showing the last value, such as an old temperature, as if it were current.
- The log says once when the grill is gone and when it is back.
- Setup lists only Ninja grills that are not added yet, instead of every
  Bluetooth device, and explains each field.
- Setup accepts any Bluetooth address typed by hand. When nothing is received
  from it or it is not recognized as a Ninja grill, you get a warning and can
  correct it or tick **Add anyway**.

### Fixed

- Downloaded diagnostics could contain the grill's Bluetooth address, in the id
  of an old Repair issue about active scanning. That issue is removed at the
  next start.
- Diagnostics labelled the grill temperature as °C; the grill reports °F.

## 0.10.0

### Added

- Dashboard card: tap the grill's logo or name to open its device page.
- Dashboard card: show **extra sensors**, for example the probes of another
  thermometer, with a temporary name and target of your own. The card's options
  can now be set in the dashboard editor.
- Dashboard card: option to hide the food presets of the probes, so the list
  only has Off and Manual.
- Notifications blueprint: choose more than one phone. An existing automation
  keeps working with its phone.
- Notifications show the name of the grill, and each grill has its own, so two
  grills no longer replace each other's notifications. Use `{{ grill_name }}`
  in a title or message of your own. Re-import the blueprint to get this.
- State **Close lid**: the lid is open while the woodfire is being lit.

### Changed

- The "Grill online" and "Add food" notifications use the card's orange
  instead of a colour that Android shows as red.
- The "Grill online" notification has a green dot instead of a flame: the grill
  is still cold at that point.

### Fixed

- Woodfire you switched on stays on when you pick Smoke and then another mode.
- Cook Time and Time Remaining are unknown while cooking to a probe target.
  They showed meaningless values: such a cook has no timer.
- Dashboard card: with a larger font on the phone, the text in the ring no
  longer runs over its edge and the temperature label (now "Cook temp") no
  longer disappears behind the − button.
- Dashboard card: a change during a cook is shown right away ("Sending to the
  grill…") instead of after a few seconds, and quick presses on − and + add up
  and are sent as one command.
- Dashboard card: a grill that is unplugged or out of range no longer shows
  "Plugged in" and "Off", but "Not connected" and "No signal".

## 0.9.0

### Added

- **Skip Preheat** button (also on the dashboard card): ends the preheat so the
  grill goes straight to "add food". Only while preheating; live confirmed.
- Notifications blueprint: **Open on tap** opens a page of your choice, for
  example a dashboard with only the grill card, instead of the device page.
- README: how to make a dashboard with only the grill card.
- State **Lid or grill**: a start was refused because the lid is open or the
  grill plate is out; the grill starts the cook once the lid is closed.
- State **Resting**: after a probe cook the meat rests for 5 minutes ("rest"
  on the display).

### Changed

- Dashboard card: the `logo` option is gone; the card always shows the icon.
- Dashboard card: no wider than about a phone screen, centred (for example in
  a Panel view).
- Releases list the changes from this changelog.
- README shows a picture of the dashboard card.

### Fixed

- A probe cook showed `Cooking` where the grill showed "add food" or "done"
  (the grill uses other codes for a probe cook).

## 0.8.0

### Added

- **Dashboard card** (`custom:ninja-woodfire-card`), installed with the
  integration. Light or dark, following
  the Home Assistant theme. Cook modes and grill level as buttons; cook
  temperature, cook time and probe target can be typed or changed with − and
  +; a ring for preheat progress, time left or probe temperature; probe tiles;
  Start, Stop and Power On. Only what applies right now is shown.
- **Power On** button: switches on a grill that is off but plugged in.
- State **Off** when the grill is switched off: a plugged-in grill keeps
  broadcasting, so it no longer looks online and idle.
- Temperatures can be set in °F when Home Assistant uses °F (Cook Temperature
  and probe targets now have the temperature device class).

### Changed

- Probe preset names show their temperature, in the unit of Home Assistant,
  for example `Beef Medium (53 °C)`. The Beef step numbers are gone.
- Time Remaining is shown in minutes by default.
- Woodfire goes back off when you leave Smoke while setting up a cook.
- Probe 2 in the cook command, Grill Level and cook mode changes during a cook
  are now live confirmed.

## 0.7.0

### Added

- Set probe targets from Home Assistant: per probe a **Probe N Preset**
  select (Off, Manual or a food/doneness preset) and a **Probe N Target**
  number (40–99 °C), available while the probe is plugged in. Works before a
  cook (sent with Start Cook) and during a cook.
- State shows **Turn food** when the grill shows "flip" (about 10 seconds,
  halfway through the cook).

### Changed

- **Target Temperature is now Cook Temperature**, with a new entity ID
  (`number.<grill>_cook_temperature`), so it is no longer confused with the
  probe targets. The Probe 1/2 Target sensors are replaced by the settable
  numbers (`number.<grill>_probe_1_target`). Update automations and
  dashboards that used the old entity IDs.
- Changing the cook during a probe cook keeps the probe targets.
- The notifications blueprint reads the probe targets from the new numbers,
  and Turn food now reacts to the grill's own "flip" (the "Turn after %"
  setting is gone). The turn-food notification is removed when you open
  the lid or the cook ends. Re-import it.
- Notifications are no longer repeated when the grill drops out of range and
  comes back while it shows "add food", "flip" or "done".

## 0.6.0

### Added

- Probe Target shows the temperature of a food/doneness preset (Beef,
  Chicken, Pork, Fish, Lamb), with the preset's name in the attribute
  `preset` (for example `Beef Medium 5`).

### Changed

- Food ready no longer has a "Ready when" choice: it reacts to a probe
  reaching its target and to the grill showing "done", so timed and probe
  cooks both work without changing the automation.
- The three notification blueprints are replaced by one blueprint,
  `grill_notifications.yaml`, in which you tick the notifications you want
  (all on by default). New: a "grill online" notification that opens the grill
  in Home Assistant when tapped; every notification now opens the grill's
  device page. Delete automations made from the old blueprints and create one
  from the new blueprint.

## 0.5.0

### Added

- Notification blueprints: preheat ready / add food, turn food, food ready.
  The add food and food ready notifications disappear when you open the lid.
- Automated tests that run the integration in Home Assistant with a simulated
  grill: setup, all entities, control, the `start_cook` action and the
  blueprints. They run in GitHub on every push.
- State shows `Igniting` (woodfire being lit) and `Done` (cook finished).
- Preheat Progress sensor: igniting and preheating progress, following the 8
  dots on the display.
- Probe 2 Temperature sensor.
- Grill Level select (LO / MED / HI) for the Grill mode.
- The controls follow the limits of the grill's own panel for each cook mode
  (temperature range and steps, cook time). When the mode changes, the
  temperature and time move into the new mode's range.

### Changed

- The Woodfire switch shows the woodfire setting the grill reports, also for a
  cook started on the grill itself. Smoke always uses woodfire.
- Food ready blueprint: "timer" now reacts to the grill showing "done".
- Air Crisp and Broil are no longer offered: the Woodfire Pro Connect XL does
  not have them.
- `start_cook`: values outside the limits of the mode are refused; woodfire
  defaults to on for Smoke.

### Fixed

- Diagnostics no longer contain the grill's Bluetooth address.
- Grill HI showed a target temperature of 9 °C instead of 265 °C.
- After a cook finished, the grill no longer counts as cooking, so the next
  cook can be prepared and started.
- Renaming the grill in the options no longer resets the Connect switch, and
  the new name is applied without a restart.

## 0.4.0

### Added

- State sensor shows the cook phase: `Preheating`, `Add food` (at temperature,
  waiting for the lid to open) and `Cooking`, besides `Off` and `Idle`.
- Lid binary sensor (on while the lid is open).

### Changed

- The Woodfire switch can only be changed while the grill is idle, matching
  the grill itself, which refuses a woodfire change during a cook. During a
  cook started on the grill it is unavailable instead of unknown.

### Fixed

- Changing temperature, mode or woodfire during a cook no longer restarts the
  grill's timer; the time that is left is kept.
- Grill Temperature was shown in °C but the grill reports it in °F; it is now
  read as °F and converted to your unit.

## 0.3.0

### Added

- **Local control over Bluetooth**, always on: Cook Mode (select), Target
  Temperature and Cook Time (numbers), Woodfire (switch), Start Cook and Stop
  Cook (buttons). Each command opens a short Bluetooth connection to the grill
  and closes it again; no cloud or account involved.
- While the grill is cooking, changes are sent straight away and the other
  settings are kept. While it is idle, changes only prepare the next cook,
  which Start Cook sends.
- `ninja_woodfire.start_cook` action (mode, temperature, duration, woodfire,
  optional device) for automations and scripts.
- The State sensor now shows `Off`, `Idle` or `Cooking`.

### Changed

- Cook mode names now follow the grill's own numbering (1 Grill, 2 Smoke,
  3 Air Crisp, 4 Bake, 5 Roast, 6 Broil, 7 Dehydrate, 8 Reheat). Earlier
  versions showed the wrong name for several modes.
- The Connect switch is now a configuration entity.

### Removed

- The "Local control (experimental)" switch: control no longer needs to be
  enabled.
- Entities whose data the grill does not broadcast, so they never had a value:
  lid open, wood fire, cooking, preheating, cook progress, preheat progress,
  error code and probe 2 temperature.
- Entities replaced by a control: cook mode, oven target temperature and cook
  time sensors.
- Removed entities are cleaned up from the entity registry automatically.

## 0.2.0

### Changed

- **Rewrote the integration to passive BLE advertisement scanning.** The
  integration no longer connects to the grill over GATT; it listens to the
  grill's broadcast advertisements and decodes them locally. No connection,
  no pairing, no interference with the Ninja mobile app.
- Ported the advertisement decryption to pure Python
  (`custom_components/ninja_woodfire/crypto.py`, static AES-256-CBC with a
  fixed key/IV). The proprietary vendor `.so` is no longer required by end
  users.
- `manifest.json`: version bumped to 0.2.0, added `pycryptodome>=3.20.0`,
  removed the `bleak-retry-connector` requirement, added a manufacturer-id
  (0x0C4F / 3151) Bluetooth matcher alongside the name-prefix matcher, and
  set `connectable: false` everywhere (no connection is ever made).

### Removed

- All control entities and their modules (`switch.py`, `button.py`,
  `number.py`, `select.py`, `time.py`, `commands.py`) — sending commands
  needs the GATT command channel, whose per-session encryption is unsolved.
- The native-library wrapper (`grillcore_native.py`) and the `lib/`
  directory — no proprietary binary is used anymore.

### Added

- `crypto.py`, `advert_decode.py`, `advert.py`: the shippable
  decrypt + decode + state-mapping pipeline, plus `tests/test_advert.py`.

## Before 0.2.0 (unreleased)

### Added

- `switch.ninja_woodfire_connect`: toggles connection tracking for the grill.
  When off, the coordinator stops scanning and the connected binary sensor
  stays off; when on, tracking resumes.

- Initial repository documentation and project structure.
- Read-only BLE advertisement scanner for discovery work.
- Confirmed initial Ninja Woodfire Pro GATT service and characteristic UUIDs.
- Read-only GATT dump and notification listener tool.
- Read-only characteristic reads for known safe GATT endpoints.
- First observed `b004` indicate payload sample.
- Notification capture output now includes payload length.
- BTSnoop ATT parser for Android HCI snoop logs.
- Android HCI capture notes for official app write and indication flow.
- Reverse-engineered the BLE **advertisement** channel's encryption (static
  AES-256 + whitening) and full 344-bit field layout, then ported it to pure
  Python — verified byte-for-byte against the vendor library. This is the
  channel the shipped integration uses.
- Mapped several advertisement field semantics against real cook sessions:
  cook mode, remaining/total cook time, oven temperature, target
  temperature, probe1 temperature, and probe plugged-in/target-set/target-
  temperature fields.
- Identified the device's cloud backend as Ayla Networks (used for account/
  device registration only — not a shortcut for the local BLE crypto).
- Confirmed live on a real Home Assistant host (2026-07-03): manufacturer-data
  extraction from `BluetoothServiceInfoBleak.raw` works end-to-end, decoding
  the grill's full state from passive advertisements.
- Detected and gated on **active scanning**: half of the grill's state (the
  23-byte advert payload) only reaches scanners that do active BLE scanning,
  since it rides in the scan response. The coordinator now detects
  passive-only reception (repeated unpaired 20-byte halves) and raises a
  Home Assistant **Repair** issue explaining how to enable active scanning.
- Cook-time sensors (`time_left`, `time_set`) now render as `H:MM:SS` instead
  of raw seconds.
- GATT command-channel reverse-engineering progress (still unsolved, see
  "Known limitations" below): the handshake wire framing was confirmed from a
  live btsnoop capture (CCCD write, 20-byte encrypted challenge, uniform
  48-byte encrypted writes), and offline emulator replay was ruled out — the
  command crypto runs on a Rust async runtime (tokio) that cannot be driven
  offline the way the advert crypto's leaf function can.

### Fixed

- The connected binary sensor no longer reports true when the decoded state
  is Off, even if a stale advertisement was seen recently or the connect
  switch was just toggled back on.

### Known limitations

- The GATT command channel (needed to send commands) remains unsolved.
  Reverse-engineering is in progress: wire protocol confirmed; offline
  emulator replay **ruled out** (the command crypto is async-runtime-bound,
  not an offline-emulatable leaf function like the advert crypto). A live
  Frida session (non-rooted phone, patched APK) confirmed the stock app does
  use BLE for at least some in-cook commands and captured real ciphertext,
  but found no traceable Kotlin/Java-layer trigger for the outbound write —
  command construction and encryption appear to happen entirely in native
  Rust. No control entities send anything to the grill yet.
