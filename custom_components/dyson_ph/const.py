"""Constants for the Dyson Purifier & Humidifier integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "dyson_ph"

CONF_SERIAL: Final = "serial"
CONF_PRODUCT_TYPE: Final = "product_type"
CONF_PROTOCOL_LEVEL: Final = "protocol_level"

DEFAULT_PORT: Final = 1883
DEFAULT_PRODUCT_TYPE: Final = "358K"
DEFAULT_SCAN_INTERVAL: Final = 15
DEFAULT_TIMEOUT: Final = 6.0

MIN_SCAN_INTERVAL: Final = 5
MAX_SCAN_INTERVAL: Final = 300

PRODUCT_TYPE_FALLBACKS: Final[tuple[str, ...]] = (
    "358K",
    "358E",
    "358",
    "438K",
    "438E",
    "438",
    "438M",
    "527K",
    "527E",
    "527",
    "527M",
    "664",
)

WATER_HARDNESS_FROM_CODE: Final[dict[str, str]] = {
    "2025": "soft",
    "1350": "medium",
    "0675": "hard",
}
WATER_HARDNESS_TO_CODE: Final[dict[str, str]] = {
    value: key for key, value in WATER_HARDNESS_FROM_CODE.items()
}

OSCILLATION_MODE_FROM_CODE: Final[dict[str, str]] = {
    "OFF": "off",
    "0045": "angle_45",
    "0090": "angle_90",
    "BRZE": "breeze",
    "CUST": "custom",
}
OSCILLATION_MODE_TO_CODE: Final[dict[str, str]] = {
    "angle_45": "0045",
    "angle_90": "0090",
    "breeze": "BRZE",
    "custom": "CUST",
}

AIRFLOW_DIRECTION_FROM_CODE: Final[dict[str, str]] = {
    "ON": "front",
    "OFF": "diffused",
}
AIRFLOW_DIRECTION_TO_CODE: Final[dict[str, str]] = {
    value: key for key, value in AIRFLOW_DIRECTION_FROM_CODE.items()
}

FAN_PRESET_AUTO: Final = "auto"
FAN_PRESET_MANUAL: Final = "manual"
FAN_PRESET_MODES: Final[list[str]] = [FAN_PRESET_AUTO, FAN_PRESET_MANUAL]

HUMIDIFIER_MIN_HUMIDITY: Final = 30
HUMIDIFIER_MAX_HUMIDITY: Final = 70

SERVICE_SET_SLEEP_TIMER: Final = "set_sleep_timer"
SERVICE_SEND_RAW_STATE: Final = "send_raw_state"
