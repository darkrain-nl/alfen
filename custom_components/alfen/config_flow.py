"""Config flow for Alfen devices."""

import logging
import re
from typing import Any, override

from alfen_modbus import MODBUS_PORT, STATION_UNIT, StationIdentity
from modbus_connection import ModbusError, ModbusTcpParams
import probatio

from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import TextSelector
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import DEFAULT_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = probatio.Schema({probatio.Required(CONF_HOST): TextSelector()})

# The mDNS record names model and serial, as ng910-60127-ace0487581.
SERIAL_IN_RECORD = re.compile(r"\bACE\d+\b", re.IGNORECASE)


def _serial_from_record(discovery_info: ZeroconfServiceInfo) -> str | None:
    """Find the serial number in an mDNS record, without connecting."""
    for text in (discovery_info.name, *map(str, discovery_info.properties.values())):
        if match := SERIAL_IN_RECORD.search(text):
            return match.group().upper()
    return None


async def _async_identify(
    hass: HomeAssistant, user_input: dict[str, Any]
) -> StationIdentity:
    """Read the identity of the station at an address, or raise."""
    async with async_get_temporary_unit(
        hass,
        ModbusTcpParams(host=user_input[CONF_HOST], port=MODBUS_PORT),
        STATION_UNIT,
    ) as unit:
        return await StationIdentity.async_detect(unit)


class AlfenConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Alfen."""

    VERSION = 1

    _host: str
    _title: str

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initialized by the user."""
        errors: dict[str, str] = {}
        if (
            user_input is not None
            and (identity := await self._async_probe(user_input, errors)) is not None
        ):
            if not identity.serial_number:
                return self.async_abort(reason="no_serial_number")
            await self.async_set_unique_id(identity.serial_number)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=identity.name or DEFAULT_NAME, data=user_input
            )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of an Alfen station."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()
        if (
            user_input is not None
            and (identity := await self._async_probe(user_input, errors)) is not None
        ):
            await self.async_set_unique_id(identity.serial_number)
            self._abort_if_unique_id_mismatch(reason="different_station")
            return self.async_update_reload_and_abort(
                reconfigure_entry, data_updates=user_input
            )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input or reconfigure_entry.data
            ),
            errors=errors,
        )

    async def _async_probe(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> StationIdentity | None:
        """Read the station's identity, or record why that failed."""
        try:
            return await _async_identify(self.hass, user_input)
        except ModbusError, HomeAssistantError:
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected exception")
            errors["base"] = "unknown"
        return None

    @override
    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a station found over mDNS."""
        self._host = discovery_info.host
        # A known station at a new address only needs its host updated.
        if serial := _serial_from_record(discovery_info):
            await self.async_set_unique_id(serial)
            self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        # The station answers mDNS without Modbus, so check Modbus answers.
        try:
            identity = await _async_identify(self.hass, {CONF_HOST: self._host})
        except ModbusError, HomeAssistantError:
            return self.async_abort(reason="cannot_connect")
        if not identity.serial_number:
            return self.async_abort(reason="no_serial_number")
        # Modbus is authoritative, in case the record named it differently.
        await self.async_set_unique_id(identity.serial_number)
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        self._title = identity.name or DEFAULT_NAME
        self.context["title_placeholders"] = {"name": self._title}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm setting up a discovered station."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._title, data={CONF_HOST: self._host}
            )
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={"name": self._title, "host": self._host},
        )
