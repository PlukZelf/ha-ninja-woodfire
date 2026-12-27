"""Start, stop and power-on buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .entity import NinjaControlEntity


# The grill takes one command at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            NinjaStartButton(coordinator),
            NinjaStopButton(coordinator),
            NinjaSkipPreheatButton(coordinator),
            NinjaPowerOnButton(coordinator),
        ]
    )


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


class NinjaPowerOnButton(NinjaControlEntity, ButtonEntity):
    """Switch the grill on when it is off (plugged in, display dark)."""

    _attr_name = "Power On"
    _attr_icon = "mdi:power"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "power_on")

    async def async_press(self) -> None:
        await self.control.async_power_on()


class NinjaSkipPreheatButton(NinjaControlEntity, ButtonEntity):
    """End the preheat now; only available while the grill is preheating."""

    _attr_name = "Skip Preheat"
    _attr_icon = "mdi:skip-next"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "skip_preheat")

    @property
    def available(self) -> bool:
        return super().available and self.control.is_preheating

    async def async_press(self) -> None:
        await self.control.async_skip_preheat()
