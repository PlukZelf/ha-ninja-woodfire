# Roadmap

Open items. For what the integration does today, see [README.md](README.md).

## Control

- [ ] Skip preheat: the grill's cook command has a skip-preheat option. Test it live and offer it as a Skip Preheat button and/or a Start Cook option.
- [ ] Confirm the Target Temperature values for Grill MED and HI, and offer LO/MED/HI in Grill mode.
- [ ] Find the temperature and time limits of every cook mode, and limit the controls to them.
- [ ] Live-test Start Cook, mode change and Stop Cook from Home Assistant.
- [ ] Set probe targets and doneness from Home Assistant.
- [ ] Keep the next-cook settings (mode, temperature, time, woodfire) across Home Assistant restarts.

## Monitoring

- [ ] Find the "turn food" signal: the grill shows it on the display and beeps. Then the turn-food notification can use it instead of the timer.
- [ ] Find the probe 2 temperature in the grill's broadcast (test with probe 2 plugged in, and compare with the grill display).
- [ ] Confirm the unit of the probe temperatures (the grill temperature turned out to be °F).
- [ ] Find the woodfire setting in the grill's broadcast (needs a cook started with woodfire on).
- [ ] Find out whether the grill reports error codes anywhere Home Assistant can read it.

## Devices

- [ ] Test with other Ninja Woodfire models and document which ones work.
