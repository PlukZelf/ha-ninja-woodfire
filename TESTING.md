# Test plan

This document describes how to verify a release of the Ninja Woodfire integration: the automated tests, and a manual test plan to run on a real grill. It is meant for owners who want to check a release on their own grill and for contributors who change the code.

## 1. Introduction

### Scope

The plan covers everything the integration currently does:

- installation, upgrade and setup (Bluetooth discovery and manual address);
- monitoring from the grill's Bluetooth broadcasts (sensors and binary sensors);
- control over a short Bluetooth connection (Cook Mode, Grill Level, Cook Temperature, Cook Time, Woodfire, Probe Preset, Probe Target, Start Cook, Stop Cook, Skip Preheat, Power On);
- the `ninja_woodfire.start_cook` action;
- the Connect switch, the passive-scanning Repair issue and diagnostics;
- the notifications blueprint;
- the dashboard card;
- behaviour when the grill is switched off, out of range or Home Assistant restarts.

### What you need

- A Ninja Woodfire grill. Note the exact model; the integration has been developed on a Ninja Woodfire Pro Connect XL, so results from other models are especially useful.
- Home Assistant **2026.6.0 or newer**.
- A Bluetooth adapter in range of the grill that uses **active scanning** and can **make connections**: built-in, a USB dongle, or an ESPHome Bluetooth proxy with `bluetooth_proxy: active: true`.
- The **Ninja app closed** on every phone near the grill (force-close it, or switch off Bluetooth on the phone). The app can hold the grill's Bluetooth connection, and then commands from Home Assistant time out.
- Food-safe conditions: several tests light the grill. Use low temperatures and short cook times where possible, and never leave a lit grill unattended.
- For some tests: a second grill (DISC-5, ACT-8), the grill's temperature probes, and a phone with the Home Assistant Companion app (NOTIF tests). Skip a test if you lack the hardware, and mark it *skipped*.

In this document the grill's Bluetooth address is written as `AA:BB:CC:DD:EE:FF`, and entity IDs assume the device is named "Ninja Woodfire" (for example `sensor.ninja_woodfire_grill_temperature`). Do not post your grill's real Bluetooth address, its Bluetooth name or its serial number in public test reports.

### Entities under test

| Entity | Entity ID (device "Ninja Woodfire") | Type |
|---|---|---|
| State | `sensor.ninja_woodfire_state` | Sensor (enum: Off, Idle, Igniting, Preheating, Add food, Cooking, Turn food, Resting, Done, Lid or grill, Close lid) |
| Preheat Progress | `sensor.ninja_woodfire_preheat_progress` | Sensor, % |
| Lid | `binary_sensor.ninja_woodfire_lid` | Binary sensor (opening) |
| Grill Temperature | `sensor.ninja_woodfire_grill_temperature` | Sensor, temperature (reported in °F, shown in your unit) |
| Time Remaining | `sensor.ninja_woodfire_time_remaining` | Sensor, duration |
| Probe 1 Temperature | `sensor.ninja_woodfire_probe_1_temperature` | Sensor, temperature (shown in your unit) |
| Probe 1 Target | `number.ninja_woodfire_probe_1_target` | Number, 40–99 °C, only while probe 1 is plugged in |
| Probe 1 Preset | `select.ninja_woodfire_probe_1_preset` | Select: Off, Manual, food/doneness presets |
| Probe 2 Temperature | `sensor.ninja_woodfire_probe_2_temperature` | Sensor, temperature (shown in your unit) |
| Probe 2 Target | `number.ninja_woodfire_probe_2_target` | Number, as probe 1 |
| Probe 2 Preset | `select.ninja_woodfire_probe_2_preset` | Select, as probe 1 |
| Connected | `binary_sensor.ninja_woodfire_connected` | Binary sensor (connectivity) |
| Probe 1 Connected | `binary_sensor.ninja_woodfire_probe_1_connected` | Binary sensor (plug) |
| Probe 2 Connected | `binary_sensor.ninja_woodfire_probe_2_connected` | Binary sensor (plug) |
| Cook Mode | `select.ninja_woodfire_cook_mode` | Select (Grill, Smoke, Bake, Roast, Dehydrate, Reheat) |
| Grill Level | `select.ninja_woodfire_grill_level` | Select (LO, MED, HI), Grill mode only |
| Cook Temperature | `number.ninja_woodfire_cook_temperature` | Number, range per mode (not in Grill mode) |
| Cook Time | `number.ninja_woodfire_cook_time` | Number, minutes, range per mode |
| Woodfire | `switch.ninja_woodfire_woodfire` | Switch |
| Start Cook | `button.ninja_woodfire_start_cook` | Button |
| Stop Cook | `button.ninja_woodfire_stop_cook` | Button |
| Skip Preheat | `button.ninja_woodfire_skip_preheat` | Button, only while preheating |
| Power On | `button.ninja_woodfire_power_on` | Button |
| Connect | `switch.ninja_woodfire_connect` | Switch (configuration) |

### Recording results

For every test case record:

- **Result**: Pass, Fail or Skipped.
- **Notes**: what you saw, especially for failures (error message, entity states, what the grill display showed, timing).
- Once per test run, at the top of your report:
  - integration version (Settings → Devices & Services → Ninja Woodfire, or `manifest.json`);
  - Home Assistant version (Settings → About);
  - installation method (Marketplace, HACS or manual);
  - Bluetooth adapter type (built-in, USB dongle with model, or ESPHome proxy with board and ESPHome version) and its scanning mode;
  - grill model.

For failures, attach the debug log. Enable it with:

```yaml
logger:
  logs:
    custom_components.ninja_woodfire: debug
```

or with **Enable debug logging** on the integration page. Remove any Bluetooth address from logs before posting them publicly.

