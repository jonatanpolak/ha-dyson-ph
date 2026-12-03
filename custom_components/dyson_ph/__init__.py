"""Dyson Purifier & Humidifier integration for Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_SCAN_INTERVAL, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv

from .client import DysonLocalClient
from .const import (
    CONF_PRODUCT_TYPE,
    CONF_SERIAL,
    DEFAULT_PORT,
    DEFAULT_PRODUCT_TYPE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    SERVICE_SEND_RAW_STATE,
    SERVICE_SET_SLEEP_TIMER,
)
from .coordinator import DysonDataUpdateCoordinator

PLATFORMS: tuple[Platform, ...] = (
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.FAN,
    Platform.HUMIDIFIER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
)


@dataclass(slots=True)
class DysonRuntimeData:
    """Runtime data attached to a config entry."""

    coordinator: DysonDataUpdateCoordinator
    client: DysonLocalClient


type DysonConfigEntry = ConfigEntry[DysonRuntimeData]


def _get_target_coordinators(
    hass: HomeAssistant, call: ServiceCall
) -> list[DysonDataUpdateCoordinator]:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    target_entry_id: str | None = call.data.get("entry_id")
    if target_entry_id:
        return [
            entry.runtime_data.coordinator
            for entry in entries
            if entry.entry_id == target_entry_id and hasattr(entry, "runtime_data")
        ]
    return [
        entry.runtime_data.coordinator
        for entry in entries
        if hasattr(entry, "runtime_data")
    ]


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_SET_SLEEP_TIMER):
        return

    async def handle_set_sleep_timer(call: ServiceCall) -> None:
        minutes = int(call.data["minutes"])
        for coordinator in _get_target_coordinators(hass, call):
            await coordinator.async_set_sleep_timer(minutes)

    async def handle_send_raw_state(call: ServiceCall) -> None:
        raw_fields = {str(k): str(v) for k, v in call.data["fields"].items()}
        for coordinator in _get_target_coordinators(hass, call):
            await coordinator.async_set_state(raw_fields)

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_SLEEP_TIMER,
        handle_set_sleep_timer,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Required("minutes"): vol.All(vol.Coerce(int), vol.Range(min=0, max=540)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_RAW_STATE,
        handle_send_raw_state,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Required("fields"): vol.Schema({cv.string: cv.string}),
            }
        ),
    )


async def async_setup_entry(hass: HomeAssistant, entry: DysonConfigEntry) -> bool:
    """Set up Dyson Purifier & Humidifier from a config entry."""
    client = DysonLocalClient(
        host=entry.data[CONF_HOST],
        serial=entry.data[CONF_SERIAL],
        password=entry.data[CONF_PASSWORD],
        product_type=entry.data.get(CONF_PRODUCT_TYPE, DEFAULT_PRODUCT_TYPE),
        port=entry.data.get(CONF_PORT, DEFAULT_PORT),
    )
    scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    coordinator = DysonDataUpdateCoordinator(hass, entry, client, scan_interval=scan_interval)

    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as err:
        raise ConfigEntryNotReady(f"Cannot connect to Dyson device: {err}") from err

    entry.runtime_data = DysonRuntimeData(coordinator=coordinator, client=client)
    _register_services(hass)
    await hass.config_entries.async_forward_entry_set_ups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DysonConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    remaining = [
        e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.entry_id != entry.entry_id
    ]
    if not remaining:
        hass.services.async_remove(DOMAIN, SERVICE_SET_SLEEP_TIMER)
        hass.services.async_remove(DOMAIN, SERVICE_SEND_RAW_STATE)
    return unload_ok
