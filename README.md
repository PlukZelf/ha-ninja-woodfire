# HA Ninja Woodfire

[![Marketplace](https://img.shields.io/badge/Marketplace-custom_repository-orange.svg)](https://next.home-assistant.io/integrations/marketplace/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<img src="custom_components/ninja_woodfire/brand/icon@2x.png" alt="Ninja Woodfire icon" width="88" align="left" hspace="16" />

A local Home Assistant integration for the [Ninja](https://www.ninjakitchen.com) Woodfire outdoor grill. Monitor the grill and start, stop and adjust cooks from Home Assistant, entirely over Bluetooth Low Energy: no cloud, no Ninja account, and the grill never needs an internet connection.

<br clear="left" />

## Features

- **Monitoring** of the cook phase (igniting, preheating, add food, cooking, turn food, resting, done), preheat progress, lid, woodfire, grill temperature, time remaining and both probes.
- **Control**: choose the cook mode, grill level or cook temperature, cook time and woodfire within the limits of each mode; set a probe target (manual or a food/doneness preset); start and stop a cook; change a running cook.
- **Dashboard card** that shows only the controls that apply right now, and extra sensors of your choice.
- **Notifications** on one or more phones, with a ready-made blueprint.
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

### HACS (Home Assistant 2026.10 and older)

Home Assistant 2026.10 and older has no Marketplace. In HACS, open **⋮ → Custom repositories**, add `https://github.com/PlukZelf/ha-ninja-woodfire` as type *Integration*, install **Ninja Woodfire** and restart Home Assistant.

### Manual

Download `ninja_woodfire.zip` from the [latest release](https://github.com/PlukZelf/ha-ninja-woodfire/releases/latest) and extract it into `/config/custom_components/`, or copy the folder from a checkout of this repository:

```bash
cp -r custom_components/ninja_woodfire /config/custom_components/
```

Then restart Home Assistant.

## Setup

1. Power on the grill and keep it within Bluetooth range.
2. **Settings → Devices & Services → Add Integration**, search for **Ninja Woodfire**.
3. The grill is usually discovered over Bluetooth automatically. If not, pick it from the list, which shows the Ninja grills that are in range and not added yet, or type its Bluetooth address (for example `AA:BB:CC:DD:EE:FF`). Any address can be added. When Home Assistant receives nothing from it or does not recognize it as a Ninja grill, you get a warning; correct the address, or tick **Add anyway**.

No pairing is needed.

### Removing the integration

1. **Settings → Devices & Services → Ninja Woodfire → ⋮ → Delete**. This removes the grill with its entities; nothing changes on the grill itself.
2. Remove the dashboard card and any automations made with the notifications blueprint.
3. To remove the files too, uninstall Ninja Woodfire in the Marketplace or HACS (or delete `/config/custom_components/ninja_woodfire`) and restart Home Assistant.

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
| State | Sensor | `Off`, `Idle`, `Igniting`, `Preheating`, `Add food`, `Cooking`, `Turn food`, `Resting`, `Done`, `Lid or grill` or `Close lid`. `Igniting` means the woodfire is being lit (Smoke, or another mode with woodfire on). `Add food` means the grill is at temperature and waits for you to open the lid; the cook timer starts when you do. `Turn food` is shown for about 10 seconds when the grill shows "flip" halfway through the cook. `Resting` comes after a probe cook: the probe has reached its target and the meat rests for 5 minutes ("rest" on the display). `Done` means the cook has finished ("done" / "get food" on the display) until you open the lid; after a probe cook it stays until you stop the cook. `Lid or grill` means a start was refused because the lid is open or the grill plate is out ("lid or grill" on the display); the grill keeps the cook and starts it as soon as you close the lid. `Close lid` means the lid is open while the woodfire is being lit; close it to continue. `Off` means the grill is switched off or out of range. |
| Preheat Progress | Sensor | Progress of igniting and preheating in %, following the 8 dots on the display. The grill may skip the last dots when it is already hot. Empty in other phases. |
| Grill Temperature | Sensor | Temperature measured by the grill, shown in your Home Assistant unit. See Limitations. |
| Time Remaining | Sensor | Cook time left, in minutes (another unit can be chosen in the entity settings). Only while cooking; stays at the set time during preheating and starts counting after "add food". Unknown when cooking to a probe target, which has no timer. |
| Probe 1 Temperature | Sensor | Probe 1 temperature, shown in your Home Assistant unit (°C or °F). Only while probe 1 is plugged in. |
| Probe 2 Temperature | Sensor | Probe 2 temperature, shown in your Home Assistant unit (°C or °F). Only while probe 2 is plugged in. |
| Lid | Binary sensor | On while the lid is open. Also on while the grill plate is out (the grill reports both the same way). |
| Connected | Binary sensor | On while the grill is switched on and in range. |
| Probe 1 Connected | Binary sensor | Probe 1 is plugged in. |
| Probe 2 Connected | Binary sensor | Probe 2 is plugged in. |

### Control

| Entity | Type | Description |
|--------|------|-------------|
| Cook Mode | Select | Grill, Smoke, Bake, Roast, Dehydrate, Reheat. |
| Grill Level | Select | LO, MED or HI. Only in the Grill mode. |
| Cook Temperature | Number | The grill's target temperature, within the range of the cook mode (see the table below). Not in the Grill mode, which uses Grill Level. |
| Cook Time | Number | Minutes, within the range of the cook mode. Unknown while cooking to a probe target, which has no timer. |
| Woodfire | Switch | Woodfire (wood smoke flavour). Shows the setting of the running cook; can only be changed before a cook starts. Always on for Smoke. |
| Start Cook | Button | Start a cook with the Cook Mode, Cook Temperature, Cook Time, Woodfire and probe settings. |
| Stop Cook | Button | End the running cook. |
| Skip Preheat | Button | End the preheat now: the grill goes straight to "add food". Only while the grill is preheating. |
| Power On | Button | Switch the grill on when it is off (plugged in, display dark). Starts no cook. |
| Probe 1 Preset / Probe 2 Preset | Select | `Off`, `Manual`, or a food and doneness preset such as `Beef Medium (53 °C)` (in °F when Home Assistant uses °F) (Beef, Chicken, Pork, Fish, Lamb). Only while that probe is plugged in. |
| Probe 1 Target / Probe 2 Target | Number | The probe's target temperature, 40–99 °C (or the same range in °F). Shows the manual target or the temperature of the chosen preset; setting a value makes it a manual target. Only while that probe is plugged in. |
| Connect | Switch (configuration) | Turns Bluetooth tracking of this grill on or off. When off, Home Assistant ignores the grill: Connected stays off, State shows `Off` and the control entities are unavailable. |

Temperatures are shown and set in the unit set in Home Assistant (°C or °F). A value in °F is rounded to the nearest temperature the grill allows in that mode.

When no broadcasts come in (unplugged, out of range, or Connect turned off), the sensors and controls are unavailable instead of keeping an old value; only State (`Off`), Connected and the Connect switch stay readable. A grill that is switched off but plugged in still reports its values. The "while cooking" behaviour below also applies while the grill is igniting, preheating or waiting for food.

The limits are those of the grill's own panel:

| Cook mode | Temperature | Cook time |
|---|---|---|
| Grill | LO 204 °C, MED 235 °C, HI 265 °C | 1 minute – 1 hour |
| Smoke | 55 °C ("CLD"), then 60–210 °C in steps of 5 | 10 minutes – 12 hours |
| Bake | 120–210 °C in steps of 10 | 1 minute – 4 hours |
| Roast | 120–220 °C in steps of 5 | 1 minute – 4 hours |
| Dehydrate | 40–90 °C in steps of 5 | 10 minutes – 12 hours |
| Reheat | 130–210 °C in steps of 5 | 1 minute – 1 hour |

Woodfire can be added to every mode; Smoke always uses it, and gives back your own choice when you pick another mode. With woodfire on, the grill first ignites the wood (about 7 minutes) before it preheats or starts cooking.

## How control works

The control entities behave differently depending on whether the grill is cooking.

**While the grill is cooking**, changing Cook Mode, Grill Level, Cook Temperature, Cook Time or a probe target is sent to the grill immediately. (On the grill's own panel a probe target can only be chosen at the start; from Home Assistant it can also be changed during a cook.) Woodfire can only be chosen before a cook starts. (After refilling the pellets you can light them again with the Woodfire button on the grill, not from Home Assistant.) Only the setting you changed is updated; the others stay as they are, and the timer keeps counting down from the time that is left. Changing Cook Time sets a new countdown. When you change the cook mode, the temperature and time move into the range of the new mode, the probe targets are kept, and the grill starts the new mode with its own preheat; when it is already hot it goes straight to "add food". The control entities show the values of the running cook.

**While the grill is idle**, the same entities only prepare the next cook. Nothing is sent to the grill. Press **Start Cook** to start the grill with those settings. This is deliberate: adjusting a slider can never light the grill by accident.

- Defaults for the next cook: Grill LO, 30 minutes, woodfire off.
- When you change the cook mode, the temperature and time move into the range of the new mode.
- After a cook has finished (`Done`), the grill counts as idle: you can prepare and start the next cook.
- These settings are kept in memory and reset to the defaults when Home Assistant restarts.

**Stop Cook** ends the running cook.

**Power On** switches the grill on from standby: the display turns on and the grill is idle. It only works while the grill is off. Start Cook is refused while the grill is off, so press Power On first. Switching the grill off is only possible with the button on the grill (or it switches itself off after a while).

Start Cook is refused while the grill is already cooking (change the settings directly, or stop the cook first). Stop Cook is refused while the grill is idle. In both cases Home Assistant shows an error message.

Each command takes a few seconds: Home Assistant connects to the grill, sends the command and disconnects. The grill's own display and the integration's sensors show the result shortly after.

**Close the Ninja app on your phone** while controlling the grill from Home Assistant. The app can hold the grill's Bluetooth connection, and then commands from Home Assistant time out.

## Action: `ninja_woodfire.start_cook`

Starts a cook in one step, for use in automations and scripts. The values given also become the current settings of the control entities. Probe targets set beforehand with Probe 1/2 Preset or Target are sent along for probes that are plugged in.

| Field | Required | Description |
|-------|----------|-------------|
| `mode` | yes | `grill`, `smoke`, `bake`, `roast`, `dehydrate` or `reheat` |
| `temperature` | yes | Target temperature in °C, within the range of the mode. For Grill: 204 (LO), 235 (MED) or 265 (HI). |
| `duration` | yes | Cook time in minutes, within the range of the mode |
| `woodfire` | no | `true` or `false`. Default: off, except Smoke (always on). |
| `device_id` | no | The grill to start. Only needed when more than one grill is set up. |

Like the Start Cook button, the action is refused while the grill is already cooking, and values outside the limits of the mode are refused with an error message.

```yaml
action: ninja_woodfire.start_cook
data:
  mode: smoke
  temperature: 120
  duration: 240
```

## Dashboard card

![The dashboard card: idle, cooking to a probe target with two extra sensors, and preheating in a dark theme](docs/images/dashboard-card.png)

The integration comes with a dashboard card for the grill. It is installed with the integration; there is nothing extra to download or add under resources.

The card is light or dark, following your Home Assistant theme. Cook modes and the grill level are buttons; temperature, time and probe target can be typed or changed with − and +. A ring shows the preheat progress, the time left or the probe temperature against its target. It shows only what applies right now: the cook settings and **Start Cook** while the grill is idle, the temperature, time remaining and **Stop Cook** during a cook, preheat progress while igniting or preheating, and the probe rows only while a probe is plugged in. Cook Time is hidden when a probe target is set, because the grill then cooks to the probe instead of a timer. When the grill is off it shows only **Power On**; when it is out of range, only a message (and your extra sensors, if you added any). A change during a cook shows right away, with "Sending to the grill…" until the grill has taken it over. Tap the logo or the name to open the grill's device page.

For a link from the device page back to the card, handy in the Companion app, pick the page with the card under **Settings → Devices & Services → Ninja Woodfire → Configure → Dashboard with the card**. Pages with the card are on top of the list. The device page then has a **Visit** link.

To add it: open a dashboard, select **Edit dashboard → Add card**, search for **Ninja Woodfire** and add it. Or add it in YAML:

```yaml
type: custom:ninja-woodfire-card
```

| Option | Default | Description |
|---|---|---|
| `device_id` | the first grill | The grill to show, if you have more than one. |
| `title` | the grill's name | Title above the card. |
| `hide_probe_presets` | `false` | `true` leaves the food and doneness presets out of the list of probe 1 and 2: only `Off` and `Manual` remain. |
| `sensors` | none | List of extra sensors to show, see below. |
| `sensors_show` | `with_value` | `with_value` shows an extra sensor only while it has a value, `always` shows it all the time. |

The options can also be set in the card's settings in the dashboard editor.

### Extra sensors

The card can show other sensors too, for example the probes of a separate thermometer:

```yaml
type: custom:ninja-woodfire-card
sensors:
  - sensor.my_thermometer_probe_1
  - sensor.my_thermometer_probe_2
```

They are shown below the grill's own probes, also when the grill is off. They are for reading only: they do not control the grill and send no notification. Select the pencil next to a sensor to give it a name ("Brisket") and a target for this cook, then **Done**; a bar then shows how far it is, and turns orange when the target is reached. This changes nothing in the sensor itself. The name and target are the same on all devices where you are logged in as the same user, and are forgotten 24 hours after the last change or with **Clear name and target**.

Using only one probe of a thermometer that always reports four? Select the pencil and then **Hide for now**. The card then shows a line such as "3 sensors hidden"; select it to bring them back. A hidden sensor also comes back by itself after 24 hours.

### A dashboard with only the card

To open the card on its own, for example from a notification (see "Open on tap" under [Notifications](#notifications)), give it a dashboard of its own:

1. Go to **Settings → Dashboards → Add dashboard → New dashboard from scratch**.
2. Give it a name, for example `Grill`. Turn off **Show in sidebar** if you do not want it in the sidebar; it still works from a notification.
3. Open the dashboard and select **Edit dashboard**. Open the view's settings (the pencil next to the view), keep **View type** on **Sections** and set the maximum number of sections wide to 1. The card is then shown on its own, not wider than about a phone screen. (A **Panel** view also works, but there the card's settings may not be available in the editor.)
4. Select **Add card**, search for **Ninja Woodfire** and add it. Save.

The dashboard's path is in the browser's address bar, for example `/dashboard-grill/0` (`0` is the first view; if you give the view a URL of its own, use that instead).

If the card does not show up right after installing or updating, reload the browser page (on the Companion app: **Settings → Companion app → Debugging → Reset frontend cache**).

## Notifications

A ready-made automation blueprint covers all grill notifications in one go: it sends them to one or more phones (Home Assistant Companion app), with their own icon and colour on Android and as time-sensitive notifications on iOS. Click the button to import it into your Home Assistant:

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FPlukZelf%2Fha-ninja-woodfire%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fninja_woodfire%2Fgrill_notifications.yaml)

After importing, create an automation from the blueprint and pick your grill and your phone or phones; the blueprint finds the right sensors itself. Then tick the notifications you want (all are on by default):

| Notification | Sent when |
|---|---|
| 🟢 Grill online | the grill comes online after being offline for at least a minute; tap it (or "Open grill") to go straight to the grill in Home Assistant. Not sent when Home Assistant restarts. Removed when the grill goes offline |
| 🔥 Preheat ready / add food | the grill is at temperature and shows "add food"; the notification disappears when you open the lid |
| 🔄 Turn food | the grill shows "flip" (halfway through the cook); removed when you open the lid or the cook ends |
| 🍽️ Food ready | a probe reaches its target (a manual target or a food/doneness preset), or the grill shows "done" at the end of the cook; works for timed and probe cooks without changing anything (a probe cook gives one notification, not two); the notification disappears when you open the lid |

Tapping any of the notifications opens the grill's device page. Under **Open on tap** you can enter another page instead, for example a dashboard with only the grill card (see [A dashboard with only the card](#a-dashboard-with-only-the-card)); leave it empty for the device page. The automation is listed under **Related** on the device page. Each notification has its own collapsed section with its title and message (for example to translate them into your own language). The titles show the name of the grill, handy with more than one; write `{{ grill_name }}` where you want it in your own text.

Stopping a cook yourself does not send a "food ready" notification. When the grill drops out of range and comes back, a notification it already sent for the current phase ("add food", "flip" or "done") is not repeated.

## Limitations

- The Grill Temperature sensor follows the cooking temperature in the Grill mode, but in some other modes (for example Roast) it stays well below the target even when the grill reports it is at temperature. What exactly it measures is still being investigated.
- For a food and doneness preset the target temperature comes from the grill's preset table (Beef, Chicken, Pork, Fish, Lamb; European temperatures). For a preset that is not in that table, Probe Preset shows no option and Probe Target no valid temperature.
- The grill cannot be switched off from Home Assistant; there is no command for it. It can be switched on (Power On) as long as it is plugged in.
- The grill does not report whether there are pellets left or whether there is still smoke. Woodfire stays on for the whole cook, also when the smoke box is empty.
- Error codes have not been found in the grill's broadcast yet.

## Development

See [ARCHITECTURE.md](ARCHITECTURE.md) for how the pieces fit together. Layout of the integration in `custom_components/ninja_woodfire/`:

```
__init__.py           Setup, teardown and the start_cook action
config_flow.py        Setup screens and options (name, dashboard link)
dashboards.py         Dashboard pages to pick from in the options
coordinator.py        Tracks the grill's broadcasts and state
bluetooth.py          Bluetooth advertisement listener
crypto.py, advert*.py Decoding of the grill's broadcasts
control.py            Cook plan and Bluetooth commands
gatt_crypto.py        Command message encoding
entity.py             Shared base of the control entities
protocol.py           Shared state types
sensor.py, binary_sensor.py, number.py, select.py, switch.py, button.py
                      Entities
diagnostics.py        Home Assistant diagnostics
frontend.py, frontend/
                      Dashboard card
```

Run the tests with:

```bash
pytest tests/ -v
node --test tests/card.test.js   # the dashboard card
```

## Contributing

Help is especially welcome with testing on other Ninja Woodfire models. See [CONTRIBUTING.md](CONTRIBUTING.md) first, and [TESTING.md](TESTING.md) for how to test a release on a real grill. Tests run automatically on GitHub for every change. Changes are tracked in [CHANGELOG.md](CHANGELOG.md); open items are in [ROADMAP.md](ROADMAP.md).

## Disclaimer

Unofficial and independent, not affiliated with or endorsed by SharkNinja. "Ninja" and "Woodfire" are trademarks of SharkNinja Operating LLC.

## License

MIT, see [LICENSE](LICENSE).
