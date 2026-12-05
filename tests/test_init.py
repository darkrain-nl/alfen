"""Test the Alfen integration setup."""

import logging

from freezegun.api import FrozenDateTimeFactory
from modbus_connection import (
    IllegalDataAddressError,
    IllegalDataValueError,
    ModbusConnectionError,
    ModbusError,
    ModbusTimeoutError,
)
from modbus_connection.mock import MockModbusConnection
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.alfen import PLATFORMS
from custom_components.alfen.const import DOMAIN
from custom_components.alfen.coordinator import SCAN_INTERVAL
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from . import MOCK_SERIAL, MOCK_USER_INPUT


async def test_setup_and_unload_entry(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Test a config entry sets up and unloads."""
    assert init_integration.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(init_integration.entry_id)
    await hass.async_block_till_done()

    assert init_integration.state is ConfigEntryState.NOT_LOADED


async def test_device_info(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    init_integration: MockConfigEntry,
) -> None:
    """Test the station is registered under its serial number."""
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_SERIAL), init_integration.entry_id
    )

    assert device is not None
    assert device.manufacturer == "Alfen B.V."
    assert device.model == "NG920"
    assert device.sw_version == "6.4.0-4210"
    assert device.serial_number == MOCK_SERIAL


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ModbusTimeoutError("no answer"), "The charging station is not reachable"),
        (
            IllegalDataAddressError(),
            "The charging station answered with a Modbus error",
        ),
    ],
)
@pytest.mark.usefixtures("mock_get_unit")
async def test_setup_retry(
    hass: HomeAssistant,
    mock_connection: MockModbusConnection,
    mock_config_entry: MockConfigEntry,
    error: ModbusError,
    reason: str,
) -> None:
    """Test a station that fails the first poll is retried."""
    mock_connection.for_unit(200).fail_requests(error)
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_config_entry.reason == reason


@pytest.mark.usefixtures("mock_get_unit")
async def test_different_station(
    hass: HomeAssistant,
    mock_connection: MockModbusConnection,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test another station at the entry's address fails setup."""
    mock_connection.for_unit(200).holding[157] = int.from_bytes(b"XY")
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR


async def test_unreachable_station_logged_at_info(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test a station that stops answering is logged as unavailable."""
    mock_connection.for_unit(1).fail_requests(ModbusConnectionError("refused"))

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert [
        record.levelno
        for record in caplog.records
        if "The charging station is not reachable" in record.getMessage()
    ] == [logging.INFO]


async def test_no_component_answered(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test a poll where every component fails is logged as a failed update."""
    for unit_id in (1, 2, 200):
        mock_connection.for_unit(unit_id).fail_requests(IllegalDataAddressError())

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert "accepted the connection but answered nothing" in caplog.text


@pytest.mark.parametrize("platforms", [[platform] for platform in PLATFORMS])
@pytest.mark.parametrize("station_fixture", ["station_single.json"])
@pytest.mark.usefixtures("entity_registry_enabled_by_default", "mock_get_unit")
async def test_real_station(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    mock_connection: MockModbusConnection,
) -> None:
    """Test a dump of a real NG910 that refuses the SCN registers."""
    mock_connection.for_unit(200).fail_read(1400, IllegalDataValueError())
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="ACE0487581",
        data=MOCK_USER_INPUT,
        title="Laadpaal-1",
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    await snapshot_platform(hass, entity_registry, snapshot, entry.entry_id)
