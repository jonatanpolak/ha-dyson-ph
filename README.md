# Dyson Purifier & Humidifier for Home Assistant

[![Validate](https://github.com/jonatanpolak/ha-dyson-ph/actions/workflows/validate.yaml/badge.svg)](https://github.com/jonatanpolak/ha-dyson-ph/actions/workflows/validate.yaml)

Modern, zero-dependency Home Assistant custom integration for local MQTT control of Dyson Purifier Humidify+Cool (`PH01`, `PH02`, `PH03`, `PH04` / `358K`) and compatible Wi-Fi Dyson purifiers over LAN (TCP port `1883`), built for Home Assistant `2026.1+` with zero deprecation warnings.

## Features

- **100% local LAN communication (no cloud required)** via pure-Python async MQTT 3.1 (`MQIsdp`) & 3.1.1 (`MQTT`) with clean session teardown (`DISCONNECT`) so the purifier's embedded broker never leaks TCP sockets.
- **Full Purifier & Humidifier control:**
  - `fan`: Power, 10 discrete speed steps (`1..10`), `auto`/`manual` presets, oscillation toggle, airflow direction (`forward` = Front, `reverse` = Diffused).
  - `humidifier`: Power, target humidity (`30–70%`), `auto`/`normal` modes, live ambient humidity and `HumidifierAction` (`humidifying`, `idle`, `off`).
  - `select`: Oscillation mode (`Off`, `45°`, `90°`, `Breeze`, `Custom`), Airflow direction (`Front`, `Diffused`), Water hardness (`Soft`, `Medium`, `Hard`).
  - `switch`: Auto mode, Night mode, Continuous monitoring, Front airflow.
  - `number`: Sleep timer (`0–540 min`).
  - `button`: Reset HEPA filter life counter.
- **Full Air Quality & Diagnostic Sensors:**
  - Temperature (`°C`), Relative Humidity (`%`), PM2.5 (`μg/m³`), PM10 (`μg/m³`), VOC Index, NO2 Index, Formaldehyde / HCHO (`mg/m³`), qualitative Air Quality (`good`, `fair`, `poor`, `very_poor`), HEPA & Carbon filter remaining life (`%`), Deep clean countdown & remaining minutes, Error/Warning codes, and binary sensors (`fan_running`, `humidifying`, `deep_cleaning`, `error_active`, `warning_active`).
- **Services:** `dyson_ph.set_sleep_timer`, `dyson_ph.send_raw_state`.
- **Full UI configuration & translations:** English and Polish (`en`, `pl`), Reconfigure flow, Options flow (polling interval), and redacted Diagnostics.

## Installation

### Home Assistant Marketplace / HACS (Custom Repository)

1. Open **Settings -> Marketplace** (or **HACS -> Integrations**).
2. Add custom repository `https://github.com/jonatanpolak/ha-dyson-ph` with category **Integration**.
3. Install **Dyson Purifier & Humidifier (Local)** and restart Home Assistant.
4. Go to **Settings -> Devices & Services -> Add Integration -> Dyson Purifier & Humidifier**.

### Manual Installation

Copy `custom_components/dyson_ph` into `<config>/custom_components/dyson_ph` and restart Home Assistant.

## Configuration

| Field | Example | Description |
| --- | --- | --- |
| Host IP address | `192.0.2.10` | Local IP address of the Dyson device |
| Serial number | `XXX-XX-XXXXXXXX` | Serial number printed on the device/box (MQTT username) |
| Local MQTT password | `<local-mqtt-password>` | Local MQTT password retrieved from label or MyDyson cloud |
| Product type prefix | `358K` | Model family prefix (auto-probed if another Dyson prefix matches) |
| MQTT port | `1883` | Local MQTT broker port |

## Service Examples

```yaml
action: dyson_ph.set_sleep_timer
data:
  minutes: 60
```

```yaml
action: dyson_ph.send_raw_state
data:
  fields:
    nmod: "ON"
    fpwr: "ON"
```
