"""Test the Alfen diagnostics."""

from alfen_modbus import Phase
from modbus_connection import IllegalDataValueError, ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator
from syrupy.assertion import SnapshotAssertion
from syrupy.filters import props

from custom_components.alfen.const import DOMAIN
from homeassistant.core import HomeAssistant

from . import MOCK_USER_INPUT


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Test the diagnostics of a dual-socket station with held currents."""
    device = init_integration.runtime_data.device
    await device.sockets[0].status.async_hold_max_current(10)
    await device.scn.async_hold_max_current(Phase.L2, 20)

    assert await get_diagnostics_for_config_entry(
        hass, hass_client, init_integration
    ) == snapshot(exclude=props("created_at", "entry_id", "modified_at"))


@pytest.mark.parametrize("station_fixture", ["station_single.json"])
@pytest.mark.usefixtures("mock_get_unit")
async def test_diagnostics_real_station(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_connection: MockModbusConnection,
) -> None:
    """Test a real station's dump leaves out its serial and the SCN."""
    mock_connection.for_unit(200).fail_read(1400, IllegalDataValueError())
    entry = MockConfigEntry(domain=DOMAIN, unique_id="ACE0487581", data=MOCK_USER_INPUT)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    station = diagnostics["raw"]["200"]["holding"]
    assert "100" in station
    assert not set(map(str, range(157, 168))) & set(station)
    assert "1400" not in station
    assert list(diagnostics["raw"]) == ["200", "1"]
    assert diagnostics["held_max_current"] == {"sockets": {"1": None}, "scn": None}


async def test_diagnostics_read_error(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_connection: MockModbusConnection,
    init_integration: MockConfigEntry,
) -> None:
    """Test a station that stops answering still gives diagnostics."""
    mock_connection.for_unit(200).fail_requests(ModbusTimeoutError("no answer"))

    diagnostics = await get_diagnostics_for_config_entry(
        hass, hass_client, init_integration
    )

    assert diagnostics["read_error"] == "ModbusTimeoutError"
    assert diagnostics["raw"] is None
