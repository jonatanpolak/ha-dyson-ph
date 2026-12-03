"""Select platform for Dyson Purifier & Humidifier."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DysonConfigEntry
from .coordinator import DysonDataUpdateCoordinator
from .entity import DysonEntity
from .mqtt_protocol import DysonState


@dataclass(frozen=True, kw_only=True)
class DysonSelectEntityDescription(SelectEntityDescription):
    """Describe a Dyson select entity."""

    value_fn: Callable[[DysonState], str | None]
    select_fn: Callable[[DysonDataUpdateCoordinator, str], Awaitable[None]]


SELECT_DESCRIPTIONS: tuple[DysonSelectEntityDescription, ...] = (
    DysonSelectEntityDescription(
        key="oscillation_mode",
        translation_key="oscillation_mode",
        options=["off", "angle_45", "angle_90", "breeze", "custom"],
        value_fn=lambda state: state.oscillation_mode if state.oscillation_on else "off",
        select_fn=lambda coord, option: coord.async_set_oscillation(
            option != "off", mode=option
        ),
    ),
    DysonSelectEntityDescription(
        key="airflow_direction",
        translation_key="airflow_direction",
        options=["front", "diffused"],
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda state: state.airflow_direction,
        select_fn=lambda coord, option: coord.async_set_airflow_direction(option),
    ),
    DysonSelectEntityDescription(
        key="water_hardness",
        translation_key="water_hardness",
        options=["soft", "medium", "hard"],
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda state: state.water_hardness,
        select_fn=lambda coord, option: coord.async_set_water_hardness(option),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DysonConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dyson select entities."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        DysonSelectEntity(coordinator, desc) for desc in SELECT_DESCRIPTIONS
    )


class DysonSelectEntity(DysonEntity, SelectEntity):
    """Select entity for Dyson configuration/modes."""

    entity_description: DysonSelectEntityDescription

    def __init__(
        self,
        coordinator: DysonDataUpdateCoordinator,
        description: DysonSelectEntityDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def current_option(self) -> str | None:
        """Return currently selected option."""
        val = self.entity_description.value_fn(self.dyson_state)
        if val in self.options:
            return val
        return None

    async def async_select_option(self, option: str) -> None:
        """Apply selected option on device."""
        await self.entity_description.select_fn(self.coordinator, option)
