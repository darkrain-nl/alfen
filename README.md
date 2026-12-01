# Alfen

Home Assistant integration for Alfen EV charging stations on the NG9xx
platform (Eve Single, Eve Double and Eve Single Pro-line) over Modbus TCP,
built on [alfen-modbus](https://github.com/darkrain-nl/alfen-modbus).

> Alpha. The register map has not been fully checked against a live
> station yet; entities and options may still change.

## What it provides

Per socket the station has:

- Sensors: real power, energy delivered and the Mode 3 state.
- Number: the maximum charging current.
- Select: the number of charging phases.

Per phase, when the station serves the Smart Charging Network block: a
number for that phase's maximum current.

The station is found automatically on the network through zeroconf once
the integration is installed, or can be added by host.

## Requirements

- Home Assistant 2026.12 or newer.
- Modbus TCP switched on in ACE Service Installer: Active Load Balancing
  licensed and enabled with "Energy Management System" as its data
  source, plus "Allow reading" and, for the controls, "Allow writing
  maximum currents". Both are off by default.

The station accepts only two Modbus TCP clients at a time. The
integration shares one connection through Home Assistant's Modbus
connection, so it takes a single slot.

## Installation

Add this repository to HACS as a custom repository of type
"Integration", install **Alfen**, restart Home Assistant and add the
integration from **Settings > Devices & services**.

Manual install: copy `custom_components/alfen` into your configuration
directory's `custom_components` folder and restart.

## Development

```shell
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
