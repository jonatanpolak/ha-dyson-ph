"""Pure-Python MQTT 3.1/3.1.1 codec and Dyson PH04 state parser."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import struct
from typing import Any

from .const import (
    AIRFLOW_DIRECTION_FROM_CODE,
    OSCILLATION_MODE_FROM_CODE,
    WATER_HARDNESS_FROM_CODE,
)

MAX_MQTT_REMAINING_LENGTH = 268_435_455

MQTT_PACKET_CONNECT = 1
MQTT_PACKET_CONNACK = 2
MQTT_PACKET_PUBLISH = 3
MQTT_PACKET_PUBACK = 4
MQTT_PACKET_SUBSCRIBE = 8
MQTT_PACKET_SUBACK = 9
MQTT_PACKET_PINGREQ = 12
MQTT_PACKET_PINGRESP = 13
MQTT_PACKET_DISCONNECT = 14

CONNACK_REASONS: dict[int, str] = {
    0: "Connection Accepted",
    1: "Unacceptable Protocol Version",
    2: "Identifier Rejected",
    3: "Server Unavailable",
    4: "Bad Username or Password",
    5: "Not Authorized",
    7: "Dyson Custom Connection Refused",
}

_SENTINEL_STRINGS = frozenset({"OFF", "INIT", "FAIL", "NONE", "INV", ""})
_OPTIONAL_INT_SENTINELS = frozenset({"", "OFF", "NONE", "INV", "AUTO", "INIT", "FAIL"})


class DysonLocalError(Exception):
    """Base error for local Dyson MQTT communication."""


class DysonMQTTAuthError(DysonLocalError):
    """Authentication error (invalid serial or local MQTT password)."""


class DysonMQTTConnectionRefusedError(DysonLocalError):
    """MQTT broker refused the connection."""


class DysonLocalTimeoutError(DysonLocalError):
    """Timeout waiting for TCP or MQTT response from device."""


class DysonMQTTProtocolError(DysonLocalError):
    """Malformed MQTT packet or protocol violation."""


@dataclass(frozen=True, slots=True)
class MQTTPacket:
    """Raw MQTT packet frame."""

    packet_type: int
    flags: int
    payload: bytes


@dataclass(frozen=True, slots=True)
class MQTTPublishMessage:
    """Decoded MQTT PUBLISH message."""

    topic: str
    payload: bytes
    qos: int
    packet_id: int | None


@dataclass(slots=True)
class DysonState:
    """Normalized state and sensor readings for a local Dyson purifier/humidifier."""

    protocol_level: int = 3
    matched_product_type: str = ""
    rssi: int | None = None
    wifi_channel: int | None = None

    power_on: bool = False
    fan_running: bool = False
    auto_mode: bool = False
    fan_speed: int = 1
    fan_speed_auto: bool = False
    night_mode: bool = False
    night_mode_speed: int | None = None
    continuous_monitoring: bool = False
    airflow_direction: str = "front"
    oscillation_on: bool = False
    oscillation_mode: str = "off"
    oscillation_angle_low: int | None = None
    oscillation_angle_high: int | None = None

    humidification_enabled: bool = False
    humidification_auto: bool = False
    humidification_state_raw: str = ""
    target_humidity: int = 50
    auto_target_humidity: int | None = None
    water_hardness: str | None = None

    sleep_timer_minutes: int | None = None
    hepa_filter_life_pct: int | None = None
    hepa_filter_type: str = ""
    carbon_filter_life_pct: int | None = None
    carbon_filter_type: str = ""
    clean_status_raw: str = ""
    clean_time_until_next_h: int | None = None
    clean_time_remaining_min: int | None = None
    purifier_state_raw: str = ""
    error_code: str = "NONE"
    warning_code: str = "NONE"

    temperature_c: float | None = None
    humidity_pct: int | None = None
    pm25_ug_m3: int | None = None
    pm10_ug_m3: int | None = None
    voc_index: float | None = None
    no2_index: float | None = None
    formaldehyde_mg_m3: float | None = None
    sensor_statuses: dict[str, str] = field(default_factory=dict)

    raw_product_state: dict[str, Any] = field(default_factory=dict)
    raw_environment: dict[str, Any] = field(default_factory=dict)

    @property
    def has_error(self) -> bool:
        """Return True if device reports a diagnostic error code."""
        cleaned = self.error_code.strip().upper()
        return bool(cleaned) and cleaned != "NONE"

    @property
    def has_warning(self) -> bool:
        """Return True if device reports an active warning code."""
        cleaned = self.warning_code.strip().upper()
        return bool(cleaned) and cleaned != "NONE"

    @property
    def is_humidifying(self) -> bool:
        """Return True when evaporator is actively humidifying."""
        return (
            self.power_on
            and self.humidification_enabled
            and self.humidification_state_raw.strip().upper() == "HUMD"
        )

    @property
    def is_deep_cleaning(self) -> bool:
        """Return True while deep-clean cycle is actively running."""
        return self.clean_status_raw.strip().upper() not in {"", "CLNO", "OFF", "NONE"}

    @property
    def air_quality_level(self) -> str:
        """Return overall qualitative air quality bucket from worst active pollutant."""
        rank_to_name = ["good", "fair", "poor", "very_poor"]
        worst = -1

        def consider(level_idx: int) -> None:
            nonlocal worst
            if level_idx > worst:
                worst = level_idx

        if self.pm25_ug_m3 is not None:
            if self.pm25_ug_m3 <= 12:
                consider(0)
            elif self.pm25_ug_m3 <= 35:
                consider(1)
            elif self.pm25_ug_m3 <= 55:
                consider(2)
            else:
                consider(3)

        if self.pm10_ug_m3 is not None:
            if self.pm10_ug_m3 <= 25:
                consider(0)
            elif self.pm10_ug_m3 <= 50:
                consider(1)
            elif self.pm10_ug_m3 <= 90:
                consider(2)
            else:
                consider(3)

        if self.voc_index is not None:
            if self.voc_index <= 3.0:
                consider(0)
            elif self.voc_index <= 6.0:
                consider(1)
            elif self.voc_index <= 8.0:
                consider(2)
            else:
                consider(3)

        if self.no2_index is not None:
            if self.no2_index <= 3.0:
                consider(0)
            elif self.no2_index <= 6.0:
                consider(1)
            elif self.no2_index <= 8.0:
                consider(2)
            else:
                consider(3)

        if self.formaldehyde_mg_m3 is not None:
            if self.formaldehyde_mg_m3 <= 0.099:
                consider(0)
            elif self.formaldehyde_mg_m3 <= 0.299:
                consider(1)
            elif self.formaldehyde_mg_m3 <= 0.499:
                consider(2)
            else:
                consider(3)

        return rank_to_name[worst] if worst >= 0 else "unknown"


def mqtt_utc_timestamp() -> str:
    """Return current UTC timestamp formatted for Dyson MQTT payloads."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def encode_remaining_length(length: int) -> bytes:
    """Encode an MQTT variable-length integer (1-4 bytes)."""
    if length < 0 or length > MAX_MQTT_REMAINING_LENGTH:
        raise ValueError(f"Invalid MQTT packet length: {length}")
    out = bytearray()
    value = length
    while True:
        encoded = value % 128
        value //= 128
        if value > 0:
            encoded |= 0x80
        out.append(encoded)
        if value == 0:
            break
    return bytes(out)


