"""Test the Alfen config flow."""

from dataclasses import replace
from ipaddress import ip_address
from unittest.mock import MagicMock

from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusConnection
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.alfen.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from . import MOCK_NAME, MOCK_SERIAL, MOCK_USER_INPUT

pytestmark = pytest.mark.usefixtures("mock_setup_entry", "mock_temporary_unit")

# Shaped like a real station's record, which is lowercase.
ZEROCONF_DISCOVERY = ZeroconfServiceInfo(
    ip_address=ip_address("192.168.1.60"),
    ip_addresses=[ip_address("192.168.1.60")],
    hostname="ng920-61001-ace0012345.local.",
    name="ng920-61001-ace0012345._alfen._tcp.local.",
    port=443,
    type="_alfen._tcp.local.",
    properties={"Identity": "ALF_1000", "FWVersion": "7.4.6-4416"},
)
# The same station, with its serial only in a TXT property.
SERIAL_IN_PROPERTY = replace(
    ZEROCONF_DISCOVERY,
    name="ALF_1000._alfen._tcp.local.",
    properties={"identifier": "ALF_1000", "serial": "ACE0012345"},
)
# The same station, with no serial in the record at all.
NO_SERIAL_IN_RECORD = replace(
    ZEROCONF_DISCOVERY, name="ALF_1000._alfen._tcp.local.", properties={}
)


async def test_user_flow(hass: HomeAssistant) -> None:
    """Test the user flow creates an entry named after the station."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], MOCK_USER_INPUT
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == MOCK_NAME
    assert result["data"] == MOCK_USER_INPUT
    assert result["result"].unique_id == MOCK_SERIAL


async def test_user_flow_unnamed_station(
    hass: HomeAssistant, mock_connection: MockModbusConnection
) -> None:
    """Test a station without a name gets the default title."""
    mock_connection.for_unit(200).holding.update(dict.fromkeys(range(100, 117), 0))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], MOCK_USER_INPUT
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Alfen"
    assert result["result"].unique_id == MOCK_SERIAL


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ModbusTimeoutError("no answer"), "cannot_connect"),
        (HomeAssistantError("in use"), "cannot_connect"),
        (RuntimeError("boom"), "unknown"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant,
    mock_connection: MockModbusConnection,
    error: Exception,
    reason: str,
) -> None:
    """Test a failed probe shows an error and the flow recovers."""
    mock_connection.for_unit(200).fail_requests(error)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], MOCK_USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}

    mock_connection.for_unit(200).fail_requests(None)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], MOCK_USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_no_serial_number(
    hass: HomeAssistant, mock_connection: MockModbusConnection
) -> None:
    """Test a station without a serial number aborts the flow."""
    mock_connection.for_unit(200).holding.update(dict.fromkeys(range(157, 168), 0))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], MOCK_USER_INPUT
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_serial_number"


async def test_user_flow_already_configured(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test a station that is already configured aborts the flow."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], MOCK_USER_INPUT
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    "discovery_info", [ZEROCONF_DISCOVERY, SERIAL_IN_PROPERTY, NO_SERIAL_IN_RECORD]
)
async def test_zeroconf_flow(
    hass: HomeAssistant, discovery_info: ZeroconfServiceInfo
) -> None:
    """Test a discovered station is confirmed and set up."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery_info
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"] == {
        "name": MOCK_NAME,
        "host": "192.168.1.60",
    }

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == MOCK_NAME
    assert result["data"] == {CONF_HOST: "192.168.1.60"}
    assert result["result"].unique_id == MOCK_SERIAL


async def test_zeroconf_updates_host(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_temporary_unit: MagicMock,
) -> None:
    """Test a known station at a new address updates the host unprobed."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=replace(ZEROCONF_DISCOVERY, ip_address=ip_address("192.168.1.61")),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data[CONF_HOST] == "192.168.1.61"
    mock_temporary_unit.assert_not_called()


async def test_zeroconf_updates_host_after_probe(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test a record without a serial still updates a known station's host."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=replace(NO_SERIAL_IN_RECORD, ip_address=ip_address("192.168.1.61")),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data[CONF_HOST] == "192.168.1.61"


@pytest.mark.parametrize(
    "error", [ModbusTimeoutError("no answer"), HomeAssistantError("in use")]
)
async def test_zeroconf_cannot_connect(
    hass: HomeAssistant, mock_connection: MockModbusConnection, error: Exception
) -> None:
    """Test a station that doesn't answer Modbus aborts discovery."""
    mock_connection.for_unit(200).fail_requests(error)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF_DISCOVERY
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_zeroconf_no_serial_number(
    hass: HomeAssistant, mock_connection: MockModbusConnection
) -> None:
    """Test a station without a serial number over Modbus aborts discovery."""
    mock_connection.for_unit(200).holding.update(dict.fromkeys(range(157, 168), 0))

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=NO_SERIAL_IN_RECORD
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_serial_number"


async def test_reconfigure_flow(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test the station's host can be changed."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.61"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data == {CONF_HOST: "192.168.1.61"}


async def test_reconfigure_flow_errors(
    hass: HomeAssistant,
    mock_connection: MockModbusConnection,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a failed probe shows an error and the reconfigure recovers."""
    mock_config_entry.add_to_hass(hass)
    mock_connection.for_unit(200).fail_requests(ModbusTimeoutError("no answer"))
    result = await mock_config_entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.61"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    mock_connection.for_unit(200).fail_requests(None)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.61"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"


async def test_reconfigure_different_station(
    hass: HomeAssistant,
    mock_connection: MockModbusConnection,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test another station at the new host aborts the reconfigure."""
    mock_config_entry.add_to_hass(hass)
    mock_connection.for_unit(200).holding[157] = int.from_bytes(b"XY")
    result = await mock_config_entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.61"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "different_station"
    assert mock_config_entry.data == MOCK_USER_INPUT
