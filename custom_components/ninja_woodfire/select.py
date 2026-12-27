"""Cook mode select.

While the grill cooks it shows and changes the running mode. While it is idle
it shows and changes the mode of the cook plan used by "Start cook".
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .const import (
    COOK_MODES,
    GRILL_LEVELS,
    GRILL_MODE,
    MODE_LIMITS,
    PROBE_MANUAL,
    PROBE_OFF,
    PROBE_TARGET_DEFAULT,
    probe_preset_name,
    probe_preset_options,
)
from .entity import NinjaControlEntity
from .gatt_crypto import NO_PROBE, ProbeCommand

# The grill takes one command at a time.
PARALLEL_UPDATES = 1

_MODE_BY_NAME = {COOK_MODES[number]: number for number in MODE_LIMITS}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([
        NinjaCookModeSelect(coordinator),
        NinjaGrillLevelSelect(coordinator),
        NinjaProbePresetSelect(coordinator, 1),
        NinjaProbePresetSelect(coordinator, 2),
    ])


class NinjaCookModeSelect(NinjaControlEntity, SelectEntity):
    _attr_name = "Cook Mode"
    _attr_icon = "mdi:food"
    _attr_options = list(_MODE_BY_NAME)

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "cook_mode_select")

    @property
    def current_option(self) -> str | None:
        if self.control.is_cooking:
            return COOK_MODES.get(self.coordinator.data.cook_mode_index)
        return COOK_MODES.get(self.control.plan.mode)

    async def async_select_option(self, option: str) -> None:
        await self.control.async_set_mode(_MODE_BY_NAME[option])


class NinjaGrillLevelSelect(NinjaControlEntity, SelectEntity):
    """LO / MED / HI for the Grill mode (it has no free temperature)."""

    _attr_name = "Grill Level"
    _attr_icon = "mdi:fire-circle"
    _attr_options = list(GRILL_LEVELS)

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "grill_level")

    @property
    def available(self) -> bool:
        return super().available and self.control.mode == GRILL_MODE

    @property
    def current_option(self) -> str | None:
        if self.control.is_cooking:
            temp = self.coordinator.data.oven_desired_temp_c
        else:
            temp = self.control.plan.temp_c
        return next((name for name, t in GRILL_LEVELS.items() if t == temp), None)

    async def async_select_option(self, option: str) -> None:
        await self.control.async_set_grill_level(option)


class NinjaProbePresetSelect(NinjaControlEntity, SelectEntity):
    """Off, a manual target, or a food/doneness preset for probe 1 or 2."""

    _attr_icon = "mdi:food-steak"

    def __init__(self, coordinator, index: int) -> None:
        super().__init__(coordinator, f"probe{index}_preset")
        self._index = index
        self._attr_name = f"Probe {index} Preset"

    @property
    def available(self) -> bool:
        state = self.coordinator.data
        return (
            super().available
            and state is not None
            and getattr(state, f"probe{self._index}").plugged_in
        )

    @property
    def _fahrenheit(self) -> bool:
        return self.hass.config.units.temperature_unit == UnitOfTemperature.FAHRENHEIT

    @property
    def options(self) -> list[str]:
        return [PROBE_OFF, PROBE_MANUAL, *probe_preset_options(self._fahrenheit)]

    @property
    def current_option(self) -> str | None:
        target = self.control.probe(self._index)
        if not target.configured:
            return PROBE_OFF
        if not target.preset:
            return PROBE_MANUAL
        return probe_preset_name(target.food, target.doneness, self._fahrenheit)

    async def async_select_option(self, option: str) -> None:
        if option == PROBE_OFF:
            target = NO_PROBE
        elif option == PROBE_MANUAL:
            current = self.control.probe(self._index)
            keep = current.target_c if current.configured and not current.preset else 0
            target = ProbeCommand(target_c=keep or PROBE_TARGET_DEFAULT)
        else:
            food, doneness = probe_preset_options(self._fahrenheit)[option]
            target = ProbeCommand(preset=True, food=food, doneness=doneness)
        await self.control.async_set_probe(self._index, target)