def decode_remaining_length_from_buffer(data: bytes, offset: int = 0) -> tuple[int, int] | None:
    """Decode MQTT Remaining Length from buffer; return None if incomplete."""
    multiplier = 1
    value = 0
    idx = offset
    for _ in range(4):
        if idx >= len(data):
            return None
        encoded = data[idx]
        idx += 1
        value += (encoded & 0x7F) * multiplier
        if (encoded & 0x80) == 0:
            return value, idx
        multiplier *= 128
    raise DysonMQTTProtocolError("Malformed MQTT Remaining Length (>4 bytes)")


def try_pop_packet(buffer: bytearray) -> MQTTPacket | None:
    """Pop one complete MQTT packet from buffer, or return None if more bytes are needed."""
    if len(buffer) < 2:
        return None
    first = buffer[0]
    packet_type = (first >> 4) & 0x0F
    flags = first & 0x0F
    decoded_len = decode_remaining_length_from_buffer(buffer, 1)
    if decoded_len is None:
        return None
    rem_len, payload_start = decoded_len
    packet_end = payload_start + rem_len
    if len(buffer) < packet_end:
        return None
    payload = bytes(buffer[payload_start:packet_end])
    del buffer[:packet_end]
    return MQTTPacket(packet_type=packet_type, flags=flags, payload=payload)


