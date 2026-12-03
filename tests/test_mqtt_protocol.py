"""Tests for Dyson Purifier & Humidifier MQTT protocol and state parser."""

from __future__ import annotations

from pathlib import Path
import sys
import types
import unittest


def _install_ha_stub() -> None:
    """Provide minimal package stub so mqtt_protocol can be imported without homeassistant."""
    pkg_root = Path(__file__).resolve().parents[1] / "custom_components"
    if "custom_components" not in sys.modules:
        cc = types.ModuleType("custom_components")
        cc.__path__ = [str(pkg_root)]
        sys.modules["custom_components"] = cc
    if "custom_components.dyson_ph" not in sys.modules:
        dp = types.ModuleType("custom_components.dyson_ph")
        dp.__path__ = [str(pkg_root / "dyson_ph")]
        sys.modules["custom_components.dyson_ph"] = dp


_install_ha_stub()

from custom_components.dyson_ph.mqtt_protocol import (  # noqa: E402
    MQTT_PACKET_CONNACK,
    MQTT_PACKET_CONNECT,
    MQTT_PACKET_PUBLISH,
    DysonMQTTProtocolError,
    DysonState,
    apply_current_state_payload,
    apply_environmental_payload,
    build_connect_packet,
    build_puback_packet,
    build_publish_packet,
    build_subscribe_packet,
    encode_remaining_length,
    parse_connack,
    parse_publish_packet,
    try_pop_packet,
)


class TestMqttCodec(unittest.TestCase):
    """Test pure-Python MQTT packet framing."""

    def test_remaining_length_roundtrip(self) -> None:
        for size in (0, 1, 127, 128, 16383, 16384, 2097151):
            encoded = encode_remaining_length(size)
            buf = bytearray([MQTT_PACKET_PUBLISH << 4]) + bytearray(encoded) + bytearray(b"x" * size)
            pkt = try_pop_packet(buf)
            self.assertIsNotNone(pkt)
            assert pkt is not None
            self.assertEqual(len(pkt.payload), size)
            self.assertEqual(len(buf), 0)

    def test_connect_packet_levels(self) -> None:
        pkt3 = build_connect_packet("cid", username="SERIAL", password="SECRET", protocol_level=3)
        self.assertEqual((pkt3[0] >> 4) & 0x0F, MQTT_PACKET_CONNECT)
        self.assertIn(b"MQIsdp", pkt3)

        pkt4 = build_connect_packet("cid", username="SERIAL", password="SECRET", protocol_level=4)
        self.assertIn(b"MQTT", pkt4)

    def test_publish_qos1_roundtrip(self) -> None:
        raw = build_publish_packet(
            "358K/SERIAL-001/command",
            '{"msg":"STATE-SET"}',
            qos=1,
            packet_id=42,
        )
        buf = bytearray(raw)
        pkt = try_pop_packet(buf)
        self.assertIsNotNone(pkt)
        assert pkt is not None
        pub = parse_publish_packet(pkt.flags, pkt.payload)
        self.assertEqual(pub.topic, "358K/SERIAL-001/command")
        self.assertEqual(pub.qos, 1)
        self.assertEqual(pub.packet_id, 42)
        self.assertEqual(pub.payload, b'{"msg":"STATE-SET"}')

    def test_subscribe_and_puback_framing(self) -> None:
        sub = build_subscribe_packet(7, ["358K/SERIAL/status/current"])
        self.assertEqual(sub[0], 0x82)
        ack = build_puback_packet(7)
        self.assertEqual(ack, b"\x40\x02\x00\x07")

    def test_connack_parsing(self) -> None:
        buf = bytearray([MQTT_PACKET_CONNACK << 4, 2, 0, 4])
        pkt = try_pop_packet(buf)
        self.assertIsNotNone(pkt)
        assert pkt is not None
        flags, rc, reason = parse_connack(pkt.payload)
        self.assertEqual(flags, 0)
        self.assertEqual(rc, 4)
        self.assertIn("Password", reason)

    def test_partial_buffer_returns_none(self) -> None:
        raw = build_publish_packet("t/a", "hello")
        partial = bytearray(raw[:-2])
        self.assertIsNone(try_pop_packet(partial))
        partial.extend(raw[-2:])
        self.assertIsNotNone(try_pop_packet(partial))

    def test_invalid_qos_raises(self) -> None:
        with self.assertRaises(DysonMQTTProtocolError):
            parse_publish_packet(0x06, b"\x00\x01a")


