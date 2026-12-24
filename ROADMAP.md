# Roadmap

Open items. For what the integration does today, see [README.md](README.md).

## Control

- [ ] Skip preheat: the grill's cook command has a skip-preheat option. Test it live and offer it as a Skip Preheat button and/or a Start Cook option.
- [ ] Live-test Start Cook, mode change, Grill Level and Stop Cook from Home Assistant.
- [ ] Set probe targets and doneness from Home Assistant.
- [ ] Keep the next-cook settings (mode, temperature, time, woodfire) across Home Assistant restarts.

## Monitoring

- [ ] Find the "turn food" message: the grill shows it on the display and beeps. It is probably one of the display message codes not seen yet (2–5). Then the turn-food notification can use it instead of the timer.
- [ ] Find out what the Grill Temperature field measures: it follows the cooking temperature in Grill mode, but stays well below the target in Roast.
- [ ] Show the target temperature of a food/doneness probe preset (the grill sends the preset, not the temperature). The preset table is known (e.g. Beef Rare 1 = 42 °C, Chicken = 74 °C); still to confirm live which broadcast fields hold the food and the doneness: pick a few presets (Chicken, Beef Medium 5, Pork Well) and compare.
- [ ] Find out whether the grill reports error codes anywhere Home Assistant can read it.

## Devices

- [ ] Test with other Ninja Woodfire models and document which ones work, including Air Crisp and Broil on models that have them.
