# HA Ninja Woodfire

[![Marketplace](https://img.shields.io/badge/Marketplace-custom_repository-orange.svg)](https://next.home-assistant.io/integrations/marketplace/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<img src="custom_components/ninja_woodfire/brand/icon@2x.png" alt="Ninja Woodfire icon" width="88" align="left" hspace="16" />

A local Home Assistant integration for the Ninja Woodfire outdoor grill. Monitor the grill and start, stop and adjust cooks from Home Assistant, entirely over Bluetooth Low Energy: no cloud, no Ninja account, and the grill never needs an internet connection.

<br clear="left" />

## Features

- **Monitoring** of grill state, grill temperature, time remaining and probes.
- **Control**: choose the cook mode, target temperature, cook time and woodfire; start and stop a cook; change a running cook.
- **`ninja_woodfire.start_cook` action** to start a cook from automations and scripts.
- **Fully local.** Monitoring comes from the grill's Bluetooth broadcasts. Commands go over a short Bluetooth connection that Home Assistant opens for each command and closes straight after.

## Supported devices

Developed and tested with a **Ninja Woodfire Pro Connect XL**. Other Ninja Woodfire models have not been tested. Reports from owners of other models are welcome.

## Requirements

- Home Assistant 2026.6.0 or newer.
- A Bluetooth adapter in range of the grill: built-in, a USB dongle, or an ESPHome Bluetooth proxy.
- The adapter must use **active scanning** (see [Active scanning required](#active-scanning-required)).
- For control, the adapter must also be able to make Bluetooth connections. An ESPHome Bluetooth proxy needs `bluetooth_proxy: active: true` in its configuration.

`pycryptodome` is declared in the manifest and installed automatically by Home Assistant.

## Installation

### Marketplace

1. **Settings → Marketplace**.
2. Select **Add from link** (upper-right corner).
3. Under **GitHub link**, enter `PlukZelf/ha-ninja-woodfire` and select **Add**. If asked for a **Type**, choose *Integration*.
4. Open **Ninja Woodfire**, select **Install**, check the version and select **Install** again.
5. Restart Home Assistant if a Repair asks for it.

Adding a custom repository needs a GitHub connection; the Marketplace asks you to sign in to GitHub the first time.

On Home Assistant 2026.10 or older, which has no Marketplace yet, add the same repository as a custom repository in HACS instead.

### Manual

```bash
cp -r custom_components/ninja_woodfire /config/custom_components/
```

Then restart Home Assistant.

## Setup

1. Power on the grill and keep it within Bluetooth range.
2. **Settings → Devices & Services → Add Integration**, search for **Ninja Woodfire**.
3. The grill is usually discovered over Bluetooth automatically. If not, pick it from the list or enter its Bluetooth address manually (for example `AA:BB:CC:DD:EE:FF`).

No pairing is needed.

## Active scanning required

The grill splits its status across two Bluetooth packets: one rides in the regular advertisement, the other in the **scan response**. The scan response is only sent to scanners that do *active* scanning. With passive scanning, Home Assistant only receives half of the data and can never read the grill's state.

Home Assistant's built-in Bluetooth integration uses active scanning by default, so this normally works out of the box. If passive scanning is enabled (on the adapter or on an ESPHome Bluetooth proxy), the integration notices that it only receives half of the data and raises a **Repair** issue in Home Assistant.

To fix it:

1. **Settings → Devices & Services → Bluetooth**, click **Configure** on your Bluetooth adapter.
2. Set **Scanning mode** to **Active** (the dropdown offers Auto / Active / Passive).
3. If the grill is received through an ESPHome Bluetooth proxy, enable active scanning in that proxy's configuration instead.

## Entities

All entities belong to one device per grill. Entity IDs are based on the device name, so with a device named "Ninja Woodfire" the temperature sensor becomes `sensor.ninja_woodfire_grill_temperature`. You can rename the device in Home Assistant.

### Monitoring

| Entity | Type | Description |
|--------|------|-------------|
| State | Sensor | `Off`, `Idle`, `Preheating`, `Add food` or `Cooking`. `Add food` means the grill is at temperature and waits for you to open the lid; the cook timer starts when you do. `Off` means the grill is switched off or out of range. |
| Grill Temperature | Sensor | Current temperature inside the grill, shown in your Home Assistant unit. |
| Time Remaining | Sensor | Cook time left, shown as H:MM:SS. Only while cooking. |
| Probe 1 Temperature | Sensor | Probe 1 temperature (°C). Only while probe 1 is plugged in. |
| Probe 1 Target | Sensor | Probe 1 target temperature (°C). Only while a probe 1 target is set. |
| Probe 2 Target | Sensor | Probe 2 target temperature (°C). Only while a probe 2 target is set. |
| Lid | Binary sensor | On while the lid is open. |
| Connected | Binary sensor | On while the grill is switched on and in range. |
| Probe 1 Connected | Binary sensor | Probe 1 is plugged in. |
| Probe 2 Connected | Binary sensor | Probe 2 is plugged in. |

### Control

| Entity | Type | Description |
|--------|------|-------------|
| Cook Mode | Select | Grill, Smoke, Air Crisp, Bake, Roast, Broil, Dehydrate, Reheat. |
| Target Temperature | Number | 40–260 °C in steps of 5. |
| Cook Time | Number | 1–1440 minutes. |
| Woodfire | Switch | Woodfire (wood smoke flavour) on or off. Can only be changed before a cook starts. |
| Start Cook | Button | Start a cook with the Cook Mode, Target Temperature, Cook Time and Woodfire settings. |
| Stop Cook | Button | End the running cook. |
| Connect | Switch (configuration) | Turns Bluetooth tracking of this grill on or off. When off, Home Assistant ignores the grill: Connected stays off, State shows `Off` and the control entities are unavailable. |

Control entities are unavailable while the grill is off or out of range. The "while cooking" behaviour below also applies while the grill is preheating or waiting for food.

## How control works

The control entities behave differently depending on whether the grill is cooking.

**While the grill is cooking**, changing Cook Mode, Target Temperature or Cook Time is sent to the grill immediately. Woodfire can only be chosen before a cook starts, just like on the grill itself. Only the setting you changed is updated; the others stay as they are, and the timer keeps counting down from the time that is left. Changing Cook Time sets a new countdown. The control entities show the values of the running cook.

**While the grill is idle**, the same entities only prepare the next cook. Nothing is sent to the grill. Press **Start Cook** to start the grill with those settings. This is deliberate: adjusting a slider can never light the grill by accident.

- Defaults for the next cook: Grill, 200 °C, 30 minutes, woodfire off.
- These settings are kept in memory and reset to the defaults when Home Assistant restarts.

**Stop Cook** ends the running cook.

Start Cook is refused while the grill is already cooking (change the settings directly, or stop the cook first). Stop Cook is refused while the grill is idle. In both cases Home Assistant shows an error message.

Each command takes a few seconds: Home Assistant connects to the grill, sends the command and disconnects. The grill's own display and the integration's sensors show the result shortly after.

**Close the Ninja app on your phone** while controlling the grill from Home Assistant. The app can hold the grill's Bluetooth connection, and then commands from Home Assistant time out.

## Action: `ninja_woodfire.start_cook`

Starts a cook in one step, for use in automations and scripts. The values given also become the current settings of the control entities.

| Field | Required | Description |
|-------|----------|-------------|
| `mode` | yes | `grill`, `smoke`, `air_crisp`, `bake`, `roast`, `broil`, `dehydrate` or `reheat` |
| `temperature` | yes | Target temperature in °C, 40–260 |
| `duration` | yes | Cook time in minutes, 1–1440 |
| `woodfire` | no | `true` or `false` (default `false`) |
| `device_id` | no | The grill to start. Only needed when more than one grill is set up. |

Like the Start Cook button, the action is refused while the grill is already cooking.

```yaml
action: ninja_woodfire.start_cook
data:
  mode: smoke
  temperature: 120
  duration: 240
  woodfire: true
```

## Notifications

Three ready-made automation blueprints send a notification to your phone (Home Assistant Companion app), with their own icon and colour on Android and as time-sensitive notifications on iOS. Click a button to import a blueprint into your Home Assistant:

| Blueprint | Notifies when | Import |
|---|---|---|
| 🔥 Preheat ready / add food | the grill is at temperature and shows "add food"; the notification disappears when you open the lid | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPlukZelf%2Fha-ninja-woodfire%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fninja_woodfire%2Fadd_food.yaml) |
| 🔄 Turn food | a set part of the cook time has passed (default halfway) | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPlukZelf%2Fha-ninja-woodfire%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fninja_woodfire%2Fturn_food.yaml) |
| 🍽️ Food ready | you choose: the cook timer runs out, or a probe reaches its target (probe 2 once its temperature is available); the notification disappears when you open the lid | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPlukZelf%2Fha-ninja-woodfire%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fninja_woodfire%2Ffood_ready.yaml) |

After importing, create an automation from the blueprint and pick your grill and your phone; the blueprint finds the right sensors itself. Title and message can be changed, for example into your own language.

Stopping a cook yourself does not send a "food ready" notification.

## Limitations

- Woodfire on/off, cook progress, error codes and the probe 2 temperature have not been found in the grill's broadcast, so there are no entities for these yet.
- The Woodfire switch shows what Home Assistant last sent. For a cook started on the grill itself the grill does not report it, so the switch is unavailable during that cook.
- Each cook mode has its own temperature limits on the grill, and the grill applies them. The 40–260 °C range in Home Assistant is the overall range, not the range of every mode.
- In Grill mode the grill itself only offers LO, MED and HI. LO corresponds to a Target Temperature of 204 °C; the values for MED and HI have not been confirmed yet.
- Probe settings (target temperature, doneness) cannot be set from Home Assistant.
- Target Temperature is set in °C. The temperature sensors are shown in the unit set in Home Assistant.

## Development

Layout of the integration in `custom_components/ninja_woodfire/`:

```
__init__.py           Setup, teardown and the start_cook action
config_flow.py        Config flow (Bluetooth discovery + manual address)
coordinator.py        Tracks the grill's broadcasts and state
bluetooth.py          Bluetooth advertisement listener
crypto.py, advert*.py Decoding of the grill's broadcasts
control.py            Cook plan and Bluetooth commands
gatt_crypto.py        Command message encoding
protocol.py           Shared state types
sensor.py, binary_sensor.py, number.py, select.py, switch.py, button.py
                      Entities
diagnostics.py        Home Assistant diagnostics
```

Run the tests with:

```bash
pytest tests/ -v
```

## Contributing

Help is especially welcome with testing on other Ninja Woodfire models. See [CONTRIBUTING.md](CONTRIBUTING.md) first, and [TESTING.md](TESTING.md) for how to test a release on a real grill. Tests run automatically on GitHub for every change. Changes are tracked in [CHANGELOG.md](CHANGELOG.md); open items are in [ROADMAP.md](ROADMAP.md).

## Disclaimer

Unofficial and independent, not affiliated with or endorsed by SharkNinja. "Ninja" and "Woodfire" are trademarks of SharkNinja Operating LLC.

## License

MIT, see [LICENSE](LICENSE).