def _encode_mqtt_string(text: str) -> bytes:
    encoded = text.encode("utf-8")
    if len(encoded) > 65535:
        raise ValueError("MQTT string exceeds 65535 bytes")
    return struct.pack("!H", len(encoded)) + encoded


def build_connect_packet(
    client_id: str,
    username: str | None = None,
    password: str | None = None,
    *,
    keep_alive: int = 30,
    protocol_level: int = 3,
    clean_session: bool = True,
) -> bytes:
    """Build MQTT CONNECT packet for MQTT 3.1 (level=3) or 3.1.1 (level=4)."""
    if protocol_level == 3:
        proto_name = "MQIsdp"
    elif protocol_level == 4:
        proto_name = "MQTT"
    else:
        raise ValueError(f"Unsupported MQTT protocol level: {protocol_level}")

    if password is not None and username is None:
        raise ValueError("MQTT CONNECT requires username when password is provided")

    flags = 0
    if clean_session:
        flags |= 0x02
    if username is not None:
        flags |= 0x80
    if password is not None:
        flags |= 0x40

    var_header = (
        _encode_mqtt_string(proto_name)
        + bytes([protocol_level, flags])
        + struct.pack("!H", keep_alive)
    )
    payload = bytearray(_encode_mqtt_string(client_id))
    if username is not None:
        payload.extend(_encode_mqtt_string(username))
    if password is not None:
        payload.extend(_encode_mqtt_string(password))

    body = var_header + bytes(payload)
    return bytes([MQTT_PACKET_CONNECT << 4]) + encode_remaining_length(len(body)) + body


def parse_connack(payload: bytes) -> tuple[int, int, str]:
    """Parse CONNACK payload into (ack_flags, return_code, reason_text)."""
    if len(payload) != 2:
        raise DysonMQTTProtocolError(f"Invalid CONNACK length: {len(payload)}")
    ack_flags = payload[0]
    return_code = payload[1]
    reason = CONNACK_REASONS.get(return_code, f"Unknown CONNACK code ({return_code})")
    return ack_flags, return_code, reason


def build_subscribe_packet(packet_id: int, topics: list[str], *, qos: int = 0) -> bytes:
    """Build MQTT SUBSCRIBE packet."""
    if not topics:
        raise ValueError("SUBSCRIBE topics cannot be empty")
    if not 0 <= qos <= 2:
        raise ValueError(f"Invalid QoS: {qos}")
    if not 1 <= packet_id <= 65535:
        raise ValueError(f"Invalid packet_id: {packet_id}")

    var_header = struct.pack("!H", packet_id)
    payload = bytearray()
    for topic in topics:
        payload.extend(_encode_mqtt_string(topic))
        payload.append(qos & 0x03)
    body = var_header + bytes(payload)
    fixed_header = bytes([(MQTT_PACKET_SUBSCRIBE << 4) | 0x02])
    return fixed_header + encode_remaining_length(len(body)) + body


def build_publish_packet(
    topic: str,
    payload_bytes: bytes | str,
    *,
    qos: int = 0,
    packet_id: int | None = None,
    retain: bool = False,
    dup: bool = False,
) -> bytes:
    """Build MQTT PUBLISH packet (QoS 0, 1, or 2)."""
    if not 0 <= qos <= 2:
        raise ValueError(f"Invalid QoS: {qos}")
    if qos > 0 and (packet_id is None or not 1 <= packet_id <= 65535):
        raise ValueError("QoS > 0 PUBLISH requires packet_id in 1..65535")

    raw_payload = (
        payload_bytes.encode("utf-8") if isinstance(payload_bytes, str) else bytes(payload_bytes)
    )
    var_header = bytearray(_encode_mqtt_string(topic))
    if qos > 0 and packet_id is not None:
        var_header.extend(struct.pack("!H", packet_id))

    body = bytes(var_header) + raw_payload
    first_byte = (
        (MQTT_PACKET_PUBLISH << 4)
        | (0x08 if dup else 0)
        | ((qos & 0x03) << 1)
        | (0x01 if retain else 0)
    )
    return bytes([first_byte]) + encode_remaining_length(len(body)) + body


