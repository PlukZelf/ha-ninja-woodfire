"""Start and stop buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .entity import NinjaControlEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([NinjaStartButton(coordinator), NinjaStopButton(coordinator)])


class NinjaStartButton(NinjaControlEntity, ButtonEntity):
    """Start a cook with the planned mode, temperature, time and woodfire."""

    _attr_name = "Start Cook"
    _attr_icon = "mdi:play"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "start_cook")

    async def async_press(self) -> None:
        await self.control.async_start_cook()


class NinjaStopButton(NinjaControlEntity, ButtonEntity):
    _attr_name = "Stop Cook"
    _attr_icon = "mdi:stop"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "stop_cook")

    async def async_press(self) -> None:
        await self.control.async_stop_cook()
