"""Sensor entities for Ninja Woodfire."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import NinjaWoodfireConfigEntry
from .const import DOMAIN
from .coordinator import NinjaWoodfireCoordinator
from .protocol import NinjaState



STATE_OPTIONS = ["Off", "Idle", "Igniting", "Preheating", "Add food", "Cooking", "Done"]

@dataclass(frozen=True, kw_only=True)
class NinjaSensorDescription(SensorEntityDescription):
    value_fn: Callable[[NinjaState], float | int | str | None]
    attrs_fn: Callable[[NinjaState], dict[str, Any]] | None = None


SENSOR_DESCRIPTIONS: tuple[NinjaSensorDescription, ...] = (
    NinjaSensorDescription(
        key="state",
        name="State",
        device_class=SensorDeviceClass.ENUM,
        options=STATE_OPTIONS,
        value_fn=lambda s: s.state if s.state in STATE_OPTIONS else None,
        icon="mdi:grill",
    ),
    NinjaSensorDescription(
        key="preheat_progress",
        name="Preheat Progress",
        # Igniting the woodfire and preheating: the 8 dots on the display.
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:progress-clock",
        value_fn=lambda s: s.progress,
    ),
    NinjaSensorDescription(
        key="oven_current_temp",
        name="Grill Temperature",
        # The grill reports its measured temperature in °F (its targets are °C);
        # Home Assistant converts it to the user's unit.
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.oven_current_temp_c or None,
    ),
    NinjaSensorDescription(
        key="time_left",
        name="Time Remaining",
        # Bare duration-in-seconds (no state_class/precision) so the
        # frontend renders H:MM:SS instead of a raw number.
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        value_fn=lambda s: s.oven_time_left_s if s.cook_mode_index else None,
    ),
    NinjaSensorDescription(
        key="probe1_temp",
        name="Probe 1 Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.probe1.current_temp_c if s.probe1.plugged_in else None,
    ),
    NinjaSensorDescription(
        key="probe1_target",
        name="Probe 1 Target",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        value_fn=lambda s: s.probe1.desired_temp_c if s.probe1.active else None,
        attrs_fn=lambda s: {"preset": s.probe1.preset if s.probe1.active else None},
    ),
    NinjaSensorDescription(
        key="probe2_temp",
        name="Probe 2 Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.probe2.current_temp_c if s.probe2.plugged_in else None,
    ),
    NinjaSensorDescription(
        key="probe2_target",
        name="Probe 2 Target",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        value_fn=lambda s: s.probe2.desired_temp_c if s.probe2.active else None,
        attrs_fn=lambda s: {"preset": s.probe2.preset if s.probe2.active else None},
    ),
)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: NinjaWoodfireCoordinator = entry.runtime_data
    async_add_entities(
        NinjaWoodfireSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class NinjaWoodfireSensor(CoordinatorEntity[NinjaWoodfireCoordinator], SensorEntity):
    entity_description: NinjaSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: NinjaWoodfireCoordinator,
        description: NinjaSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.address}_{description.key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.address)},
            "name": coordinator.device_name,
            "manufacturer": "Ninja",
            "model": "Woodfire Pro",
        }

    @property
    def native_value(self) -> float | int | str | None:
        if self.entity_description.key == "state" and not self.coordinator.is_recently_seen:
            return "Off"
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        if fn is None or self.coordinator.data is None:
            return None
        return fn(self.coordinator.data)