def parse_publish_packet(flags: int, payload: bytes) -> MQTTPublishMessage:
    """Decode MQTT PUBLISH payload."""
    qos = (flags >> 1) & 0x03
    if qos == 3:
        raise DysonMQTTProtocolError("Invalid QoS=3 in PUBLISH packet")
    if len(payload) < 2:
        raise DysonMQTTProtocolError("PUBLISH packet too short for topic length")

    topic_len = struct.unpack("!H", payload[:2])[0]
    offset = 2 + topic_len
    if offset > len(payload):
        raise DysonMQTTProtocolError("PUBLISH topic length exceeds packet size")

    try:
        topic = payload[2:offset].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DysonMQTTProtocolError(f"Invalid UTF-8 topic in PUBLISH: {exc}") from exc

    packet_id: int | None = None
    if qos > 0:
        if offset + 2 > len(payload):
            raise DysonMQTTProtocolError("Missing packet_id in QoS > 0 PUBLISH")
        packet_id = struct.unpack("!H", payload[offset : offset + 2])[0]
        offset += 2

    return MQTTPublishMessage(
        topic=topic,
        payload=payload[offset:],
        qos=qos,
        packet_id=packet_id,
    )


def build_puback_packet(packet_id: int) -> bytes:
    """Build MQTT PUBACK packet."""
    if not 1 <= packet_id <= 65535:
        raise ValueError(f"Invalid packet_id: {packet_id}")
    return bytes([MQTT_PACKET_PUBACK << 4, 0x02]) + struct.pack("!H", packet_id)


def build_disconnect_packet() -> bytes:
    """Build MQTT DISCONNECT packet."""
    return bytes([MQTT_PACKET_DISCONNECT << 4, 0x00])


def _extract_field(mapping: dict[str, Any], key: str) -> Any:
    """Extract current value from Dyson field (handles both scalar and [old, new] pair)."""
    if not isinstance(mapping, dict) or key not in mapping:
        return None
    val = mapping[key]
    if isinstance(val, list):
        if len(val) >= 2:
            return val[1]
        if len(val) == 1:
            return val[0]
        return None
    return val


def _parse_env_number(
    raw_val: Any, *, divisor: float = 1.0
) -> tuple[float | int | None, str | None]:
    if raw_val is None:
        return None, None
    if isinstance(raw_val, str):
        stripped = raw_val.strip()
        upper = stripped.upper()
        if upper in _SENTINEL_STRINGS:
            return None, upper or None
        raw_num: Any = stripped
    else:
        raw_num = raw_val

    try:
        numeric = float(raw_num)
    except (TypeError, ValueError):
        return None, str(raw_val)

    if divisor == 1.0:
        return (int(numeric) if numeric.is_integer() else numeric), "OK"
    return round(numeric / divisor, 4), "OK"


def _parse_optional_int(raw_val: Any) -> int | None:
    if raw_val is None:
        return None
    if isinstance(raw_val, str):
        upper = raw_val.strip().upper()
        if upper in _OPTIONAL_INT_SENTINELS:
            return None
        try:
            return int(upper)
        except ValueError:
            return None
    try:
        return int(raw_val)
    except (TypeError, ValueError):
        return None


