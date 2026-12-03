"""Test the Alfen select platform."""

from freezegun.api import FrozenDateTimeFactory
from modbus_connection import IllegalDataAddressError
from modbus_connection.mock import MockModbusConnection, WriteEvent
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.alfen.coordinator import SCAN_INTERVAL
from homeassistant.components.select import (
    DOMAIN as SELECT_DOMAIN,
    SelectService,
    SelectServiceArgument,
)
from homeassistant.const import STATE_UNKNOWN, Platform, TargetKey
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

SOCKET_1 = "select.alf_1000_socket_1_charging_phases"


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the select platform."""
    return [Platform.SELECT]


async def _select(hass: HomeAssistant, option: str) -> None:
    await hass.services.async_call(
        SELECT_DOMAIN,
        SelectService.SELECT_OPTION,
        {TargetKey.ENTITY_ID: SOCKET_1, SelectServiceArgument.OPTION: option},
        blocking=True,
    )


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_selects(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
) -> None:
    """Test the selects of a dual-socket station after a poll."""
    mock_connection.for_unit(1).holding[1215] = 1

    await _poll(hass, freezer)

    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


@pytest.mark.usefixtures("init_integration")
async def test_select_charging_phases(
    hass: HomeAssistant, mock_connection: MockModbusConnection
) -> None:
    """Test selecting one phase writes it and shows what the station reads."""
    writes: list[WriteEvent] = []
    mock_connection.for_unit(1).on_write(writes.append)

    await _select(hass, "one")

    assert [(w.address, w.values) for w in writes] == [(1215, [1])]
    assert hass.states.get(SOCKET_1).state == "one"


@pytest.mark.usefixtures("init_integration")
async def test_select_write_failed(
    hass: HomeAssistant, mock_connection: MockModbusConnection
) -> None:
    """Test a refused write raises and leaves the state as it was."""
    mock_connection.for_unit(1).fail_write(1215, IllegalDataAddressError())

    with pytest.raises(HomeAssistantError) as err:
        await _select(hass, "one")

    assert err.value.translation_key == "charging_phases_write_failed"
    assert hass.states.get(SOCKET_1).state == "three"


@pytest.mark.usefixtures("init_integration")
async def test_unknown_charging_phases(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
) -> None:
    """Test a value outside 1 or 3 reads as unknown."""
    mock_connection.for_unit(1).holding[1215] = 2

    await _poll(hass, freezer)

    assert hass.states.get(SOCKET_1).state == STATE_UNKNOWN
