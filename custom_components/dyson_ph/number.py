"""Number platform for Dyson Purifier & Humidifier."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DysonConfigEntry
from .coordinator import DysonDataUpdateCoordinator
from .entity import DysonEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DysonConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dyson number entities."""
    async_add_entities([DysonSleepTimerNumber(entry.runtime_data.coordinator)])


class DysonSleepTimerNumber(DysonEntity, NumberEntity):
    """Sleep timer control in minutes (0 = off)."""

    _attr_translation_key = "sleep_timer"
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 0
    _attr_native_max_value = 540
    _attr_native_step = 15
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: DysonDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "sleep_timer")

    @property
    def native_value(self) -> float:
        """Return remaining sleep timer minutes (0 when disabled)."""
        return float(self.dyson_state.sleep_timer_minutes or 0)

    async def async_set_native_value(self, value: float) -> None:
        """Set sleep timer duration in minutes."""
        await self.coordinator.async_set_sleep_timer(int(round(value)))