def apply_current_state_payload(payload: dict[str, Any], base: DysonState) -> DysonState:
    """Merge a CURRENT-STATE or STATE-CHANGE JSON payload into a DysonState."""
    state = replace(
        base,
        sensor_statuses=dict(base.sensor_statuses),
        raw_product_state=dict(base.raw_product_state),
        raw_environment=dict(base.raw_environment),
    )

    if (rssi := _parse_optional_int(payload.get("rssi"))) is not None:
        state.rssi = rssi
    if (channel := _parse_optional_int(payload.get("channel"))) is not None:
        state.wifi_channel = channel

    ps = payload.get("product-state")
    raw_map = ps if isinstance(ps, dict) else payload
    for key in raw_map:
        state.raw_product_state[key] = _extract_field(raw_map, key)

    fpwr = _extract_field(raw_map, "fpwr")
    fmod = _extract_field(raw_map, "fmod")
    if fpwr is not None:
        state.power_on = str(fpwr).upper() == "ON"
    elif fmod is not None:
        state.power_on = str(fmod).upper() != "OFF"

    if (fnst := _extract_field(raw_map, "fnst")) is not None:
        state.fan_running = str(fnst).upper() == "FAN"

    if (auto := _extract_field(raw_map, "auto")) is not None:
        state.auto_mode = str(auto).upper() == "ON"

    if (fnsp := _extract_field(raw_map, "fnsp")) is not None:
        if str(fnsp).upper() == "AUTO":
            state.fan_speed_auto = True
        else:
            state.fan_speed_auto = False
            if (speed := _parse_optional_int(fnsp)) is not None:
                state.fan_speed = max(1, min(10, speed))

    if (nmod := _extract_field(raw_map, "nmod")) is not None:
        state.night_mode = str(nmod).upper() == "ON"

    if (nmdv := _extract_field(raw_map, "nmdv")) is not None:
        if (parsed_nmdv := _parse_optional_int(nmdv)) is not None:
            state.night_mode_speed = parsed_nmdv

    if (rhtm := _extract_field(raw_map, "rhtm")) is not None:
        state.continuous_monitoring = str(rhtm).upper() == "ON"

    if (fdir := _extract_field(raw_map, "fdir")) is not None:
        state.airflow_direction = AIRFLOW_DIRECTION_FROM_CODE.get(
            str(fdir).upper(), str(fdir).lower()
        )

    if (oson := _extract_field(raw_map, "oson")) is not None:
        state.oscillation_on = str(oson).upper() in {"ON", "OION"}

    if (ancp := _extract_field(raw_map, "ancp")) is not None:
        raw_ancp = str(ancp).upper()
        state.oscillation_mode = OSCILLATION_MODE_FROM_CODE.get(raw_ancp, raw_ancp.lower())
    if not state.oscillation_on:
        state.oscillation_mode = "off"

    if (osal := _parse_optional_int(_extract_field(raw_map, "osal"))) is not None:
        state.oscillation_angle_low = osal
    if (osau := _parse_optional_int(_extract_field(raw_map, "osau"))) is not None:
        state.oscillation_angle_high = osau

    if (hume := _extract_field(raw_map, "hume")) is not None:
        state.humidification_enabled = str(hume).upper() == "HUMD"
    if (haut := _extract_field(raw_map, "haut")) is not None:
        state.humidification_auto = str(haut).upper() == "ON"
    if (msta := _extract_field(raw_map, "msta")) is not None:
        state.humidification_state_raw = str(msta)
    if (humt := _parse_optional_int(_extract_field(raw_map, "humt"))) is not None:
        state.target_humidity = max(30, min(70, humt))
    if (rect := _parse_optional_int(_extract_field(raw_map, "rect"))) is not None:
        state.auto_target_humidity = rect
    if (wath := _extract_field(raw_map, "wath")) is not None:
        state.water_hardness = WATER_HARDNESS_FROM_CODE.get(str(wath), str(wath))

    if "sltm" in raw_map:
        sltm = _extract_field(raw_map, "sltm")
        if str(sltm).upper() == "OFF":
            state.sleep_timer_minutes = 0
        else:
            state.sleep_timer_minutes = _parse_optional_int(sltm)

    if "hflr" in raw_map:
        state.hepa_filter_life_pct = _parse_optional_int(_extract_field(raw_map, "hflr"))
    if (hflt := _extract_field(raw_map, "hflt")) is not None:
        state.hepa_filter_type = str(hflt)

    if "cflr" in raw_map:
        state.carbon_filter_life_pct = _parse_optional_int(_extract_field(raw_map, "cflr"))
    if (cflt := _extract_field(raw_map, "cflt")) is not None:
        state.carbon_filter_type = str(cflt)

    if (clcr := _extract_field(raw_map, "clcr")) is not None:
        state.clean_status_raw = str(clcr)
    if "cltr" in raw_map:
        state.clean_time_until_next_h = _parse_optional_int(_extract_field(raw_map, "cltr"))
    if "cdrr" in raw_map:
        state.clean_time_remaining_min = _parse_optional_int(_extract_field(raw_map, "cdrr"))
    if (psta := _extract_field(raw_map, "psta")) is not None:
        state.purifier_state_raw = str(psta)
    if (ercd := _extract_field(raw_map, "ercd")) is not None:
        state.error_code = str(ercd)
    if (wacd := _extract_field(raw_map, "wacd")) is not None:
        state.warning_code = str(wacd)

    return state


