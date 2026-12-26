# Roadmap

Open items. For what the integration does today, see [README.md](README.md).

## Monitoring

- [ ] Find out what the Grill Temperature field measures: it follows the cooking temperature in Grill mode, but stays well below the target in Roast.
- [ ] Find out whether the grill reports error codes anywhere Home Assistant can read it. None seen yet ("lid or grill" is a warning, not an error code; header[2] was 10 then, which may also show up with real errors).
- [ ] Display message 5 (header field h17) has not been seen yet (3, about "close lid", was found 26-12-2026; 2 "lid or grill", 15 and 13, "add food" and "done" in a probe cook, were found 24-12-2026); 8 was seen once, about 2 seconds before the grill went idle after a stopped probe cook (possibly "End"). The app's phase labels include "infusion" and "resting", which may be among them.

## Control

- [ ] Re-ignite the woodfire during a cook, after refilling the pellets (on the grill: press the Woodfire button once). Needs a live test first. On the card with a warning to confirm that the smoke box has been refilled; in automations with an explicit "refilled" option.
- [ ] Skip the ignition: the app has "Skip Ignition", with the same command as Skip Preheat. Needs a live test.
- [ ] Check the manual probe target range on the grill's panel (turn the value all the way down and up). Home Assistant now allows 40–99 °C, which was never checked against the grill; a target of 8 °C sent over Bluetooth was accepted.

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
- [x] Skip Preheat (during preheat).
