"""Cook mode select.

While the grill cooks it shows and changes the running mode. While it is idle
it shows and changes the mode of the cook plan used by "Start cook".
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .const import COOK_MODES, GRILL_LEVELS, GRILL_MODE, MODE_LIMITS
from .entity import NinjaControlEntity

_MODE_BY_NAME = {COOK_MODES[number]: number for number in MODE_LIMITS}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(
        [NinjaCookModeSelect(entry.runtime_data), NinjaGrillLevelSelect(entry.runtime_data)]
    )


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
