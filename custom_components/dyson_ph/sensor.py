"""Sensor platform for Dyson Purifier & Humidifier."""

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
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfDensity,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DysonConfigEntry
from .coordinator import DysonDataUpdateCoordinator
from .entity import DysonEntity
from .mqtt_protocol import DysonState


@dataclass(frozen=True, kw_only=True)
class DysonSensorEntityDescription(SensorEntityDescription):
    """Describe a Dyson sensor entity."""

    value_fn: Callable[[DysonState], Any]
    exists_fn: Callable[[DysonState], bool] = lambda _state: True


SENSOR_DESCRIPTIONS: tuple[DysonSensorEntityDescription, ...] = (
    DysonSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda state: state.temperature_c,
    ),
    DysonSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda state: state.humidity_pct,
    ),
    DysonSensorEntityDescription(
        key="pm25",
        translation_key="pm25",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda state: state.pm25_ug_m3,
    ),
    DysonSensorEntityDescription(
        key="pm10",
        translation_key="pm10",
        device_class=SensorDeviceClass.PM10,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda state: state.pm10_ug_m3,
    ),
    DysonSensorEntityDescription(
        key="voc_index",
        translation_key="voc_index",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda state: state.voc_index,
    ),
    DysonSensorEntityDescription(
        key="no2_index",
        translation_key="no2_index",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda state: state.no2_index,
    ),
    DysonSensorEntityDescription(
        key="formaldehyde",
        translation_key="formaldehyde",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDensity.MILLIGRAMS_PER_CUBIC_METER,
        suggested_display_precision=3,
        value_fn=lambda state: state.formaldehyde_mg_m3,
        exists_fn=lambda state: state.formaldehyde_mg_m3 is not None or "hcho" in state.sensor_statuses,
    ),
    DysonSensorEntityDescription(
        key="air_quality",
        translation_key="air_quality",
        device_class=SensorDeviceClass.ENUM,
        options=["good", "fair", "poor", "very_poor", "unknown"],
        value_fn=lambda state: state.air_quality_level,
    ),
    DysonSensorEntityDescription(
        key="hepa_filter_life",
        translation_key="hepa_filter_life",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.hepa_filter_life_pct,
        exists_fn=lambda state: state.hepa_filter_life_pct is not None,
    ),
    DysonSensorEntityDescription(
        key="carbon_filter_life",
        translation_key="carbon_filter_life",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.carbon_filter_life_pct,
        exists_fn=lambda state: state.carbon_filter_life_pct is not None,
    ),
    DysonSensorEntityDescription(
        key="auto_target_humidity",
        translation_key="auto_target_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.auto_target_humidity,
        exists_fn=lambda state: state.auto_target_humidity is not None,
    ),
    DysonSensorEntityDescription(
        key="next_deep_clean",
        translation_key="next_deep_clean",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.HOURS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.clean_time_until_next_h,
        exists_fn=lambda state: state.clean_time_until_next_h is not None,
    ),
    DysonSensorEntityDescription(
        key="deep_clean_remaining",
        translation_key="deep_clean_remaining",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.clean_time_remaining_min,
        exists_fn=lambda state: state.clean_time_remaining_min is not None,
    ),
    DysonSensorEntityDescription(
        key="sleep_timer_remaining",
        translation_key="sleep_timer_remaining",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.sleep_timer_minutes or 0,
    ),
    DysonSensorEntityDescription(
        key="error_code",
        translation_key="error_code",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.error_code,
    ),
    DysonSensorEntityDescription(
        key="warning_code",
        translation_key="warning_code",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.warning_code,
    ),
    DysonSensorEntityDescription(
        key="wifi_rssi",
        translation_key="wifi_rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda state: state.rssi,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DysonConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dyson sensor entities."""
    coordinator = entry.runtime_data.coordinator
    state = coordinator.data
    async_add_entities(
        DysonSensorEntity(coordinator, desc)
        for desc in SENSOR_DESCRIPTIONS
        if desc.exists_fn(state)
    )


class DysonSensorEntity(DysonEntity, SensorEntity):
    """Sensor entity for Dyson environmental and diagnostic metrics."""

    entity_description: DysonSensorEntityDescription

    def __init__(
        self,
        coordinator: DysonDataUpdateCoordinator,
        description: DysonSensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Return sensor value."""
        return self.entity_description.value_fn(self.dyson_state)
