"""Binary sensor entities for Ninja Woodfire."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .coordinator import NinjaWoodfireCoordinator
from .entity import NinjaEntity
from .protocol import NinjaState


# Read only; the coordinator receives the data.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class NinjaBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[NinjaState], bool | None]


BINARY_SENSOR_DESCRIPTIONS: tuple[NinjaBinarySensorDescription, ...] = (
    NinjaBinarySensorDescription(
        key="connected",
        name="Connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        value_fn=lambda s: s.connected,
    ),
    NinjaBinarySensorDescription(
        key="lid_open",
        name="Lid",
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=lambda s: s.lid_open,
    ),
    NinjaBinarySensorDescription(
        key="probe1_plugged",
        name="Probe 1 Connected",
        device_class=BinarySensorDeviceClass.PLUG,
        value_fn=lambda s: s.probe1.plugged_in,
    ),
    NinjaBinarySensorDescription(
        key="probe2_plugged",
        name="Probe 2 Connected",
        device_class=BinarySensorDeviceClass.PLUG,
        value_fn=lambda s: s.probe2.plugged_in,
    ),
)



async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: NinjaWoodfireCoordinator = entry.runtime_data
    async_add_entities(
        NinjaWoodfireBinarySensor(coordinator, description)
        for description in BINARY_SENSOR_DESCRIPTIONS
    )


class NinjaWoodfireBinarySensor(NinjaEntity, BinarySensorEntity):
    entity_description: NinjaBinarySensorDescription

    def __init__(
        self,
        coordinator: NinjaWoodfireCoordinator,
        description: NinjaBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        # The connectivity sensor must always be readable so it can report
        # "disconnected" — otherwise it would show "unavailable" the moment
        # the link drops, hiding the very state it exists to convey.
        if self.entity_description.key == "connected":
            return True
        return super().available

    @property
    def is_on(self) -> bool | None:
        if self.entity_description.key == "connected":
            return self.coordinator.is_connected
        return self.entity_description.value_fn(self.coordinator.data)