class TestDysonStateParsing(unittest.TestCase):
    """Test Dyson PH04 state and environmental payload normalization."""

    def test_parse_ph04_current_state_and_env(self) -> None:
        current_state = {
            "msg": "CURRENT-STATE",
            "rssi": "-45",
            "channel": "132",
            "product-state": {
                "fpwr": "ON",
                "auto": "ON",
                "oson": "ON",
                "nmod": "OFF",
                "rhtm": "ON",
                "fnst": "FAN",
                "ercd": "NONE",
                "wacd": "NONE",
                "fnsp": "0004",
                "cflr": "INV",
                "hflr": "0078",
                "sltm": "OFF",
                "ancp": "BRZE",
                "hume": "HUMD",
                "haut": "ON",
                "humt": "0045",
                "rect": "0055",
                "msta": "HUMD",
                "clcr": "CLNO",
                "cdrr": "0060",
                "cltr": "1667",
                "wath": "2025",
                "fdir": "ON",
            },
        }
        env_data = {
            "msg": "ENVIRONMENTAL-CURRENT-SENSOR-DATA",
            "data": {
                "tact": "2942",
                "hact": "0048",
                "pm25": "0007",
                "p25r": "0008",
                "pm10": "0004",
                "p10r": "0009",
                "va10": "0012",
                "noxl": "0002",
                "hchr": "0003",
                "sltm": "0030",
            },
        }

        state = apply_current_state_payload(current_state, DysonState())
        state = apply_environmental_payload(env_data, state)

        self.assertTrue(state.power_on)
        self.assertTrue(state.fan_running)
        self.assertTrue(state.auto_mode)
        self.assertEqual(state.fan_speed, 4)
        self.assertFalse(state.fan_speed_auto)
        self.assertTrue(state.oscillation_on)
        self.assertEqual(state.oscillation_mode, "breeze")
        self.assertTrue(state.humidification_enabled)
        self.assertTrue(state.humidification_auto)
        self.assertTrue(state.is_humidifying)
        self.assertEqual(state.target_humidity, 45)
        self.assertEqual(state.auto_target_humidity, 55)
        self.assertEqual(state.water_hardness, "soft")
        self.assertEqual(state.hepa_filter_life_pct, 78)
        self.assertIsNone(state.carbon_filter_life_pct)
        self.assertEqual(state.clean_time_until_next_h, 1667)
        self.assertEqual(state.clean_time_remaining_min, 60)
        self.assertEqual(state.sleep_timer_minutes, 30)
        self.assertFalse(state.has_error)
        self.assertFalse(state.has_warning)
        self.assertAlmostEqual(state.temperature_c or 0.0, 21.05, places=2)
        self.assertEqual(state.humidity_pct, 48)
        self.assertEqual(state.pm25_ug_m3, 8)
        self.assertEqual(state.pm10_ug_m3, 9)
        self.assertAlmostEqual(state.voc_index or 0.0, 1.2, places=2)
        self.assertAlmostEqual(state.no2_index or 0.0, 0.2, places=2)
        self.assertAlmostEqual(state.formaldehyde_mg_m3 or 0.0, 0.003, places=4)
        self.assertEqual(state.air_quality_level, "good")

    def test_state_change_array_values_and_sentinels(self) -> None:
        base = DysonState()
        state_change = {
            "msg": "STATE-CHANGE",
            "product-state": {
                "fpwr": ["OFF", "ON"],
                "fnsp": ["0002", "AUTO"],
                "oson": ["ON", "OFF"],
                "ancp": ["BRZE", "0090"],
                "ercd": ["NONE", "58C2"],
                "fdir": ["ON", "OFF"],
            },
        }
        env_init = {
            "msg": "ENVIRONMENTAL-CURRENT-SENSOR-DATA",
            "data": {
                "tact": "INIT",
                "p25r": "0040",
                "hact": "OFF",
            },
        }
        state = apply_current_state_payload(state_change, base)
        state = apply_environmental_payload(env_init, state)

        self.assertTrue(state.power_on)
        self.assertTrue(state.fan_speed_auto)
        self.assertFalse(state.oscillation_on)
        self.assertEqual(state.oscillation_mode, "off")
        self.assertEqual(state.airflow_direction, "diffused")
        self.assertTrue(state.has_error)
        self.assertEqual(state.error_code, "58C2")
        self.assertIsNone(state.temperature_c)
        self.assertEqual(state.sensor_statuses["tact"], "INIT")
        self.assertEqual(state.sensor_statuses["hact"], "OFF")
        self.assertEqual(state.air_quality_level, "poor")
