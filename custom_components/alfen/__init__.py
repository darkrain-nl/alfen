"""The Alfen integration."""

from functools import partial

from alfen_modbus import MODBUS_PORT, AlfenCharger
from modbus_connection import ModbusTcpParams

from homeassistant.components.modbus import async_get_unit
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError

from .const import DOMAIN
from .coordinator import AlfenConfigEntry, AlfenDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: AlfenConfigEntry) -> None:
    """Set up Alfen from a config entry."""
    # Units come from the shared link, released when the entry unloads.
    device = AlfenCharger(
        partial(
            async_get_unit,
            hass,
            entry,
            ModbusTcpParams(host=entry.data[CONF_HOST], port=MODBUS_PORT),
        )
    )
    coordinator = AlfenDataUpdateCoordinator(hass, entry, device)
    await coordinator.async_config_entry_first_refresh()
    if device.identity.serial_number != entry.unique_id:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="different_station"
        )

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(hass: HomeAssistant, entry: AlfenConfigEntry) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
