"""DataUpdateCoordinator for Dyson Purifier & Humidifier."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import DysonLocalClient
from .const import (
    AIRFLOW_DIRECTION_TO_CODE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    OSCILLATION_MODE_TO_CODE,
    WATER_HARDNESS_TO_CODE,
)
from .mqtt_protocol import DysonLocalError, DysonMQTTAuthError, DysonState

_LOGGER = logging.getLogger(__name__)


class DysonDataUpdateCoordinator(DataUpdateCoordinator[DysonState]):
    """Coordinate local polling and commands for a Dyson purifier/humidifier."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        client: DysonLocalClient,
        scan_interval: int = DEFAULT_SCAN_INTERVAL,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{client.serial}",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client

    async def _async_update_data(self) -> DysonState:
        """Fetch latest state and environmental readings from the device."""
        try:
            return await self.client.async_fetch_state(existing=self.data)
        except DysonMQTTAuthError as err:
            raise UpdateFailed(f"Authentication failed for {self.client.serial}: {err}") from err
        except DysonLocalError as err:
            raise UpdateFailed(f"Error communicating with Dyson device: {err}") from err

    async def async_set_state(self, fields: dict[str, str]) -> None:
        """Send raw STATE-SET fields and immediately push the updated state."""
        try:
            updated = await self.client.async_set_state(fields, existing=self.data)
        except DysonLocalError as err:
            raise HomeAssistantError(str(err)) from err
        self.async_set_updated_data(updated)

    async def async_set_power(self, on: bool) -> None:
        """Turn power on or off."""
        await self.async_set_state({"fpwr": "ON" if on else "OFF"})

    async def async_set_auto_mode(self, auto: bool) -> None:
        """Enable or disable automatic airflow mode."""
        fields = {"fpwr": "ON", "auto": "ON"} if auto else {"auto": "OFF"}
        await self.async_set_state(fields)

    async def async_set_fan_speed(self, speed: int) -> None:
        """Set manual fan speed (1..10)."""
        clamped = max(1, min(10, speed))
        await self.async_set_state(
            {"fpwr": "ON", "auto": "OFF", "fnsp": f"{clamped:04d}"}
        )

    async def async_set_night_mode(self, enabled: bool) -> None:
        """Enable or disable night mode."""
        await self.async_set_state({"nmod": "ON" if enabled else "OFF"})

    async def async_set_continuous_monitoring(self, enabled: bool) -> None:
        """Enable or disable continuous sensor monitoring."""
        await self.async_set_state({"rhtm": "ON" if enabled else "OFF"})

    async def async_set_airflow_direction(self, direction: str) -> None:
        """Set airflow direction ('front' or 'diffused')."""
        code = AIRFLOW_DIRECTION_TO_CODE.get(direction)
        if code is None:
            raise HomeAssistantError(f"Unsupported airflow direction: {direction}")
        await self.async_set_state({"fdir": code})

    async def async_set_oscillation(self, enabled: bool, mode: str | None = None) -> None:
        """Turn oscillation on/off or change oscillation angle/mode."""
        if not enabled or mode == "off":
            await self.async_set_state({"oson": "OFF"})
            return
        target_mode = mode or (self.data.oscillation_mode if self.data else "angle_90")
        ancp = OSCILLATION_MODE_TO_CODE.get(target_mode, "0090")
        await self.async_set_state({"fpwr": "ON", "oson": "ON", "ancp": ancp})

    async def async_set_humidification(self, enabled: bool) -> None:
        """Enable or disable humidification."""
        await self.async_set_state({"hume": "HUMD" if enabled else "OFF"})

    async def async_set_humidification_auto(self, auto: bool) -> None:
        """Set humidification auto mode."""
        await self.async_set_state(
            {"hume": "HUMD", "haut": "ON" if auto else "OFF"}
        )

    async def async_set_target_humidity(self, humidity: int) -> None:
        """Set manual target humidity percentage (30..70)."""
        clamped = max(30, min(70, humidity))
        await self.async_set_state(
            {"hume": "HUMD", "haut": "OFF", "humt": f"{clamped:04d}"}
        )

    async def async_set_water_hardness(self, hardness: str) -> None:
        """Set water hardness ('soft', 'medium', 'hard')."""
        code = WATER_HARDNESS_TO_CODE.get(hardness)
        if code is None:
            raise HomeAssistantError(f"Unsupported water hardness: {hardness}")
        await self.async_set_state({"wath": code})

    async def async_set_sleep_timer(self, minutes: int) -> None:
        """Set sleep timer in minutes (0 disables)."""
        if minutes <= 0:
            await self.async_set_state({"sltm": "OFF"})
            return
        clamped = max(1, min(540, minutes))
        await self.async_set_state({"sltm": f"{clamped:04d}"})

    async def async_reset_filter(self) -> None:
        """Reset HEPA filter life counter on the device."""
        await self.async_set_state({"rstf": "RSTF"})
