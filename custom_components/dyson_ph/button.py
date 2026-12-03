"""Button platform for Dyson Purifier & Humidifier."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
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
    """Set up Dyson button entities."""
    async_add_entities([DysonResetFilterButton(entry.runtime_data.coordinator)])


class DysonResetFilterButton(DysonEntity, ButtonEntity):
    """Button to reset HEPA filter life counter."""

    _attr_translation_key = "reset_filter"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: DysonDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "reset_filter")

    async def async_press(self) -> None:
        """Reset filter life counter on the purifier."""
        await self.coordinator.async_reset_filter()
