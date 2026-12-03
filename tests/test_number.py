"""Test the Alfen number platform."""

from freezegun.api import FrozenDateTimeFactory
from modbus_connection import IllegalDataAddressError
from modbus_connection.encode import encode_float32
from modbus_connection.mock import MockModbusConnection, WriteEvent
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.alfen.coordinator import SCAN_INTERVAL
from homeassistant.components.number import (
    DOMAIN as NUMBER_DOMAIN,
    NumberService,
    NumberServiceArgument,
)
from homeassistant.const import STATE_UNAVAILABLE, Platform, TargetKey
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

SOCKET_1 = "number.alf_1000_socket_1_max_current"
SCN_L1 = "number.alf_1000_smart_charging_network_l1_max_current"
SCN_L2 = "number.alf_1000_smart_charging_network_l2_max_current"


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the number platform."""
    return [Platform.NUMBER]


@pytest.fixture
def socket_1_writes(mock_connection: MockModbusConnection) -> list[WriteEvent]:
    """Record every write to socket 1."""
    writes: list[WriteEvent] = []
    mock_connection.for_unit(1).on_write(writes.append)
    return writes


@pytest.fixture
def station_writes(mock_connection: MockModbusConnection) -> list[WriteEvent]:
    """Record every write to the station unit."""
    writes: list[WriteEvent] = []
    mock_connection.for_unit(200).on_write(writes.append)
    return writes


async def _set(hass: HomeAssistant, entity_id: str, value: float) -> None:
    await hass.services.async_call(
        NUMBER_DOMAIN,
        NumberService.SET_VALUE,
        {TargetKey.ENTITY_ID: entity_id, NumberServiceArgument.VALUE: value},
        blocking=True,
    )


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_numbers(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
) -> None:
    """Test the numbers of a dual-socket station after a poll."""
    socket_1 = mock_connection.for_unit(1).holding
    for offset, word in enumerate(encode_float32(13.0)):
        socket_1[1210 + offset] = word

    await _poll(hass, freezer)

    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


@pytest.mark.usefixtures("init_integration")
async def test_hold_socket_max_current(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    socket_1_writes: list[WriteEvent],
) -> None:
    """Test a set max current is written once and resent before it lapses."""
    await _set(hass, SOCKET_1, 16)

    assert [(w.address, w.values) for w in socket_1_writes] == [
        (1210, encode_float32(16.0))
    ]
    assert hass.states.get(SOCKET_1).state == "16.0"

    # The same value again writes nothing.
    await _set(hass, SOCKET_1, 16)
    await _poll(hass, freezer)
    assert len(socket_1_writes) == 1

    # With little time left, the next poll resends it.
    mock_connection.for_unit(1).holding[1209] = 15
    await _poll(hass, freezer)
    assert len(socket_1_writes) == 2


@pytest.mark.usefixtures("init_integration")
async def test_socket_max_current_taken_over(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    socket_1_writes: list[WriteEvent],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test another client's max current wins, with one warning."""
    await _set(hass, SOCKET_1, 16)

    # Another client writes 10 A, which restarts the timer too.
    socket_1 = mock_connection.for_unit(1).holding
    for offset, word in enumerate(encode_float32(10.0)):
        socket_1[1210 + offset] = word
    await _poll(hass, freezer)

    assert hass.states.get(SOCKET_1).state == "10.0"
    assert caplog.text.count("changed the max current of socket 1") == 1

    # The hold is gone, so a lapse is not resent.
    socket_1[1209] = 0
    await _poll(hass, freezer)
    assert len(socket_1_writes) == 1


@pytest.mark.usefixtures("init_integration")
async def test_invalid_max_current(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    socket_1_writes: list[WriteEvent],
) -> None:
    """Test a max current between 0 and 6 A is refused and not held."""
    with pytest.raises(ServiceValidationError) as err:
        await _set(hass, SOCKET_1, 3)
    assert err.value.translation_key == "invalid_max_current"

    await _poll(hass, freezer)
    assert hass.states.get(SOCKET_1).state == "16.0"
    assert socket_1_writes == []


@pytest.mark.usefixtures("init_integration")
async def test_write_failed(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    socket_1_writes: list[WriteEvent],
) -> None:
    """Test a refused write raises, and the next poll sends it again."""
    mock_connection.for_unit(1).fail_write(1210, IllegalDataAddressError())
    with pytest.raises(HomeAssistantError) as err:
        await _set(hass, SOCKET_1, 16)
    assert err.value.translation_key == "write_failed"

    mock_connection.for_unit(1).fail_write(1210, None)
    await _poll(hass, freezer)
    assert [(w.address, w.values) for w in socket_1_writes] == [
        (1210, encode_float32(16.0))
    ]


@pytest.mark.usefixtures("init_integration")
async def test_resend_failed(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test a failing resend warns once, and its recovery is logged."""
    await _set(hass, SOCKET_1, 16)
    socket_1 = mock_connection.for_unit(1)
    socket_1.fail_write(1210, IllegalDataAddressError())

    for _ in range(2):
        socket_1.holding[1209] = 15
        await _poll(hass, freezer)
    assert caplog.text.count("resending the max current of socket 1 failed") == 1
    assert hass.states.get(SOCKET_1).state == "16.0"

    socket_1.fail_write(1210, None)
    await _poll(hass, freezer)
    assert caplog.text.count("the max current of socket 1 is sent again") == 1


@pytest.mark.usefixtures("init_integration")
async def test_hold_scn_phase(
    hass: HomeAssistant,
    station_writes: list[WriteEvent],
) -> None:
    """Test each phase is written and held on its own."""
    await _set(hass, SCN_L2, 13)
    await _set(hass, SCN_L1, 18)

    assert [(w.address, w.values) for w in station_writes] == [
        (1419, encode_float32(13.0)),
        (1417, encode_float32(18.0)),
    ]
    assert hass.states.get(SCN_L1).state == "18.0"
    assert hass.states.get(SCN_L2).state == "13.0"


@pytest.mark.usefixtures("init_integration")
async def test_scn_taken_over(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test another client's SCN max current is logged by name."""
    await _set(hass, SCN_L1, 16)

    station = mock_connection.for_unit(200).holding
    for offset, word in enumerate(encode_float32(10.0)):
        station[1417 + offset] = word
    await _poll(hass, freezer)

    assert "changed the max current of the Smart Charging Network" in caplog.text


async def test_scn_unavailable(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
) -> None:
    """Test the SCN numbers go unavailable when its read fails."""
    mock_connection.for_unit(200).fail_read(1400, IllegalDataAddressError())
    await _poll(hass, freezer)

    assert hass.states.get(SCN_L1).state == STATE_UNAVAILABLE
    assert hass.states.get(SOCKET_1).state != STATE_UNAVAILABLE


@pytest.mark.usefixtures("mock_get_unit")
async def test_scn_refused(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_connection: MockModbusConnection,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a station refusing the SCN gets only the socket numbers."""
    mock_connection.for_unit(200).fail_read(1400, IllegalDataAddressError())
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert sorted(
        entry.entity_id
        for entry in er.async_entries_for_config_entry(
            entity_registry, mock_config_entry.entry_id
        )
    ) == [SOCKET_1, "number.alf_1000_socket_2_max_current"]
