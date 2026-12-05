"""Test the Alfen sensor platform."""

from freezegun.api import FrozenDateTimeFactory
from modbus_connection import IllegalDataAddressError, ModbusTimeoutError
from modbus_connection.encode import encode_float32, encode_float64
from modbus_connection.mock import MockModbusConnection
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.alfen.coordinator import SCAN_INTERVAL
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the sensor platform."""
    return [Platform.SENSOR]


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensors(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
) -> None:
    """Test the sensors of a dual-socket station after a poll."""
    socket_1 = mock_connection.for_unit(1).holding
    for address, words in (
        (344, encode_float32(7360.0)),
        (374, encode_float64(123456.0)),
    ):
        for offset, word in enumerate(words):
            socket_1[address + offset] = word
    socket_1[1201] = int.from_bytes(b"B2")

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


@pytest.mark.usefixtures("mock_get_unit")
async def test_single_socket(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_connection: MockModbusConnection,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a single-socket station gets no second socket's sensors."""
    mock_connection.for_unit(200).holding[1105] = 1
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert (
        len(
            er.async_entries_for_config_entry(
                entity_registry, mock_config_entry.entry_id
            )
        )
        == 13
    )


async def test_failed_socket_is_unavailable(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test a failed socket goes unavailable and is logged once each way."""
    mock_connection.for_unit(2).fail_requests(ModbusTimeoutError("no answer"))
    for _ in range(2):
        freezer.tick(SCAN_INTERVAL)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get("sensor.alf_1000_socket_2_power").state == (
        STATE_UNAVAILABLE
    )
    assert caplog.text.count("socket 2 failed to refresh") == 1

    mock_connection.for_unit(2).fail_requests(None)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert caplog.text.count("is available again") == 1


async def test_failed_station_status_is_unavailable(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test a failed station status takes only the station sensors down."""
    mock_connection.for_unit(200).fail_requests(IllegalDataAddressError())
    for _ in range(2):
        freezer.tick(SCAN_INTERVAL)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get("sensor.alf_1000_board_temperature").state == (
        STATE_UNAVAILABLE
    )
    assert hass.states.get("sensor.alf_1000_socket_1_power").state != (
        STATE_UNAVAILABLE
    )
    assert caplog.text.count("the station status failed to refresh") == 1

    mock_connection.for_unit(200).fail_requests(None)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get("sensor.alf_1000_board_temperature").state != (
        STATE_UNAVAILABLE
    )


async def test_unknown_mode_3_state(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
) -> None:
    """Test a Mode 3 code outside the map reads as unknown."""
    mock_connection.for_unit(1).holding[1201] = int.from_bytes(b"X9")

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get("sensor.alf_1000_socket_1_mode_3_state").state == (
        STATE_UNKNOWN
    )
