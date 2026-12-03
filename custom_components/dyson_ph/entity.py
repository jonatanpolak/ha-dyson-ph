"""Base entity for Dyson Purifier & Humidifier."""

from __future__ import annotations

from homeassistant.const import CONF_NAME
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_PRODUCT_TYPE, CONF_SERIAL, DEFAULT_PRODUCT_TYPE, DOMAIN
from .coordinator import DysonDataUpdateCoordinator
from .mqtt_protocol import DysonState


class DysonEntity(CoordinatorEntity[DysonDataUpdateCoordinator]):
    """Common base entity for all Dyson PH platforms."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DysonDataUpdateCoordinator, key: str) -> None:
        super().__init__(coordinator)
        serial = coordinator.config_entry.data[CONF_SERIAL]
        device_name = coordinator.config_entry.data.get(CONF_NAME) or f"Dyson {serial}"
        product_type = (
            coordinator.data.matched_product_type
            or coordinator.config_entry.data.get(CONF_PRODUCT_TYPE, DEFAULT_PRODUCT_TYPE)
        )
        self._attr_unique_id = f"{serial}-{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=device_name,
            manufacturer="Dyson",
            model=f"Purifier Humidify+Cool ({product_type})",
            serial_number=serial,
        )

    @property
    def dyson_state(self) -> DysonState:
        """Return latest DysonState snapshot."""
        return self.coordinator.data
