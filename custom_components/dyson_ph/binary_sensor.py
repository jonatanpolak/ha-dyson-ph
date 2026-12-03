"""Binary sensor platform for Dyson Purifier & Humidifier."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DysonConfigEntry
from .coordinator import DysonDataUpdateCoordinator
from .entity import DysonEntity
from .mqtt_protocol import DysonState


@dataclass(frozen=True, kw_only=True)
class DysonBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describe a Dyson binary sensor entity."""

    is_on_fn: Callable[[DysonState], bool]


BINARY_SENSOR_DESCRIPTIONS: tuple[DysonBinarySensorEntityDescription, ...] = (
    DysonBinarySensorEntityDescription(
        key="fan_running",
        translation_key="fan_running",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda state: state.fan_running,
    ),
    DysonBinarySensorEntityDescription(
        key="humidifying",
        translation_key="humidifying",
        device_class=BinarySensorDeviceClass.MOISTURE,
        is_on_fn=lambda state: state.is_humidifying,
    ),
    DysonBinarySensorEntityDescription(
        key="deep_cleaning",
        translation_key="deep_cleaning",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda state: state.is_deep_cleaning,
    ),
    DysonBinarySensorEntityDescription(
        key="error_active",
        translation_key="error_active",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda state: state.has_error,
    ),
    DysonBinarySensorEntityDescription(
        key="warning_active",
        translation_key="warning_active",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda state: state.has_warning,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DysonConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dyson binary sensor entities."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        DysonBinarySensorEntity(coordinator, desc)
        for desc in BINARY_SENSOR_DESCRIPTIONS
    )


class DysonBinarySensorEntity(DysonEntity, BinarySensorEntity):
    """Binary sensor entity for Dyson operating and fault states."""

    entity_description: DysonBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: DysonDataUpdateCoordinator,
        description: DysonBinarySensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return True if condition is active."""
        return self.entity_description.is_on_fn(self.dyson_state)
