"""Async local MQTT client for Dyson purifiers and humidifiers (TCP/1883)."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import json
import logging
import os
import time
from typing import Any

from .const import DEFAULT_PORT, DEFAULT_TIMEOUT, PRODUCT_TYPE_FALLBACKS
from .mqtt_protocol import (
    MQTT_PACKET_CONNACK,
    MQTT_PACKET_PUBACK,
    MQTT_PACKET_PUBLISH,
    DysonLocalError,
    DysonLocalTimeoutError,
    DysonMQTTAuthError,
    DysonMQTTConnectionRefusedError,
    DysonMQTTProtocolError,
    DysonState,
    MQTTPacket,
    apply_current_state_payload,
    apply_environmental_payload,
    build_connect_packet,
    build_disconnect_packet,
    build_puback_packet,
    build_publish_packet,
    build_subscribe_packet,
    mqtt_utc_timestamp,
    parse_connack,
    parse_publish_packet,
    try_pop_packet,
)

_LOGGER = logging.getLogger(__name__)


class DysonLocalClient:
    """Async short-lived MQTT session client serialized with an asyncio.Lock."""

    def __init__(
        self,
        host: str,
        serial: str,
        password: str,
        product_type: str,
        *,
        port: int = DEFAULT_PORT,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.host = host.strip()
        self.serial = serial.strip()
        self.password = password
        self.product_type = product_type.strip()
        self.port = int(port)
        self.timeout = float(timeout)
        self._lock = asyncio.Lock()

        if not self.host:
            raise ValueError("Host IP cannot be empty")
        if not self.serial:
            raise ValueError("Serial number cannot be empty")
        if not self.password:
            raise ValueError("MQTT password cannot be empty")
        if not self.product_type:
            raise ValueError("Product type cannot be empty")

    async def _read_next_packet(
        self,
        reader: asyncio.StreamReader,
        buffer: bytearray,
        deadline: float,
    ) -> MQTTPacket | None:
        while True:
            if (pkt := try_pop_packet(buffer)) is not None:
                return pkt
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                chunk = await asyncio.wait_for(reader.read(4096), timeout=remaining)
            except TimeoutError:
                return None
            if not chunk:
                return None
            buffer.extend(chunk)

    async def _open_session(
        self,
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, bytearray, int]:
        last_level = 3
        for protocol_level in (3, 4):
            last_level = protocol_level
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except TimeoutError as exc:
                raise DysonLocalTimeoutError(
                    f"Timed out connecting to {self.host}:{self.port}"
                ) from exc
            except OSError as exc:
                raise DysonLocalError(
                    f"Failed to connect to {self.host}:{self.port}: {exc}"
                ) from exc

            buffer = bytearray()
            client_id = f"ha_dyson_{os.getpid() % 10000}_{int(time.time()) % 100000}"
            connect_pkt = build_connect_packet(
                client_id=client_id,
                username=self.serial,
                password=self.password,
                keep_alive=30,
                protocol_level=protocol_level,
            )

            try:
                writer.write(connect_pkt)
                await writer.drain()
                pkt = await self._read_next_packet(
                    reader, buffer, time.monotonic() + self.timeout
                )
            except (OSError, DysonMQTTProtocolError) as exc:
                await self._close_writer(writer, send_disconnect=False)
                raise DysonLocalError(
                    f"MQTT handshake error with {self.host}:{self.port}: {exc}"
                ) from exc

            if pkt is None:
                await self._close_writer(writer, send_disconnect=False)
                raise DysonLocalTimeoutError(
                    f"No CONNACK received from {self.host}:{self.port}"
                )

            if pkt.packet_type != MQTT_PACKET_CONNACK:
                await self._close_writer(writer, send_disconnect=False)
                raise DysonMQTTProtocolError(
                    f"Expected CONNACK (2), got packet type {pkt.packet_type}"
                )

            _, rc, reason = parse_connack(pkt.payload)
            if rc == 0:
                return reader, writer, buffer, protocol_level

            await self._close_writer(writer, send_disconnect=False)
            if rc == 1 and protocol_level == 3:
                _LOGGER.debug(
                    "Broker rejected MQTT 3.1 (rc=1), retrying MQTT 3.1.1 (level=4)"
                )
                continue
            if rc in (4, 5):
                raise DysonMQTTAuthError(
                    f"MQTT authentication refused ({reason}, rc={rc}) for {self.serial}"
                )
            raise DysonMQTTConnectionRefusedError(
                f"MQTT broker refused connection ({reason}, rc={rc})"
            )

        raise DysonMQTTConnectionRefusedError(
            f"MQTT broker rejected all protocol versions (last level={last_level})"
        )

    @staticmethod
    async def _close_writer(
        writer: asyncio.StreamWriter, *, send_disconnect: bool = True
    ) -> None:
        if send_disconnect:
            with suppress(OSError, RuntimeError):
                writer.write(build_disconnect_packet())
                await asyncio.wait_for(writer.drain(), timeout=0.5)
        with suppress(OSError, RuntimeError):
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), timeout=0.5)

    def _build_candidate_types(
        self, candidate_product_types: list[str] | tuple[str, ...] | None
    ) -> list[str]:
        raw = (
            list(candidate_product_types)
            if candidate_product_types is not None
            else [self.product_type]
        )
        candidates: list[str] = []
        for item in [self.product_type, *raw]:
            clean = item.strip()
            if clean and clean not in candidates:
                candidates.append(clean)
        return candidates or [self.product_type]

    async def async_fetch_state(
        self,
        existing: DysonState | None = None,
        *,
        candidate_product_types: list[str] | tuple[str, ...] | None = None,
    ) -> DysonState:
        """Fetch current product state and environmental sensor data."""
        candidates = self._build_candidate_types(candidate_product_types)
        async with self._lock:
            return await self._fetch_state_unlocked(existing, candidates)

    async def async_discover_and_fetch(self) -> DysonState:
        """Probe configured product_type and fallbacks during config flow."""
        return await self.async_fetch_state(
            existing=None,
            candidate_product_types=[self.product_type, *PRODUCT_TYPE_FALLBACKS],
        )

    async def _fetch_state_unlocked(
        self,
        existing: DysonState | None,
        candidates: list[str],
    ) -> DysonState:
        next_packet_id = 1
        reader: asyncio.StreamReader | None = None
        writer: asyncio.StreamWriter | None = None
        buffer = bytearray()
        protocol_level = 3

        try:
            reader, writer, buffer, protocol_level = await self._open_session()
            multi = len(candidates) > 1

            for idx, pt in enumerate(candidates):
                if writer is None or reader is None:
                    reader, writer, buffer, protocol_level = await self._open_session()

                status_topic = f"{pt}/{self.serial}/status/current"
                faults_topic = f"{pt}/{self.serial}/status/faults"
                cmd_topic = f"{pt}/{self.serial}/command"

                sub_pkt = build_subscribe_packet(
                    next_packet_id, [status_topic, faults_topic], qos=0
                )
                next_packet_id = (next_packet_id % 65535) + 1
                ts = mqtt_utc_timestamp()
                req_state = build_publish_packet(
                    cmd_topic,
                    json.dumps({"msg": "REQUEST-CURRENT-STATE", "time": ts}),
                    qos=0,
                )
                req_env = build_publish_packet(
                    cmd_topic,
                    json.dumps(
                        {
                            "msg": "REQUEST-PRODUCT-ENVIRONMENT-CURRENT-SENSOR-DATA",
                            "time": ts,
                        }
                    ),
                    qos=0,
                )

                try:
                    writer.write(sub_pkt + req_state + req_env)
                    await writer.drain()
                except OSError as exc:
                    await self._close_writer(writer, send_disconnect=False)
                    writer = None
                    reader = None
                    if idx < len(candidates) - 1:
                        continue
                    raise DysonLocalError(f"Failed sending MQTT request: {exc}") from exc

                state = (
                    DysonState(protocol_level=protocol_level, matched_product_type=pt)
                    if existing is None
                    else apply_current_state_payload({}, existing)
                )
                state.protocol_level = protocol_level
                state.matched_product_type = pt

                got_state = False
                got_env = False
                start = time.monotonic()
                first_wait = (
                    min(self.timeout, max(1.8, self.timeout / len(candidates)))
                    if multi
                    else self.timeout
                )
                deadline = start + first_wait
                locked_onto_pt = False

                while time.monotonic() < deadline and not (got_state and got_env):
                    pkt = await self._read_next_packet(reader, buffer, deadline)
                    if pkt is None:
                        break
                    if pkt.packet_type != MQTT_PACKET_PUBLISH:
                        continue

                    pub = parse_publish_packet(pkt.flags, pkt.payload)
                    if pub.qos == 1 and pub.packet_id is not None:
                        with suppress(OSError):
                            writer.write(build_puback_packet(pub.packet_id))
                            await writer.drain()

                    try:
                        decoded_json = json.loads(pub.payload.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    if not isinstance(decoded_json, dict):
                        continue

                    if not locked_onto_pt:
                        locked_onto_pt = True
                        deadline = max(deadline, start + self.timeout)

                    msg_type = decoded_json.get("msg")
                    if msg_type in {"CURRENT-STATE", "STATE-CHANGE"}:
                        state = apply_current_state_payload(decoded_json, state)
                        got_state = True
                    elif msg_type == "ENVIRONMENTAL-CURRENT-SENSOR-DATA":
                        state = apply_environmental_payload(decoded_json, state)
                        got_env = True

                if got_state or got_env:
                    self.product_type = pt
                    return state

            raise DysonLocalTimeoutError(
                f"No MQTT state response for prefixes {candidates} from {self.host}:{self.port}"
            )
        finally:
            if writer is not None:
                await self._close_writer(writer, send_disconnect=True)

    async def async_set_state(
        self,
        fields: dict[str, str],
        existing: DysonState | None = None,
    ) -> DysonState:
        """Send STATE-SET command (QoS 1) and return updated DysonState."""
        async with self._lock:
            return await self._set_state_unlocked(fields, existing)

    async def _set_state_unlocked(
        self,
        fields: dict[str, str],
        existing: DysonState | None,
    ) -> DysonState:
        reader, writer, buffer, protocol_level = await self._open_session()
        try:
            state = (
                DysonState(
                    protocol_level=protocol_level,
                    matched_product_type=self.product_type,
                )
                if existing is None
                else apply_current_state_payload({}, existing)
            )
            state.protocol_level = protocol_level
            state.matched_product_type = self.product_type

            status_topic = f"{self.product_type}/{self.serial}/status/current"
            cmd_topic = f"{self.product_type}/{self.serial}/command"
            cmd_packet_id = 2

            sub_pkt = build_subscribe_packet(1, [status_topic], qos=0)
            cmd_payload = json.dumps(
                {
                    "msg": "STATE-SET",
                    "time": mqtt_utc_timestamp(),
                    "mode-reason": "LAPP",
                    "data": fields,
                }
            )
            pub_pkt = build_publish_packet(
                cmd_topic,
                cmd_payload,
                qos=1,
                packet_id=cmd_packet_id,
            )

            writer.write(sub_pkt + pub_pkt)
            await writer.drain()

            deadline = time.monotonic() + self.timeout
            got_puback = False
            got_state_update = False
            sent_fallback_request = False
            puback_at: float | None = None

            while not (got_puback and got_state_update):
                if (
                    got_puback
                    and not got_state_update
                    and not sent_fallback_request
                    and puback_at is not None
                ):
                    step_deadline = min(deadline, puback_at + 0.6)
                else:
                    step_deadline = deadline

                pkt = await self._read_next_packet(reader, buffer, step_deadline)
                if pkt is None:
                    if got_puback and not got_state_update and not sent_fallback_request:
                        sent_fallback_request = True
                        req_pkt = build_publish_packet(
                            cmd_topic,
                            json.dumps(
                                {
                                    "msg": "REQUEST-CURRENT-STATE",
                                    "time": mqtt_utc_timestamp(),
                                }
                            ),
                            qos=0,
                        )
                        writer.write(req_pkt)
                        await writer.drain()
                        continue
                    break

                if pkt.packet_type == MQTT_PACKET_PUBACK:
                    if len(pkt.payload) >= 2:
                        ack_id = (pkt.payload[0] << 8) | pkt.payload[1]
                        if ack_id == cmd_packet_id:
                            got_puback = True
                            if puback_at is None:
                                puback_at = time.monotonic()
                    continue

                if pkt.packet_type != MQTT_PACKET_PUBLISH:
                    continue

                pub = parse_publish_packet(pkt.flags, pkt.payload)
                if pub.qos == 1 and pub.packet_id is not None:
                    with suppress(OSError):
                        writer.write(build_puback_packet(pub.packet_id))
                        await writer.drain()

                try:
                    decoded_json = json.loads(pub.payload.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if not isinstance(decoded_json, dict):
                    continue

                msg_type = decoded_json.get("msg")
                if msg_type in {"CURRENT-STATE", "STATE-CHANGE"}:
                    state = apply_current_state_payload(decoded_json, state)
                    got_state_update = True
                elif msg_type == "ENVIRONMENTAL-CURRENT-SENSOR-DATA":
                    state = apply_environmental_payload(decoded_json, state)

            if not (got_puback or got_state_update):
                raise DysonLocalTimeoutError(
                    f"Command STATE-SET timed out on {self.host}:{self.port}"
                )
            return state
        finally:
            await self._close_writer(writer, send_disconnect=True)
