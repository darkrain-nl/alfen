"""Diagnostics support for Alfen."""

from typing import Any

from alfen_modbus import Phase
from modbus_connection import ModbusError

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import AlfenConfigEntry

TO_REDACT = {CONF_HOST, "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AlfenConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    device = entry.runtime_data.device
    raw = read_error = None
    try:
        raw = await device.async_read_raw(redact_serial=True)
    except ModbusError as err:
        read_error = type(err).__name__

    return {
        "config_entry": async_redact_data(entry.as_dict(), TO_REDACT),
        # Holds live only in memory, so no register shows them.
        "held_max_current": {
            "sockets": {
                socket.number: socket.status.held_max_current
                for socket in device.sockets
            },
            "scn": None
            if (scn := device.scn) is None
            else {phase.name: scn.held_max_current(phase) for phase in Phase},
        },
        "read_error": read_error,
        "raw": raw,
    }
