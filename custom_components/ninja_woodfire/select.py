"""Cook mode select.

While the grill cooks it shows and changes the running mode. While it is idle
it shows and changes the mode of the cook plan used by "Start cook".
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .const import COOK_MODES
from .entity import NinjaControlEntity

_MODE_BY_NAME = {name: number for number, name in COOK_MODES.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([NinjaCookModeSelect(entry.runtime_data)])


class NinjaCookModeSelect(NinjaControlEntity, SelectEntity):
    _attr_name = "Cook Mode"
    _attr_icon = "mdi:food"
    _attr_options = list(COOK_MODES.values())

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "cook_mode_select")

    @property
    def current_option(self) -> str | None:
        if self.control.is_cooking:
            return COOK_MODES.get(self.coordinator.data.cook_mode_index)
        return COOK_MODES.get(self.control.plan.mode)

    async def async_select_option(self, option: str) -> None:
        await self.control.async_set_mode(_MODE_BY_NAME[option])
