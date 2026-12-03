"""Humidifier platform for Dyson Purifier Humidify+Cool."""

from __future__ import annotations

from typing import Any

from homeassistant.components.humidifier import (
    MODE_AUTO,
    MODE_NORMAL,
    HumidifierAction,
    HumidifierDeviceClass,
    HumidifierEntity,
    HumidifierEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DysonConfigEntry
from .const import HUMIDIFIER_MAX_HUMIDITY, HUMIDIFIER_MIN_HUMIDITY
from .coordinator import DysonDataUpdateCoordinator
from .entity import DysonEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DysonConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dyson humidifier entity."""
    async_add_entities([DysonHumidifierEntity(entry.runtime_data.coordinator)])


class DysonHumidifierEntity(DysonEntity, HumidifierEntity):
    """Dyson PH humidifier entity."""

    _attr_translation_key = "humidifier"
    _attr_device_class = HumidifierDeviceClass.HUMIDIFIER
    _attr_available_modes = [MODE_NORMAL, MODE_AUTO]
    _attr_min_humidity = HUMIDIFIER_MIN_HUMIDITY
    _attr_max_humidity = HUMIDIFIER_MAX_HUMIDITY
    _attr_supported_features = HumidifierEntityFeature.MODES

    def __init__(self, coordinator: DysonDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "humidifier")

    @property
    def is_on(self) -> bool:
        """Return True when humidification is enabled."""
        return self.dyson_state.humidification_enabled

    @property
    def current_humidity(self) -> float | None:
        """Return current ambient relative humidity."""
        return self.dyson_state.humidity_pct

    @property
    def target_humidity(self) -> float | None:
        """Return target humidity (auto target when auto mode is active)."""
        state = self.dyson_state
        if state.humidification_auto:
            return state.auto_target_humidity or state.target_humidity
        return state.target_humidity

    @property
    def mode(self) -> str:
        """Return current humidification mode."""
        return MODE_AUTO if self.dyson_state.humidification_auto else MODE_NORMAL

    @property
    def action(self) -> HumidifierAction:
        """Return current humidifier action."""
        state = self.dyson_state
        if not state.humidification_enabled or not state.power_on:
            return HumidifierAction.OFF
        if state.is_humidifying:
            return HumidifierAction.HUMIDIFYING
        return HumidifierAction.IDLE

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on humidification."""
        await self.coordinator.async_set_humidification(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off humidification."""
        await self.coordinator.async_set_humidification(False)

    async def async_set_humidity(self, humidity: int) -> None:
        """Set manual target humidity percentage."""
        await self.coordinator.async_set_target_humidity(humidity)

    async def async_set_mode(self, mode: str) -> None:
        """Set humidification mode ('auto' or 'normal')."""
        if mode == MODE_AUTO:
            await self.coordinator.async_set_humidification_auto(True)
        elif mode == MODE_NORMAL:
            await self.coordinator.async_set_humidification_auto(False)
        else:
            raise ValueError(f"Invalid humidifier mode: {mode}")
