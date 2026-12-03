"""Switch platform for Dyson Purifier & Humidifier."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DysonConfigEntry
from .coordinator import DysonDataUpdateCoordinator
from .entity import DysonEntity
from .mqtt_protocol import DysonState


@dataclass(frozen=True, kw_only=True)
class DysonSwitchEntityDescription(SwitchEntityDescription):
    """Describe a Dyson switch entity."""

    value_fn: Callable[[DysonState], bool]
    set_fn: Callable[[DysonDataUpdateCoordinator, bool], Awaitable[None]]


SWITCH_DESCRIPTIONS: tuple[DysonSwitchEntityDescription, ...] = (
    DysonSwitchEntityDescription(
        key="auto_mode",
        translation_key="auto_mode",
        value_fn=lambda state: state.auto_mode,
        set_fn=lambda coord, on: coord.async_set_auto_mode(on),
    ),
    DysonSwitchEntityDescription(
        key="night_mode",
        translation_key="night_mode",
        value_fn=lambda state: state.night_mode,
        set_fn=lambda coord, on: coord.async_set_night_mode(on),
    ),
    DysonSwitchEntityDescription(
        key="continuous_monitoring",
        translation_key="continuous_monitoring",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda state: state.continuous_monitoring,
        set_fn=lambda coord, on: coord.async_set_continuous_monitoring(on),
    ),
    DysonSwitchEntityDescription(
        key="front_airflow",
        translation_key="front_airflow",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda state: state.airflow_direction == "front",
        set_fn=lambda coord, on: coord.async_set_airflow_direction(
            "front" if on else "diffused"
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DysonConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dyson switch entities."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        DysonSwitchEntity(coordinator, desc) for desc in SWITCH_DESCRIPTIONS
    )


class DysonSwitchEntity(DysonEntity, SwitchEntity):
    """Switch entity for Dyson purifier settings."""

    entity_description: DysonSwitchEntityDescription

    def __init__(
        self,
        coordinator: DysonDataUpdateCoordinator,
        description: DysonSwitchEntityDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return switch state."""
        return self.entity_description.value_fn(self.dyson_state)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        await self.entity_description.set_fn(self.coordinator, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        await self.entity_description.set_fn(self.coordinator, False)
