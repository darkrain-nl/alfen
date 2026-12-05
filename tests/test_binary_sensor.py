"""Test the Alfen binary sensor platform."""

from freezegun.api import FrozenDateTimeFactory
from modbus_connection.mock import MockModbusConnection
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.alfen.coordinator import SCAN_INTERVAL
from homeassistant.const import STATE_OFF, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the binary sensor platform."""
    return [Platform.BINARY_SENSOR]


async def test_binary_sensors(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Test the binary sensors of a dual-socket station."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


async def test_backoffice_and_socket_off(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
) -> None:
    """Test a lost backoffice and an inoperative socket read as off."""
    mock_connection.for_unit(200).holding[1104] = 0
    mock_connection.for_unit(1).holding[1200] = 0

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get("binary_sensor.alf_1000_backoffice_connection").state == (
        STATE_OFF
    )
    assert hass.states.get("binary_sensor.alf_1000_socket_1_operative").state == (
        STATE_OFF
    )
