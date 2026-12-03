"""Fan platform for Dyson Purifier & Humidifier."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import (
    DIRECTION_FORWARD,
    DIRECTION_REVERSE,
    FanEntity,
    FanEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.percentage import (
    percentage_to_ranged_value,
    ranged_value_to_percentage,
)

from . import DysonConfigEntry
from .const import FAN_PRESET_AUTO, FAN_PRESET_MANUAL, FAN_PRESET_MODES
from .coordinator import DysonDataUpdateCoordinator
from .entity import DysonEntity

SPEED_RANGE = (1, 10)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DysonConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dyson fan entity."""
    async_add_entities([DysonFanEntity(entry.runtime_data.coordinator)])


class DysonFanEntity(DysonEntity, FanEntity):
    """Main purifier fan entity."""

    _attr_translation_key = "purifier"
    _attr_name = None
    _attr_speed_count = 10
    _attr_preset_modes = FAN_PRESET_MODES
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.OSCILLATE
        | FanEntityFeature.DIRECTION
        | FanEntityFeature.PRESET_MODE
        | FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: DysonDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "fan")

    @property
    def is_on(self) -> bool:
        """Return True when device fan power is on."""
        return self.dyson_state.power_on

    @property
    def percentage(self) -> int | None:
        """Return current speed percentage."""
        state = self.dyson_state
        if not state.power_on:
            return 0
        if state.fan_speed_auto:
            return None
        return ranged_value_to_percentage(SPEED_RANGE, state.fan_speed)

    @property
    def preset_mode(self) -> str:
        """Return active fan preset mode ('auto' or 'manual')."""
        return FAN_PRESET_AUTO if self.dyson_state.auto_mode else FAN_PRESET_MANUAL

    @property
    def oscillating(self) -> bool:
        """Return True if oscillation is active."""
        return self.dyson_state.oscillation_on

    @property
    def current_direction(self) -> str:
        """Return airflow direction mapped to HA fan direction."""
        return (
            DIRECTION_FORWARD
            if self.dyson_state.airflow_direction == "front"
            else DIRECTION_REVERSE
        )

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Turn the fan on, optionally setting speed or preset."""
        if preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)
            return
        if percentage is not None:
            await self.async_set_percentage(percentage)
            return
        await self.coordinator.async_set_power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the fan off."""
        await self.coordinator.async_set_power(False)

    async def async_set_percentage(self, percentage: int) -> None:
        """Set fan speed percentage (1..10 steps)."""
        if percentage <= 0:
            await self.coordinator.async_set_power(False)
            return
        speed = int(round(percentage_to_ranged_value(SPEED_RANGE, percentage)))
        await self.coordinator.async_set_fan_speed(max(1, min(10, speed)))

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set preset mode ('auto' or 'manual')."""
        if preset_mode == FAN_PRESET_AUTO:
            await self.coordinator.async_set_auto_mode(True)
        elif preset_mode == FAN_PRESET_MANUAL:
            await self.coordinator.async_set_auto_mode(False)
        else:
            raise ValueError(f"Unsupported fan preset mode: {preset_mode}")

    async def async_oscillate(self, oscillating: bool) -> None:
        """Turn oscillation on or off."""
        await self.coordinator.async_set_oscillation(oscillating)

    async def async_set_direction(self, direction: str) -> None:
        """Set airflow direction ('forward'=front, 'reverse'=diffused)."""
        target = "front" if direction == DIRECTION_FORWARD else "diffused"
        await self.coordinator.async_set_airflow_direction(target)
