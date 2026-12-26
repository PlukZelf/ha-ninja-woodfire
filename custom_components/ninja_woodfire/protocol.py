"""State types for the Ninja Woodfire integration.

`advert.build_state_from_halves` fills a `NinjaState` from the grill's
Bluetooth broadcast; the coordinator and entities read it.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ProbeState:
    plugged_in: bool = False
    active: bool = False            # a target is set
    # Target in °C: the manual target, or the temperature of the chosen
    # food/doneness preset. None for an unknown preset.
    desired_temp_c: int | None = None
    # The chosen preset, e.g. "Beef Medium (53 °C)"; None for a manual target.
    preset: str | None = None
    # Indices of the preset (food 1-5, doneness position from 0); 0/0 if manual.
    preset_food: int = 0
    preset_doneness: int = 0
    current_temp_c: int = 0
    # Probe status (block field 4): 5 resting, 6 done; rest_s counts the rest.
    status: int = 0
    rest_s: int = 0


@dataclass
class NinjaState:
    """Grill state decoded from one broadcast."""

    # Decoded plaintext and raw encrypted halves, for diagnostics.
    raw_indicate: bytes = field(default=b"", repr=False)
    raw_notify: bytes = field(default=b"", repr=False)

    connected: bool = False

    # One of the State sensor's options (sensor.STATE_OPTIONS).
    state: str = "Unknown"
    lid_open: bool = False
    woodfire: bool = False
    # Igniting / preheating progress in %, None outside those phases.
    progress: int | None = None

    cook_mode: str = "NotSet"
    # The grill's own mode number (0 = no cook); the control path reuses it.
    cook_mode_index: int = 0

    oven_current_temp_c: int = 0    # reported in °F by the grill, see sensor.py
    oven_desired_temp_c: int = 0
    # Cooking to a probe target instead of a timer. The time fields below then
    # hold no cook time (time_set is a progress in %).
    probe_cook: bool = False
    oven_time_set_s: int = 0
    oven_time_left_s: int = 0

    probe1: ProbeState = field(default_factory=ProbeState)
    probe2: ProbeState = field(default_factory=ProbeState)
    probe_temp_c: int | None = None
