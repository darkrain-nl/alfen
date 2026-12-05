"""Common fixtures for the Alfen tests."""

from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager
from functools import partial
from unittest.mock import AsyncMock, MagicMock, patch

from modbus_connection import ModbusTcpParams
from modbus_connection.mock import MockModbusConnection, MockModbusUnit, WriteEvent
import pytest
from pytest_homeassistant.common import MockConfigEntry, load_json_object_fixture

from custom_components.alfen import PLATFORMS
from custom_components.alfen.const import DOMAIN
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from . import MOCK_NAME, MOCK_SERIAL, MOCK_USER_INPUT

VALIDITY_TIME = 60
# Each max current register and the remaining valid time it restarts.
VALID_TIMES = {1210: (1208,), 1417: (1423,), 1419: (1425,), 1421: (1427,)}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components."""


@pytest.fixture
def platforms() -> list[Platform]:
    """The platforms to set up; every one by default."""
    return PLATFORMS


@pytest.fixture(autouse=True)
def mock_platforms(platforms: list[Platform]) -> Generator[None]:
    """Set up only the platforms under test."""
    with patch("custom_components.alfen.PLATFORMS", platforms):
        yield


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry."""
    with patch(
        "custom_components.alfen.async_setup_entry",
        new_callable=AsyncMock,
        return_value=None,
    ) as mock_setup_entry:
        yield mock_setup_entry


@pytest.fixture
def station_fixture() -> str:
    """The station dump to load; a synthetic dual-socket one by default."""
    return "station.json"


@pytest.fixture
def mock_connection(station_fixture: str) -> MockModbusConnection:
    """A station on a mock Modbus connection."""
    connection = MockModbusConnection()
    for unit_id, raw in load_json_object_fixture(station_fixture, DOMAIN).items():
        unit = connection.for_unit(int(unit_id))
        unit.load_raw(raw)
        unit.on_write(partial(_restart_valid_time, unit))
    return connection


def _restart_valid_time(unit: MockModbusUnit, event: WriteEvent) -> None:
    """Restart the validity timer of each max current written."""
    for address in VALID_TIMES.get(event.address, ()):
        unit.holding[address] = 0
        unit.holding[address + 1] = VALIDITY_TIME


@pytest.fixture
def mock_get_unit(mock_connection: MockModbusConnection) -> Generator[MagicMock]:
    """Hand the integration units on the mock connection."""
    with patch(
        "custom_components.alfen.async_get_unit",
        side_effect=lambda hass, entry, params, unit_id: mock_connection.for_unit(
            unit_id
        ),
    ) as mock_get_unit:
        yield mock_get_unit


@pytest.fixture
def mock_temporary_unit(
    mock_connection: MockModbusConnection,
) -> Generator[MagicMock]:
    """Hand the config flow a unit on the mock connection."""

    @asynccontextmanager
    async def _get_unit(
        hass: HomeAssistant, params: ModbusTcpParams, unit_id: int
    ) -> AsyncIterator[MockModbusUnit]:
        yield mock_connection.for_unit(unit_id)

    with patch(
        "custom_components.alfen.config_flow.async_get_temporary_unit",
        side_effect=_get_unit,
    ) as mock_temporary_unit:
        yield mock_temporary_unit


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Mock an Alfen config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=MOCK_SERIAL,
        data=MOCK_USER_INPUT,
        title=MOCK_NAME,
    )


@pytest.fixture
async def init_integration(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_get_unit: MagicMock,
) -> MockConfigEntry:
    """Set up the Alfen integration for testing."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    return mock_config_entry
