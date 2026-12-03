"""Diagnostics support for Dyson Purifier & Humidifier."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from . import DysonConfigEntry
from .const import CONF_SERIAL

TO_REDACT = {CONF_HOST, CONF_PASSWORD, CONF_SERIAL}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: DysonConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry with secrets redacted."""
    return {
        "entry": async_redact_data(entry.data, TO_REDACT),
        "options": dict(entry.options),
        "state": asdict(entry.runtime_data.coordinator.data),
    }