def apply_environmental_payload(payload: dict[str, Any], base: DysonState) -> DysonState:
    """Merge an ENVIRONMENTAL-CURRENT-SENSOR-DATA JSON payload into a DysonState."""
    state = replace(
        base,
        sensor_statuses=dict(base.sensor_statuses),
        raw_product_state=dict(base.raw_product_state),
        raw_environment=dict(base.raw_environment),
    )

    data_block = payload.get("data")
    env_raw = data_block if isinstance(data_block, dict) else payload
    for key in env_raw:
        state.raw_environment[key] = _extract_field(env_raw, key)

    if "sltm" in env_raw:
        sltm = _extract_field(env_raw, "sltm")
        if str(sltm).upper() == "OFF":
            state.sleep_timer_minutes = 0
        elif (parsed_sltm := _parse_optional_int(sltm)) is not None:
            state.sleep_timer_minutes = parsed_sltm

    tact_val, tact_status = _parse_env_number(_extract_field(env_raw, "tact"), divisor=10.0)
    if tact_status and tact_status != "OK":
        state.sensor_statuses["tact"] = tact_status
    else:
        state.sensor_statuses.pop("tact", None)
    if tact_val is not None:
        state.temperature_c = round(float(tact_val) - 273.15, 2)

    hact_val, hact_status = _parse_env_number(_extract_field(env_raw, "hact"))
    if hact_status and hact_status != "OK":
        state.sensor_statuses["hact"] = hact_status
    else:
        state.sensor_statuses.pop("hact", None)
    if hact_val is not None:
        state.humidity_pct = int(hact_val)

    pm25_raw = _extract_field(env_raw, "p25r")
    if pm25_raw is None:
        pm25_raw = _extract_field(env_raw, "pm25")
    pm25_val, pm25_status = _parse_env_number(pm25_raw)
    if pm25_status and pm25_status != "OK":
        state.sensor_statuses["pm25"] = pm25_status
    else:
        state.sensor_statuses.pop("pm25", None)
    if pm25_val is not None:
        state.pm25_ug_m3 = int(pm25_val)

    pm10_raw = _extract_field(env_raw, "p10r")
    if pm10_raw is None:
        pm10_raw = _extract_field(env_raw, "pm10")
    pm10_val, pm10_status = _parse_env_number(pm10_raw)
    if pm10_status and pm10_status != "OK":
        state.sensor_statuses["pm10"] = pm10_status
    else:
        state.sensor_statuses.pop("pm10", None)
    if pm10_val is not None:
        state.pm10_ug_m3 = int(pm10_val)

    voc_val, voc_status = _parse_env_number(_extract_field(env_raw, "va10"), divisor=10.0)
    if voc_status and voc_status != "OK":
        state.sensor_statuses["va10"] = voc_status
    else:
        state.sensor_statuses.pop("va10", None)
    if voc_val is not None:
        state.voc_index = float(voc_val)

    no2_val, no2_status = _parse_env_number(_extract_field(env_raw, "noxl"), divisor=10.0)
    if no2_status and no2_status != "OK":
        state.sensor_statuses["noxl"] = no2_status
    else:
        state.sensor_statuses.pop("noxl", None)
    if no2_val is not None:
        state.no2_index = float(no2_val)

    hchr_raw = _extract_field(env_raw, "hchr")
    if hchr_raw is None:
        hchr_raw = _extract_field(env_raw, "hcho")
    hcho_val, hcho_status = _parse_env_number(hchr_raw, divisor=1000.0)
    if hcho_status and hcho_status != "OK":
        state.sensor_statuses["hcho"] = hcho_status
    else:
        state.sensor_statuses.pop("hcho", None)
    if hcho_val is not None:
        state.formaldehyde_mg_m3 = float(hcho_val)

    return state
