# Roadmap

Open items. For what the integration does today, see [README.md](README.md).

## Control

- [ ] Skip preheat: the cook command has a skip-preheat byte (known position, not yet tested). Test it live and offer it as a Start Cook option.

## Monitoring

- [ ] Find out what the Grill Temperature field measures: it follows the cooking temperature in Grill mode, but stays well below the target in Roast.
- [ ] Find out whether the grill reports error codes anywhere Home Assistant can read it.
- [ ] Display messages 2, 3 and 5 (header field h17) have not been seen yet.

## Devices

- [ ] Test with other Ninja Woodfire models and document which ones work, including Air Crisp and Broil on models that have them.

## Done

- [x] Control over Bluetooth: cook mode, temperature, time, woodfire, start, stop and Power On, from Home Assistant.
- [x] All six cook modes with the limits of the grill's panel.
- [x] Probe targets on both probes (manual and food/doneness presets), also during a cook.
- [x] Grill Level and cook mode change during a running cook.
- [x] Phases: igniting, preheating with progress, add food, turn food, done, off.
- [x] Notifications blueprint (online, add food, turn food, food ready).
- [x] Dashboard card.
