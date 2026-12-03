"""Config flow for Dyson Purifier & Humidifier."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import callback

from .client import DysonLocalClient
from .const import (
    CONF_PRODUCT_TYPE,
    CONF_SERIAL,
    DEFAULT_PORT,
    DEFAULT_PRODUCT_TYPE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .mqtt_protocol import DysonLocalError, DysonLocalTimeoutError, DysonMQTTAuthError

_LOGGER = logging.getLogger(__name__)


async def _validate_connection(user_input: dict[str, Any]) -> dict[str, Any]:
    client = DysonLocalClient(
        host=user_input[CONF_HOST],
        serial=user_input[CONF_SERIAL].strip().upper(),
        password=user_input[CONF_PASSWORD],
        product_type=user_input.get(CONF_PRODUCT_TYPE, DEFAULT_PRODUCT_TYPE),
        port=int(user_input.get(CONF_PORT, DEFAULT_PORT)),
    )
    state = await client.async_discover_and_fetch()
    return {
        "serial": client.serial,
        "product_type": state.matched_product_type or client.product_type,
        "protocol_level": state.protocol_level,
    }


class DysonPhConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config flow for Dyson Purifier & Humidifier."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        """Return options flow."""
        return DysonPhOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                info = await _validate_connection(user_input)
            except DysonMQTTAuthError:
                errors["base"] = "invalid_auth"
            except (DysonLocalTimeoutError, DysonLocalError):
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_input"
            except Exception:
                _LOGGER.exception("Unexpected error connecting to Dyson device")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info["serial"])
                self._abort_if_unique_id_configured()
                name = user_input.get(CONF_NAME, "").strip() or f"Dyson {info['serial']}"
                data = {
                    CONF_NAME: name,
                    CONF_HOST: user_input[CONF_HOST].strip(),
                    CONF_PORT: int(user_input.get(CONF_PORT, DEFAULT_PORT)),
                    CONF_SERIAL: info["serial"],
                    CONF_PASSWORD: user_input[CONF_PASSWORD],
                    CONF_PRODUCT_TYPE: info["product_type"],
                }
                return self.async_create_entry(title=name, data=data)

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_SERIAL): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Optional(CONF_PRODUCT_TYPE, default=DEFAULT_PRODUCT_TYPE): str,
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Optional(CONF_NAME, default="Dyson PH04"): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow reconfiguring host, credentials, or product type."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            merged = {**reconfigure_entry.data, **user_input}
            try:
                info = await _validate_connection(merged)
            except DysonMQTTAuthError:
                errors["base"] = "invalid_auth"
            except (DysonLocalTimeoutError, DysonLocalError):
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_input"
            except Exception:
                _LOGGER.exception("Unexpected error reconfiguring Dyson device")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info["serial"])
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    data_updates={
                        CONF_HOST: user_input[CONF_HOST].strip(),
                        CONF_PORT: int(user_input.get(CONF_PORT, DEFAULT_PORT)),
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_PRODUCT_TYPE: info["product_type"],
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST, default=reconfigure_entry.data.get(CONF_HOST, "")
                ): str,
                vol.Required(
                    CONF_PASSWORD, default=reconfigure_entry.data.get(CONF_PASSWORD, "")
                ): str,
                vol.Optional(
                    CONF_PRODUCT_TYPE,
                    default=reconfigure_entry.data.get(
                        CONF_PRODUCT_TYPE, DEFAULT_PRODUCT_TYPE
                    ),
                ): str,
                vol.Optional(
                    CONF_PORT, default=reconfigure_entry.data.get(CONF_PORT, DEFAULT_PORT)
                ): int,
            }
        )
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )


class DysonPhOptionsFlow(OptionsFlowWithReload):
    """Handle options flow for Dyson Purifier & Humidifier."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage polling interval options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current_interval): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