You can use the checklist in [section 4](#4-results-checklist) as a report template.

## 2. Automated tests

The automated tests run without a grill or Bluetooth hardware. They run a real Home Assistant instance with a simulated grill: the tests feed it encrypted broadcasts like the grill sends, and record the commands Home Assistant would send. They run in GitHub on every push and before every release.

### Running

Requirements: Python 3.13 or newer (as required by current Home Assistant versions). The tests use Home Assistant's test harness for custom integrations, and the requirements of Home Assistant's Bluetooth integration (the CI workflow `.github/workflows/validate.yml` shows how it installs them).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pytest-homeassistant-custom-component pycryptodome
# plus the requirements of Home Assistant's bluetooth integration, see validate.yml
pytest tests/ -v
node --test tests/card.test.js   # the dashboard card; needs Node.js, no packages
```

All tests must pass before a release. With `pytest tests/ --cov` the run also fails when less than 95% of the integration's code is tested; GitHub checks this too.

### Coverage

| File | What it covers |
|---|---|
| `tests/test_advert.py` | Decryption of the two broadcast halves against known test vectors; rejection of halves with the wrong length; building a complete grill state (mode, temperatures, timer, probes) from a pair of halves; looking up probe food/doneness presets. |
| `tests/test_control.py` | The control logic, with the Bluetooth command replaced by a recorder: changes while idle only update the cook plan and send nothing; Start Cook sends the plan; explicit start values override the plan; the limits of each cook mode (temperature range and steps, Grill levels, Smoke's cold setting, cook time) and refusals outside them; a mode change moves temperature and time into the new range; Smoke always uses woodfire; Air Crisp and Broil are refused; Start is refused while cooking; a change while cooking keeps the other settings and the time left; woodfire of a running cook comes from the grill and cannot be changed; all cook phases count as cooking and `Done` as idle; Stop sends the stop command and is refused while idle. |
| `tests/test_gatt_crypto.py` | Command message encoding, using a fake address: key derivation is deterministic; parsing of a Bluetooth address; reading the counter from the grill's connection message and rejecting foreign or short messages; the cook command carries the counter, mode, temperature, time and woodfire fields; probe targets (manual and preset) in the cook command, and all zeros without a probe target; the authentication message fields; random parts differ for every message. |
| `tests/test_command_cycle.py` | The Bluetooth connection for one command, against a simulated grill that decrypts what it receives: the counter is echoed, start and stop arrive with the right values, and a clear error when the grill does not answer, no adapter can connect, the connection fails or times out. |
| `tests/test_bluetooth.py` | Reading the two halves of a broadcast from raw advertisement data, in any order or one at a time, and ignoring other devices' data. |
| `tests/card.test.js` | The dashboard card: what it shows in each state, quick presses sent as one command, changes sent one at a time, stop sent at once, hidden food presets, extra sensors with a name, target and hiding. |
| `tests/test_integration.py` | The integration in a running Home Assistant with a simulated grill. Setup: discovery, other devices ignored, already configured, only new grills in the list, typed address (format, warning when not received or not recognized, Add anyway, correcting it), renaming keeps the Connect setting, the link to a dashboard, all entities created, obsolete entities removed, removing and adding the integration again, unloading. Monitoring: every cook phase (Idle, Igniting, Preheating, Add food, Cooking, Turn food, Resting, Done, Lid or grill, Close lid), no cook time during a probe cook, lid, Grill HI target, number limits per mode, grill temperature in °F converted, probes with manual targets and presets (and an unknown preset), Off when the grill goes out of range. Probe controls: only available while the probe is plugged in, set during a cook, kept when the cook is changed, an idle probe target sent with Start Cook, the manual target range. Connect switch, the passive-scanning Repair issue, the diagnostics download. Control through the entities: the idle cook plan, changes during a cook, Start and Stop, refusals with an error message, Woodfire refused during a cook and unavailable for a cook started on the grill, a failing Bluetooth command. The `start_cook` action: plain, with `device_id`, invalid values, refused while cooking. |
| `tests/test_blueprint_automations.py` | The notification blueprint as real automations on a simulated grill: grill online (with the grill's name and a link to its device page) after being offline but not after a restart, add food sent and cleared when the lid opens, turn food when the grill shows "flip" and cleared when the lid opens or the cook ends, food ready on "done" or per probe (one notification for a probe cook, not two) and cleared when the lid opens, every notification shows the grill's name and opens the device page, sent to every chosen phone (also when one of them fails), nothing for deselected notifications, no notification when you stop the cook yourself, no repeated notifications when the grill comes back in range, the grill temperature not mistaken for a probe, and the automation is related to the grill's device. |
| `tests/test_blueprints.py` | The notification blueprint is the only one present, is a valid Home Assistant blueprint with every input it uses declared, and has all notifications on by default. |
| `tests/test_translations.py` | All texts exist in every language; every field and message of the setup form has one. |
| `tests/test_diagnostics.py` | Diagnostics never contain the grill's Bluetooth address. |

Not covered by automated tests: the real Bluetooth radio and range, whether the grill accepts a command, what the grill's display shows, installing through the Marketplace, how the dashboard card looks in a browser, and how a notification looks on a phone. The manual tests below cover these; the other manual tests repeat on a real grill what the automated tests already check.

## 3. Manual test cases

General preconditions, unless a test says otherwise:

- The integration is installed and set up for one grill.
- The grill is switched on and within range of the Bluetooth adapter.
- The Ninja app is closed.
- **Idle** means the grill is switched on with no cook running (State = `Idle`). **Cooking** means a cook is running: State is `Igniting`, `Preheating`, `Add food`, `Cooking`, `Turn food`, `Resting` or `Close lid`. The controls treat all of these the same. `Done` counts as idle.

Each command from Home Assistant takes a few seconds (connect, send, disconnect). Allow up to about 20 seconds before judging a result, and up to about 30 seconds for sensors to follow.

> **Cook phases:** after a start with woodfire the grill first ignites the wood (`Igniting`, "ING" on the display). It then preheats (`Preheating`), beeps and shows "add food" when it reaches temperature (`Add food`), and starts the cook timer when you open the lid (`Cooking`). Halfway through the cook it shows "flip" for about 10 seconds (`Turn food`). At the end it shows "done" and "get food" (`Done`) until you open the lid. Smoke, Dehydrate and a grill that is already hot skip preheating. Where this plan says "Cooking", the igniting, preheating and add food phases count too unless a test says otherwise.

### 3.1 Installation and upgrade (INST)

**INST-1 — Install via the Marketplace**

- Preconditions: Home Assistant 2026.11 or newer; integration not installed; a GitHub connection is available.
- Steps:
  1. Go to **Settings → Marketplace**.
  2. Select **Add from link** (upper-right corner).
  3. Under **GitHub link**, enter `PlukZelf/ha-ninja-woodfire` and select **Add**. If asked for a **Type**, choose *Integration*.
  4. Open **Ninja Woodfire**, select **Install**, check the version and select **Install** again.
  5. Restart Home Assistant if a Repair asks for it.
- Expected: The Marketplace asks you to sign in to GitHub the first time. The integration installs with the expected version. After the restart, **Ninja Woodfire** can be found under **Settings → Devices & Services → Add Integration**.

**INST-2 — Install via HACS (Home Assistant 2026.10 and older)**

- Preconditions: Home Assistant 2026.6–2026.10 with HACS; integration not installed.
- Steps:
  1. HACS → Integrations → ⋮ → *Custom repositories*.
  2. Add `https://github.com/PlukZelf/ha-ninja-woodfire` as an *Integration*.
  3. Install **Ninja Woodfire** and restart Home Assistant.
- Expected: The integration installs with the expected version and can be added under **Add Integration** after the restart.

**INST-3 — HACS installation moves to the Marketplace**

- Preconditions: Integration installed via HACS on Home Assistant 2026.10 or older and set up.
- Steps: Upgrade Home Assistant to 2026.11 or newer. Open **Settings → Marketplace**.
- Expected: Ninja Woodfire is listed as installed in the Marketplace. The config entry, device and entities are unchanged and still work.

**INST-4 — Manual installation**

- Preconditions: Integration not installed.
- Steps:
  1. Copy the folder: `cp -r custom_components/ninja_woodfire /config/custom_components/`
  2. Restart Home Assistant.
- Expected: Ninja Woodfire can be added under **Add Integration**. `pycryptodome` is installed automatically by Home Assistant (no error about a missing requirement in the log).

**INST-5 — Upgrade from an older version removes obsolete entities**

- Preconditions: An older version is installed and set up that still had entities such as Cook Mode (sensor), Oven Cook Temperature, Time Set, Cook Progress, Error Code, Wood Fire, Cooking, Preheating (binary sensor), the "Local control (experimental)" switch, Target Temperature (number) or Probe 1/2 Target (sensor).
- Steps:
  1. Note the entities of the device.
  2. Install the new version (any method) and restart Home Assistant.
  3. Open the device page and **Settings → Devices & Services → Entities**, filtered on the integration.
- Expected: The obsolete entities are gone automatically: no "unavailable" or "not provided" leftovers, and no manual clean-up needed. The entity list matches the table in [Entities under test](#entities-under-test). Cook Temperature (`number.ninja_woodfire_cook_temperature`) and the Probe 1/2 Target numbers are new entities: they replace Target Temperature and the Probe Target sensors, with new entity IDs and without their history.

**INST-6 — Requirements check**

- Preconditions: Home Assistant older than 2026.6.0 (only if available, for example in a test instance).
- Steps: Try to install or load the integration.
- Expected: Home Assistant refuses to load it because the minimum version (2026.6.0) is not met.

### 3.2 Discovery and setup (DISC)

**DISC-1 — Automatic Bluetooth discovery**

- Preconditions: Integration installed but not set up; grill switched on and in range; adapter in active scanning mode.
- Steps:
  1. Go to **Settings → Devices & Services**.
  2. Wait for a discovered "Ninja Woodfire" card, then select **Add**.
- Expected: A confirmation dialog "Ninja Woodfire found" shows the grill's Bluetooth name and address and asks to confirm. After confirming, a config entry and one device are created with all entities from the table above. Within about 30 seconds, Connected turns on and State shows `Idle` or `Cooking`.

**DISC-2 — Discovery of an already configured grill**

- Preconditions: Grill already set up.
- Steps: Restart Home Assistant and watch **Settings → Devices & Services**.
- Expected: No new discovery card for the same grill. If you start a flow for the same address, it aborts with "This device is already configured."

**DISC-3 — Pick the grill from the list**

- Preconditions: Integration not set up; the discovery card is ignored or not shown.
- Steps:
  1. **Settings → Devices & Services → Add Integration** → **Ninja Woodfire**.
  2. In **Bluetooth address**, pick the grill from the dropdown (its name starts with `NCEU`), optionally change **Name**, and submit.
- Expected: The dropdown lists only Ninja grills that are in range and not added yet, no other Bluetooth devices. Both fields have an explanation. Choosing the grill creates the entry with the name entered (default "Ninja Woodfire"). Entities work as in DISC-1.

**DISC-4 — Manual address entry**

- Preconditions: Integration not set up. Do steps 1–4 once with the grill in range (type in the dropdown) and once with it unplugged (a plain text field).
- Steps:
  1. **Add Integration** → **Ninja Woodfire**. Submit something that is not an address, for example `NCEU`.
  2. Submit the address of another Bluetooth device in range.
  3. Change it in the same form to an address that does not exist, tick **Add anyway** and submit.
  4. Change it to the grill's address and submit.
- Expected: Step 1 shows a message, without a checkbox. Step 2 shows "This device does not look like a Ninja Woodfire" and an **Add anyway** checkbox. Step 3 warns again, "No signal from this address", with the checkbox cleared: a tick only counts for the address it was shown with. Nothing is added so far. Step 4 adds the grill; when it is unplugged, tick **Add anyway** after the warning, and once it is received, Connected turns on and the sensors fill. Small letters and dashes in the address are accepted.

**DISC-5 — Second grill**

- Preconditions: One grill set up; a second grill available.
- Steps: Run **Add Integration** again (or accept the discovery card) for the second grill, with a different name.
- Expected: A second config entry and device are created. Each device has its own entities, and the two do not influence each other.

**DISC-6 — Options: rename**

- Preconditions: Grill set up.
- Steps: **Settings → Devices & Services → Ninja Woodfire → Configure**. The dialog shows the device address. Change **Name** and submit. Then check the Connect switch state, and reload the integration.
- Expected: The dialog saves without error and the integration reloads with the new name, without a restart. The Connect switch keeps its state. Entity IDs do not change. Record what happens to the device name. You can also rename the device on its device page (pencil icon).

**DISC-10 — Link to the dashboard**

- Preconditions: Grill set up; a dashboard page with the card.
- Steps:
  1. **Configure** → open the list at **Dashboard with the card**, pick the page and submit. Open the grill's device page and press **Visit**, in a browser and in the Companion app.
  2. Type `my grill`, and then the name of a page that does not exist, such as `/lovelace/nothing`.
  3. Clear the field and submit.
- Expected: The list shows the pages of all dashboards, those with the card on top. Step 1 opens the dashboard with the card; the sensors stay available while saving. Step 2 shows a message for each and saves nothing; for the second one there is also a **Use anyway** checkbox, which saves it all the same. After step 3 the link is gone. Without this option there is never a link.

**DISC-7 — Passive-scanning Repair issue**

- Preconditions: Grill set up and working. Access to the adapter's scanning mode (or an ESPHome proxy configuration).
- Steps:
  1. **Settings → Devices & Services → Bluetooth → Configure** on the adapter that receives the grill; set **Scanning mode** to **Passive**. (For an ESPHome proxy, disable active scanning in its configuration.)
  2. Wait a few minutes (the integration needs about 30 consecutive partial broadcasts).
  3. Open **Settings → Repairs**.
- Expected: A warning Repair "Active Bluetooth scanning required for Ninja Woodfire" appears, explaining how to switch to active scanning, with a *Learn more* link to the README section "Active scanning required". The log shows a warning about partial advertisements. After about 25 seconds without a full broadcast, State shows `Off` and Connected turns off.

**DISC-8 — Fix the passive-scanning Repair issue**

- Preconditions: DISC-7 done; Repair issue present.
- Steps: Set **Scanning mode** back to **Active** (or re-enable active scanning on the ESPHome proxy).
- Expected: As soon as a full broadcast is received, the Repair issue disappears by itself, Connected turns on and State shows `Idle` or `Cooking`. No restart is needed.

**DISC-9 — Repair issue cleared by the Connect switch**

- Preconditions: DISC-7 done; Repair issue present.
- Steps: Turn the Connect switch off.
- Expected: The Repair issue disappears. Turn Connect on again; with passive scanning still active, the issue returns after a few minutes.

### 3.3 Monitoring (MON)

**MON-1 — State: Idle**

- Preconditions: Grill switched on, no cook running.
- Steps: Look at State.
- Expected: `Idle`.

**MON-2 — State: Preheating, Add food, Cooking, Done**

- Preconditions: Grill idle.
- Steps: Start a short cook on the grill itself without woodfire (for example Roast, 2 minutes). Watch State, Preheat Progress and Time Remaining. When the grill beeps and shows "add food", open the lid, put food in and close it. Wait until the grill shows "done", then open the lid.
- Expected: State shows `Preheating` within about 30 seconds; Preheat Progress follows the dots on the display (12, 25, 37 … %) and Time Remaining stays at the full cook time. When the grill shows "add food", State becomes `Add food`. When the lid opens, State becomes `Cooking` and Time Remaining starts counting down; Preheat Progress is empty. Halfway through the cook, while the grill shows "flip", State shows `Turn food` for about 10 seconds. When the grill shows "done" (and then "get food"), State becomes `Done`. After opening the lid, State becomes `Idle`.

**MON-2a — State: Igniting**

- Preconditions: Grill idle.
- Steps: Start a cook with woodfire on (for example Smoke, or Grill LO with the woodfire button on). Watch State, Preheat Progress and Woodfire.
- Expected: State shows `Igniting` while the display shows "ING"; Preheat Progress follows the 8 dots (about 50 seconds per dot). Woodfire is on. After igniting, State becomes `Preheating`, or `Cooking` straight away for Smoke.

**MON-2b — Lid**

- Preconditions: Grill cooking.
- Steps: Open the lid for about 5 seconds, then close it. Repeat with the grill idle.
- Expected: Lid turns on while the lid is open and off again after closing, both while cooking and while idle. State stays `Cooking` while the lid is open during a cook.

**MON-2c — State: Close lid**

- Preconditions: Grill igniting (State `Igniting`).
- Steps: Open the lid for about 10 seconds, then close it.
- Expected: State shows `Close lid` while the lid is open and the display asks to close it, then `Igniting` again.

**MON-3 — State: Off**

- Preconditions: Grill idle.
- Steps: Switch the grill off. Wait about 30 seconds.
- Expected: State shows `Off`. `Off` means switched off or out of range; it is not distinguished.

**MON-4 — Grill Temperature**

- Preconditions: Grill cooking or cooling down.
- Steps: Watch Grill Temperature during a Grill cook and during a Roast or Bake cook.
- Expected: Value in the Home Assistant unit; it follows changes within about 30 seconds and has history (graph). When the grill reports 0, the sensor shows *unknown* instead of 0. Record how it compares with the target: in Grill mode it follows the cooking temperature, in Roast it stays well below the target (known limitation).

**MON-5 — Time Remaining**

- Preconditions: Grill idle.
- Steps: Start a timed cook on the grill (for example 10 minutes). Watch Time Remaining, then end the cook.
- Expected: While cooking, the value is shown in whole minutes and counts down in line with the grill's timer (it stays at the set time during preheating). While idle, the sensor is *unknown* (empty). During a cook to a probe target, Time Remaining and Cook Time are both *unknown*: such a cook has no timer.

**MON-6 — Probe 1 Temperature and Probe 1 Connected**

- Preconditions: Grill switched on; probe 1 available.
- Steps:
  1. With no probe plugged in, look at Probe 1 Connected and Probe 1 Temperature.
  2. Plug in probe 1. Wait about 30 seconds.
  3. Warm the probe tip (for example in warm water) and compare with the grill's display.
  4. Unplug the probe.
- Expected: Without probe: Probe 1 Connected is off and Probe 1 Temperature is *unknown*. With probe: Probe 1 Connected turns on and Probe 1 Temperature shows the probe temperature in your Home Assistant unit, following the grill display. After unplugging: back to off / *unknown*.

**MON-7 — Probe 1 Target**

- Preconditions: Probe 1 plugged in.
- Steps: On the grill's own panel, start a probe cook with a manual probe target (for example 47 °C). Then start one with a food/doneness preset (for example rare beef).
- Expected: With a manual target, Probe 1 Target shows it in °C. With a preset, Probe 1 Target shows the preset's temperature (rare beef: 42 °C) and Probe 1 Preset the name (`Beef Rare (42 °C)`). Without a target it is *unknown* and Probe 1 Preset shows `Off`.

**MON-8 — Probe 2**

- Preconditions: A probe available.
- Steps: Repeat MON-6 and MON-7 with the probe in port 2.
- Expected: Probe 2 Connected, Probe 2 Temperature, Probe 2 Target and Probe 2 Preset behave like those of probe 1.

**MON-9 — Connected**

- Preconditions: Grill switched on and in range.
- Steps: Observe Connected; switch the grill off; wait about 30 seconds; switch it on again.
- Expected: On while the grill is on and in range. Turns off within about 25–35 seconds after switching off, and on again shortly after switching on. Connected is never *unavailable*; it shows off instead.

**MON-10 — Values that are never shown**

- Preconditions: none.
- Steps: Check the device page.
- Expected: There are no entities for error codes. This is a limitation of what has been found in the broadcast so far, not a failure.

**MON-11 — Values after the grill goes away**

- Preconditions: A cook is running with known values on all sensors.
- Steps: Switch the grill off (or move it out of range) and wait about 30 seconds.
- Expected: State shows `Off` and Connected is off. Unplugged or out of range: Grill Temperature, Time Remaining, Lid and the probe entities are *unavailable*, and the log has one line saying the grill is gone (and one when it is back). Switched off but still plugged in: they keep showing what the grill reports.

### 3.4 Connect switch (CONN)

**CONN-1 — Turn tracking off**

- Preconditions: Grill on and in range; Connect is on.
- Steps: Turn Connect off.
- Expected: Within a few seconds Connected is off and State shows `Off`. Cook Mode, Grill Level, Cook Temperature, Cook Time, Woodfire, the probe presets and targets, Start Cook and Stop Cook become *unavailable*. The grill itself is not affected (a running cook continues). The other sensors become *unavailable* too.

**CONN-2 — Turn tracking on**

- Preconditions: CONN-1 done.
- Steps: Turn Connect on.
- Expected: Within about 30 seconds Connected is on, State shows `Idle` or `Cooking` and the control entities are available again.

**CONN-3 — Connect state survives a restart**

- Preconditions: Connect is off.
- Steps: Restart Home Assistant.
- Expected: Connect is still off after the restart, and State is `Off`. Turn it on again to restore normal operation.

**CONN-4 — Connect is a configuration entity**

- Preconditions: none.
- Steps: Open the device page.
- Expected: Connect is listed under *Configuration*, not under *Controls*.

### 3.5 Control while idle (IDLE)

**IDLE-1 — Defaults**

- Preconditions: Home Assistant freshly restarted; grill idle.
- Steps: Look at the control entities.
- Expected: Cook Mode `Grill`, Grill Level `LO`, Cook Temperature *unavailable* (Grill uses Grill Level), Cook Time `30`, Woodfire off. Probe 1/2 Preset `Off` and Probe 1/2 Target *unknown* when the probe is plugged in, *unavailable* when it is not.

**IDLE-2 — Changing settings sends nothing**

- Preconditions: Grill idle; debug logging enabled.
- Steps: Change Cook Mode to `Bake`, Cook Temperature to `150`, Cook Time to `20` and turn Woodfire on. Watch the grill display and the log.
- Expected: Every entity immediately shows the new value. The grill does not change, does not light and its display stays idle. The log shows no Bluetooth connection or "Sending cook command" line.

**IDLE-3 — Start Cook sends the plan**

- Preconditions: IDLE-2 done (plan: Bake, 150 °C, 20 min, woodfire on).
- Steps: Press Start Cook.
- Expected: Within a few seconds the grill starts: the display shows Bake, target 150 °C and a 20-minute cook time, with woodfire on. Within about 30 seconds State is `Cooking`; Cook Mode, Cook Temperature and Cook Time show the values of the running cook; Woodfire stays on. Clean up: Stop Cook.

**IDLE-4 — Each cook mode shows the matching name on the grill**

- Preconditions: Grill idle.
- Steps: For each mode — Grill, Smoke, Bake, Roast, Dehydrate, Reheat:
  1. Select the mode in Cook Mode, set a valid temperature (or Grill Level) and a short Cook Time.
  2. Press Start Cook.
  3. Read the mode and temperature on the grill's display and in Home Assistant.
  4. Press Stop Cook and wait until State is `Idle`.
- Expected: The grill display shows the same mode and temperature as selected, and Cook Mode keeps showing that mode during the cook. Smoke starts with woodfire on.

| Mode | Suggested test values | Grill shows the matching mode (Pass/Fail) |
|---|---|---|
| Grill | MED, 5 min | |
| Smoke | 120 °C, 10 min | |
| Bake | 150 °C, 5 min | |
| Roast | 180 °C, 5 min | |
| Dehydrate | 50 °C, 10 min | |
| Reheat | 150 °C, 5 min | |

**IDLE-5 — Settings are kept between cooks**

- Preconditions: A cook started with Start Cook has ended (Stop Cook), grill idle.
- Steps: Look at the control entities.
- Expected: They show the last plan values (not the defaults), so pressing Start Cook again repeats the previous cook.

**IDLE-6 — Defaults after a restart**

- Preconditions: Plan changed to non-default values; grill idle.
- Steps: Restart Home Assistant.
- Expected: The plan resets to the defaults: Grill LO, 30 minutes, woodfire off, no probe targets.

**IDLE-7 — Limits follow the cook mode**

- Preconditions: Grill idle.
- Steps:
  1. Select Roast, set Cook Temperature 220 and Cook Time 240.
  2. Select Dehydrate. Look at Cook Temperature and Cook Time, and at the range the more-info dialog allows.
  3. Select Reheat, then Grill. Look again.
  4. With Smoke selected, try to turn Woodfire off.
- Expected:
  1. Accepted.
  2. Cook Temperature becomes 90 (Dehydrate maximum) and the dialog allows 40–90 °C in steps of 5; Cook Time stays 240 (Dehydrate allows up to 12 hours).
  3. Reheat: 130 °C, 60 minutes. Grill: Cook Temperature is *unavailable* and Grill Level shows LO.
  4. Refused with "Smoke always uses woodfire."

### 3.6 Control while cooking (CTRL)

Preconditions for all CTRL tests: a cook is running (started from Home Assistant unless stated), for example Bake, 150 °C, 30 minutes, woodfire off. Note the grill display before each step.

**CTRL-1 — Change Cook Temperature**

- Steps: Set Cook Temperature to 160.
- Expected: Within a few seconds the grill's target changes to 160 °C. Cook Mode stays Bake and Cook Time stays 30 minutes. Cook Temperature shows 160 once the broadcast follows. The grill's timer keeps counting down from the time that was left; it does not restart from the full cook time.

**CTRL-2 — Change Cook Time**

- Steps: Set Cook Time to 45.
- Expected: The grill's cook time changes to 45 minutes. Mode and target temperature stay the same. Cook Time shows 45 and Time Remaining follows.

**CTRL-3 — Woodfire during a cook is refused**

- Steps: Try to turn Woodfire on (or off) while the grill is cooking.
- Expected: Home Assistant shows an error that woodfire can only be chosen before a cook starts. Nothing is sent; the grill keeps cooking unchanged. (The grill itself also refuses this: pressing its woodfire button during a cook gives an error beep.)

**CTRL-4 — Change Cook Mode mid-cook**

- Steps: Select Roast in Cook Mode. Then select Dehydrate.
- Expected: The grill switches to Roast with the same temperature and the time that was left. On Dehydrate the temperature moves to 90 °C (its maximum). Cook Mode shows the new mode once the broadcast follows.

**CTRL-4b — Grill Level mid-cook**

- Preconditions: A Grill cook is running.
- Steps: Select HI in Grill Level.
- Expected: The grill switches to HI (265 °C). Grill Level shows HI once the broadcast follows.

**CTRL-5 — Change a cook started on the grill**

- Preconditions: A cook started on the grill's own panel with woodfire on (for example Grill LO with woodfire).
- Steps:
  1. Check that Cook Mode, Grill Level, Cook Time and Woodfire show the running cook's values.
  2. Select MED in Grill Level.
- Expected: Step 1: Woodfire is on. Step 2: the grill's level changes; mode, time and woodfire stay the same.

**CTRL-6 — Rapid successive changes**

- Steps: Change Cook Temperature, then immediately Cook Time, without waiting.
- Expected: The commands are sent one after another (each takes a few seconds). Both changes end up on the grill; no error.

**CTRL-7 — Error display**

- Preconditions: Grill cooking; the Ninja app open and connected to the grill (see REF-4) or any other condition that makes a command fail.
- Steps: Change Cook Temperature.
- Expected: Home Assistant shows an error message (toast in the UI) instead of failing silently, and the value shown falls back to the grill's actual value.

**CTRL-8 — Probe target from Home Assistant**

- Preconditions: Grill idle; probe in port 1.
- Steps:
  1. Set Probe 1 Preset to `Beef Medium (53 °C)` and press Start Cook.
  2. During the cook, set Probe 1 Target to 60.
  3. Change Cook Temperature.
  4. Set Probe 1 Preset to `Off`.
- Expected: 1. The grill starts with probe 1 on Beef Medium 5, and Probe 1 Target shows 53 °C. 2. The display shows a manual target of 60 °C (no doneness label) and Probe 1 Preset shows `Manual`. 3. The probe target stays 60 °C. 4. The probe target is cleared on the grill. Without a probe plugged in, Probe 1 Preset and Probe 1 Target are *unavailable*.

**CTRL-9 — Skip Preheat**

- Preconditions: Grill cold enough to need a preheat.
- Steps: Start a cook (for example Roast 160 °C). While the grill shows "PRE", press Skip Preheat (button or card).
- Expected: Skip Preheat is only available while preheating. The grill goes straight to "add food" and State shows *Add food*. Without pressing it, the grill keeps preheating.

### 3.7 Stop Cook (STOP)

**STOP-1 — Stop a cook started from Home Assistant**

- Preconditions: Cook started with Start Cook.
- Steps: Press Stop Cook.
- Expected: Within a few seconds the grill ends the cook. State returns to `Idle` within about 30 seconds; Time Remaining becomes *unknown*; the control entities show the cook plan again.

**STOP-2 — Stop a cook started on the grill**

- Preconditions: Cook started on the grill's own panel.
- Steps: Press Stop Cook.
- Expected: As STOP-1.

**STOP-3 — Stop during preheating**

- Preconditions: Cook just started; grill preheating.
- Steps: Press Stop Cook.
- Expected: The grill stops preheating and returns to idle. State returns to `Idle`.

### 3.8 Refusals and unavailability (REF)

**REF-1 — Start Cook while cooking is refused**

- Preconditions: Grill cooking.
- Steps: Press Start Cook.
- Expected: Error message: "The grill is already cooking. Change mode, temperature or time directly, or stop the cook first." Nothing is sent; the running cook is unchanged.

**REF-2 — Stop Cook while idle is refused**

- Preconditions: Grill idle.
- Steps: Press Stop Cook.
- Expected: Error message: "The grill is not cooking." Nothing is sent.

**REF-3 — Controls unavailable when the grill is off or out of range**

- Preconditions: Grill on, controls available.
- Steps: Switch the grill off (or carry the adapter / move the grill out of range). Wait about 30 seconds.
- Expected: Cook Mode, Grill Level, Cook Temperature, Cook Time, Woodfire, the probe presets and targets, Start Cook and Stop Cook become *unavailable*. Switch the grill on again: they become available within about 30 seconds.

**REF-4 — Ninja app holding the connection**

- Preconditions: Grill cooking or idle; the Ninja app open on a phone near the grill and showing the grill.
- Steps: Press Start Cook (idle) or change Cook Temperature (cooking).
- Expected: The command fails after up to about 20 seconds with an error such as "Timed out talking to the grill over Bluetooth. It may be out of range, or the Ninja app may be connected to it." The grill is not changed. Close the app and repeat: the command now succeeds.

**REF-5 — No adapter that can connect**

- Preconditions: The grill is only received by an adapter that cannot make connections (for example an ESPHome proxy without `active: true`, if available).
- Steps: Press Start Cook.
- Expected: Error message: "No Bluetooth adapter that can make connections is in range of the grill." Monitoring keeps working.


**REF-6 — Power On**

- Preconditions: Grill plugged in and switched off with its button (display dark), within range.
- Steps: Wait about 15 seconds, then press Power On.
- Expected: Before pressing, State is `Off`, Connected is off and Start Cook is refused with "The grill is off. Press Power On first.". After pressing, the display turns on, no cook starts, and within about 15 seconds State is `Idle` and Connected is on. Pressing Power On while the grill is on is refused.

### 3.9 The `ninja_woodfire.start_cook` action (ACT)

Run these from **Developer tools → Actions** in YAML mode.

**ACT-1 — Required fields only**

- Preconditions: One grill set up; grill idle.
- Steps:
  ```yaml
  action: ninja_woodfire.start_cook
  data:
    mode: bake
    temperature: 150
    duration: 10
  ```
- Expected: The grill starts Bake, 150 °C, 10 minutes, woodfire off. The control entities (Cook Mode, Cook Temperature, Cook Time, Woodfire) show these values. Clean up: Stop Cook.

**ACT-2 — All fields, including woodfire**

- Preconditions: Grill idle.
- Steps:
  ```yaml
  action: ninja_woodfire.start_cook
  data:
    mode: grill
    temperature: 235
    duration: 15
    woodfire: true
  ```
- Expected: The grill ignites the wood and then starts Grill MED, 15 minutes, woodfire on. The Woodfire switch is on.

**ACT-3 — Missing required field**

- Steps: Call the action without `duration` (and separately without `mode`, and without `temperature`).
- Expected: The call is rejected with a validation error before anything is sent.

**ACT-4 — Out-of-range and invalid values**

- Steps: Call the action, each time with one wrong value:
  - `temperature: 35` and `temperature: 270`;
  - `duration: 0` and `duration: 721`;
  - `mode: pizza` and `mode: air_crisp`;
  - outside the mode: `mode: grill, temperature: 200`; `mode: dehydrate, temperature: 120`; `mode: reheat, duration: 90`; `mode: smoke, woodfire: false`.
- Expected: Each call is rejected with an error message. Nothing is sent to the grill.

**ACT-5 — All mode slugs accepted**

- Steps: In the UI editor of the action, open the *Cook mode* dropdown.
- Expected: It lists Grill, Smoke, Bake, Roast, Dehydrate and Reheat (slugs `grill`, `smoke`, `bake`, `roast`, `dehydrate`, `reheat`). The temperature selector runs from 40 to 265 °C and the cook time from 1 to 720 minutes.

**ACT-6 — Refused while cooking**

- Preconditions: Grill cooking.
- Steps: Call the action as in ACT-1.
- Expected: Error "The grill is already cooking. …". The running cook is unchanged.

**ACT-7 — `device_id` with one grill**

- Preconditions: One grill set up; grill idle.
- Steps: Call the action with `device_id` set to the grill (pick it with the *Grill* selector in UI mode).
- Expected: The grill starts as requested. Without `device_id` the call works as well (ACT-1).

**ACT-8 — Multiple grills**

- Preconditions: Two grills set up and idle.
- Steps:
  1. Call the action without `device_id`.
  2. Call it with `device_id` of the second grill.
  3. Call it with the `device_id` of a device from another integration.
- Expected:
  1. Rejected: "Choose a grill (device_id): none or more than one is set up."
  2. Only the second grill starts; the first is unchanged.
  3. Rejected: "That device is not a loaded Ninja Woodfire grill."

**ACT-9 — No grill loaded**

- Preconditions: The only config entry disabled (or not set up).
- Steps: Call the action as in ACT-1.
- Expected: Rejected: "Choose a grill (device_id): none or more than one is set up."

**ACT-10 — Use in an automation**

- Preconditions: Grill idle.
- Steps: Create a script or automation that calls the action (example from the README), and run it.
- Expected: The grill starts as with the Developer tools call.

### 3.10 Limitations (LIM)

**LIM-1 — Woodfire of a cook started on the grill**

- Steps:
  1. Start a cook with woodfire on from the grill's own panel. Check the Woodfire switch.
  2. While that cook runs, change Cook Time from Home Assistant and watch the grill's woodfire indication.
- Expected:
  1. The switch is on (the grill reports woodfire).
  2. Woodfire stays on.

**LIM-2 — Air Crisp and Broil**

- Steps: Open Cook Mode.
- Expected: Air Crisp and Broil are not listed (the Woodfire Pro Connect XL does not have them). On another model that does, record what the grill does.

**LIM-3 — Temperatures in °F**

- Preconditions: Home Assistant unit system set to US customary (in a test instance).
- Steps: Look at the temperature sensors, Cook Temperature and the probe targets. Set Cook Temperature to 400 °F in Roast.
- Expected: All are shown in °F. The grill gets 205 °C (400 °F rounded to the nearest Roast step). Plug in probe 1: the Probe 1 Preset names show °F, for example `Beef Medium (127 °F)`.

### 3.11 Diagnostics (DIAG)

**DIAG-1 — Download diagnostics**

- Preconditions: Grill on and in range.
- Steps: **Settings → Devices & Services → Ninja Woodfire → ⋮ → Download diagnostics**.
- Expected: A JSON file downloads containing `connect_enabled`, `recently_seen`, `connected`, the decoded broadcast data (`raw_encrypted_len`, `decoded_plaintext_hex` with the address bytes masked as `**`, `decoded_fields`) and a `parsed` block with cook mode, temperatures, times and probe data that match the entities. The integration's own data block does not include the grill's Bluetooth address; still check the whole file before sharing it publicly.

**DIAG-2 — Diagnostics while the grill is off**

- Preconditions: Grill switched off for at least a minute, or Connect off.
- Steps: Download diagnostics.
- Expected: The download works; `recently_seen` and `connected` are `false`.

### 3.12 Robustness (ROB)

**ROB-1 — Grill switched off mid-cook**

- Preconditions: Cook running, started from Home Assistant.
- Steps:
  1. Switch the grill off at the grill.
  2. Wait about 30 seconds and check the entities.
  3. Switch the grill on again (no cook).
- Expected: Step 2: State `Off`, Connected off, controls *unavailable*, no errors in the log. Step 3: within about 30 seconds State `Idle`, Connected on, controls available, showing the cook plan. Start Cook works again.

**ROB-2 — Home Assistant restart during a cook**

- Preconditions: Cook running.
- Steps: Restart Home Assistant. Do not touch the grill.
- Expected: The cook continues on the grill. After the restart, within about 30 seconds State is `Cooking`, Grill Temperature and Time Remaining show live values and the controls show the running cook, including Woodfire. Stop Cook works.

**ROB-3 — Out of range and back**

- Preconditions: Grill on and idle.
- Steps: Move the grill or the adapter out of range (or shield it) for at least a minute, then bring it back.
- Expected: Out of range: State `Off`, Connected off, controls *unavailable*. Back in range: everything recovers by itself within about 30 seconds; no reload or restart needed.

**ROB-4 — Weak signal**

- Preconditions: Grill at the edge of the adapter's range.
- Steps: Send five commands (alternating Cook Temperature changes during a cook).
- Expected: Most commands succeed. Failed commands show an error message and leave the grill unchanged; a retry succeeds. Record the number of failures.

**ROB-5 — Reload and remove**

- Steps:
  1. **Settings → Devices & Services → Ninja Woodfire → ⋮ → Reload**.
  2. Delete the integration entry.
- Expected: Reload works without errors and the entities recover. After deleting, the device, its entities and any passive-scanning Repair issue are gone. The grill is not affected.

**ROB-6 — Adapter restart**

- Preconditions: Grill on.
- Steps: Restart the Bluetooth adapter (unplug a USB dongle, or restart the ESPHome proxy).
- Expected: Entities go to `Off` / unavailable while the adapter is gone and recover by themselves when it is back.

### 3.13 Notifications blueprint (NOTIF)

Preconditions for all NOTIF tests: the blueprint from the README is imported, and one automation is created from it with your grill and a phone with the Home Assistant Companion app; all notifications are ticked.

**NOTIF-1 — Import and related device**

- Steps: Import the blueprint with the button in the README. Create the automation. Open the grill's device page.
- Expected: Import works without errors. The automation is listed under *Related* (or in the automations card) on the grill's device page.

**NOTIF-2 — Grill online**

- Steps:
  1. With the grill switched off for at least a minute, switch it on.
  2. Tap the notification (or its *Open grill* button).
  3. Switch the grill off again.
  4. Restart Home Assistant while the grill is on.
- Expected: Step 1: a "*name of your grill* is online" notification arrives. Step 2: the grill's device page opens. Step 3: the notification is removed. Step 4: no notification.

**NOTIF-3 — Preheat ready / add food**

- Steps: Start a cook that preheats (for example Roast). Wait for "add food", then open the lid.
- Expected: A notification arrives when State becomes `Add food` and is removed when you open the lid. Tapping it opens the grill's device page.

**NOTIF-4 — Turn food**

- Steps: Start a short timed cook (for example Grill LO, 4 minutes) and let it run.
- Expected: A turn-food notification arrives when the grill shows "flip" (halfway through the cook; State shows `Turn food` for about 10 seconds). Opening the lid, or the end of the cook, removes the notification.

**NOTIF-5 — Food ready (timer)**

- Steps: Let a timed cook without a probe target run to the end, then open the lid.
- Expected: A food-ready notification arrives when State becomes `Done`, and is removed when you open the lid.

**NOTIF-6 — Food ready (probe)**

- Steps: Start a probe cook, once with a manual probe target and once with a food/doneness preset. Let the probe reach its target and the grill finish.
- Expected: In both cases one food-ready notification (with "(probe 1)" in the message) arrives when the probe reaches Probe 1 Target; no second notification when the grill shows "done".

**NOTIF-7 — Stopped cook**

- Steps: Start a cook and press Stop Cook (or stop it on the grill).
- Expected: No food-ready notification.

**NOTIF-8 — Back in range**

- Steps: While the grill shows "done" (or "add food"), move it or the adapter out of range for a few minutes, then bring it back.
- Expected: Only the "... is online" notification arrives; the "food ready" (or "add food") notification is not sent again.

**NOTIF-9 — Open on tap**

- Steps: Make a dashboard with only the grill card (README, "A dashboard with only the card"). Enter its path, for example `/dashboard-grill/0`, under *Open on tap* in the automation. Trigger a notification (for example switch the grill off for a minute and on again) and tap it. Then empty *Open on tap* and repeat.
- Expected: With a path, the dashboard with the card opens. With *Open on tap* empty, the grill's device page opens.

**NOTIF-10 — Several phones**

- Preconditions: two phones with the Home Assistant Companion app.
- Steps: Choose both phones in the automation. Switch the grill off for at least a minute and on again. Then switch it off.
- Expected: The "online" notification arrives on both phones and is removed from both.

### 3.14 Dashboard card (CARD)

Preconditions for all CARD tests: a dashboard with the card (`type: custom:ninja-woodfire-card`), the grill on and in range unless a step says otherwise. Check on a computer and on a phone.

**CARD-1 — Add the card**

- Steps: Edit a dashboard, **Add card**, search for *Ninja Woodfire*. Add it without options.
- Expected: The card is listed and shows the grill: its name as title, the integration's icon, a status label. No resource had to be added. Tapping the icon or the name opens the grill's device page.

**CARD-2 — Light and dark**

- Steps: Switch the Home Assistant theme between light and dark.
- Expected: The card follows: cream with dark text in light, night blue with light text in dark, with the dark version of the icon. Orange for Start and the selected mode, blue for Stop and the probes.

**CARD-3 — Idle settings**

- Steps: Pick each cook mode with the buttons. In Grill, pick LO, MED, HI. Type a cook time and a temperature; use − and +. Switch woodfire on and off; pick Smoke.
- Expected: Grill shows Grill level and no temperature; the other modes show Cook temp. A typed value is taken on Enter or when leaving the field, and moved into the mode's range. Clicking a field selects its value (computer); tapping empties it with the old value as a hint, and leaving it empty keeps the old value (phone). Woodfire is off by default; with Smoke it is on and cannot be changed, and after leaving Smoke it is back to what you had chosen before. Nothing is sent to the grill.

**CARD-4 — Probe**

- Steps: Plug in probe 1. Pick a preset, then Manual, then Off.
- Expected: A probe tile appears with the probe temperature. With a preset or Manual, Cook time is replaced by "Cooking to the probe target, no timer"; with Manual a Target row with − and + appears. With Off, Cook time is back. Unplugged, the tile disappears. With *Hide the food presets of the probes* on in the card's settings, the list only has Off and Manual (and a preset that was already chosen).

**CARD-5 — During a cook**

- Steps: Start a cook from the card, with and without woodfire. Watch it through preheat, add food, cooking and done. Change the temperature and the mode during the cook. Stop it.
- Expected: The ring shows igniting/preheating progress, "Ready" at add food, the time left during a timed cook (the probe temperature against its target during a probe cook), "Done" at the end. The status label and the line under the title follow the grill. A change shows straight away with "Sending to the grill…" under the title until the grill has taken it over; several quick presses on − or + are sent as one command. Woodfire is not shown during the cook. Stop ends the cook.

**CARD-6 — Off and out of range**

- Steps: Switch the grill off (plugged in). Press Power on. Then take the grill out of range (or turn Connect off).
- Expected: Off: only the Power on button and a short text. Power on switches the grill on and the controls come back. Out of range: "Not connected", the label "No signal" and only a message.

**CARD-7 — Larger font**

- Steps: Set a larger font on the phone. Open the card during a cook (preferably a probe cook) and while the grill is idle.
- Expected: The text in the ring stays inside the ring. All labels, values and buttons can be read and do not overlap.

**CARD-8 — Extra sensors**

- Preconditions: another thermometer in Home Assistant.
- Steps: Edit the card and choose one or more *Extra sensors*. Give one a name and a target with the pencil. Open the card on a second device with the same user. Make a sensor unavailable; then set *Show extra sensors* to *Always*. Select *Clear name and target*.
- Expected: Without extra sensors the card is unchanged. The sensors show below the grill's probes, also when the grill is off. The name and target show on both devices; the bar follows the temperature and turns orange at the target. A sensor without a value is hidden, or shows "—" with *Always*. Clearing brings back the sensor's own name. *Hide for now* (behind the pencil) replaces the sensor with a line "1 sensor hidden" on both devices; that line opens a list with *Show*, which brings it back with its name and target.

## 4. Results checklist

Report header: integration version ____ · Home Assistant version ____ · installation method ____ · Bluetooth adapter ____ (scanning mode ____) · grill model ____ · date ____

| ID | Test | Result (Pass/Fail/Skipped) | Notes |
|---|---|---|---|
| Automated | `pytest tests/ -v` and `node --test tests/card.test.js` | | |
| INST-1 | Install via Marketplace | | |
| INST-2 | Install via HACS | | |
| INST-3 | HACS moves to Marketplace | | |
| INST-4 | Manual installation | | |
| INST-5 | Upgrade removes obsolete entities | | |
| INST-6 | Minimum HA version | | |
| DISC-1 | Automatic discovery | | |
| DISC-2 | Already configured | | |
| DISC-3 | Pick from list | | |
| DISC-4 | Manual address | | |
| DISC-5 | Second grill | | |
| DISC-6 | Options: rename | | |
| DISC-7 | Passive-scanning Repair raised | | |
| DISC-8 | Repair fixed by active scanning | | |
| DISC-9 | Repair cleared by Connect off | | |
| DISC-10 | Link to the dashboard | | |
| MON-1 | State Idle | | |
| MON-2 | State Preheating / Add food / Cooking / Turn food / Resting / Done | | |
| MON-2a | State Igniting | | |
| MON-2b | Lid | | |
| MON-2c | State Close lid | | |
| MON-3 | State Off | | |
| MON-4 | Grill Temperature | | |
| MON-5 | Time Remaining | | |
| MON-6 | Probe 1 Temperature / Connected | | |
| MON-7 | Probe 1 Target | | |
| MON-8 | Probe 2 Connected / Target / Preset | | |
| MON-9 | Connected | | |
| MON-10 | Values never shown | | |
| MON-11 | Values after grill goes away | | |
| CONN-1 | Connect off | | |
| CONN-2 | Connect on | | |
| CONN-3 | Connect survives restart | | |
| CONN-4 | Connect is configuration | | |
| IDLE-1 | Defaults | | |
| IDLE-2 | Idle changes send nothing | | |
| IDLE-3 | Start Cook sends plan | | |
| IDLE-4 | 6 modes on grill display | | |
| IDLE-5 | Plan kept between cooks | | |
| IDLE-6 | Defaults after restart | | |
| IDLE-7 | Number limits | | |
| CTRL-1 | Change temperature mid-cook | | |
| CTRL-2 | Change cook time mid-cook | | |
| CTRL-3 | Woodfire mid-cook refused | | |
| CTRL-4 | Change mode mid-cook | | |
| CTRL-4b | Grill Level mid-cook | | |
| CTRL-5 | Change grill-started cook | | |
| CTRL-6 | Rapid successive changes | | |
| CTRL-7 | Error display | | |
| CTRL-8 | Probe target from Home Assistant | | |
| CTRL-9 | Skip Preheat | | |
| STOP-1 | Stop HA-started cook | | |
| STOP-2 | Stop grill-started cook | | |
| STOP-3 | Stop during preheat | | |
| REF-1 | Start while cooking refused | | |
| REF-2 | Stop while idle refused | | |
| REF-3 | Controls unavailable when off | | |
| REF-4 | Ninja app holds connection | | |
| REF-5 | No connectable adapter | | |
| REF-6 | Power On | | |
| ACT-1 | Required fields | | |
| ACT-2 | All fields | | |
| ACT-3 | Missing field rejected | | |
| ACT-4 | Out-of-range rejected | | |
| ACT-5 | Mode slugs / selectors | | |
| ACT-6 | Refused while cooking | | |
| ACT-7 | device_id, one grill | | |
| ACT-8 | Multiple grills | | |
| ACT-9 | No grill loaded | | |
| ACT-10 | Automation | | |
| LIM-1 | Woodfire of a grill-started cook | | |
| LIM-2 | Air Crisp and Broil not offered | | |
| LIM-3 | °C / unit conversion | | |
| DIAG-1 | Download diagnostics | | |
| DIAG-2 | Diagnostics while off | | |
| ROB-1 | Grill off mid-cook | | |
| ROB-2 | HA restart during cook | | |
| ROB-3 | Out of range and back | | |
| ROB-4 | Weak signal | | |
| ROB-5 | Reload and remove | | |
| ROB-6 | Adapter restart | | |
| NOTIF-1 | Import and related device | | |
| NOTIF-2 | Grill online | | |
| NOTIF-3 | Preheat ready / add food | | |
| NOTIF-4 | Turn food | | |
| NOTIF-5 | Food ready (timer) | | |
| NOTIF-6 | Food ready (probe) | | |
| NOTIF-7 | Stopped cook | | |
| NOTIF-8 | Back in range, no repeat | | |
| NOTIF-9 | Open on tap | | |
| NOTIF-10 | Several phones | | |
| CARD-1 | Add the card | | |
| CARD-2 | Light and dark | | |
| CARD-3 | Idle settings | | |
| CARD-4 | Probe | | |
| CARD-5 | During a cook | | |
| CARD-6 | Off and out of range | | |
| CARD-7 | Larger font | | |
| CARD-8 | Extra sensors | | |
