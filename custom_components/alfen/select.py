"""Support for Alfen selects."""

from typing import override

from alfen_modbus import ChargingPhases, Socket
from modbus_connection import ModbusError

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import AlfenConfigEntry, AlfenDataUpdateCoordinator
from .entity import AlfenSocketEntity

PARALLEL_UPDATES = 1

CHARGING_PHASES = SelectEntityDescription(
    key="charging_phases",
    translation_key="charging_phases",
    options=[phases.name.lower() for phases in ChargingPhases],
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlfenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alfen selects based on a config entry."""
    async_add_entities(
        AlfenChargingPhases(entry.runtime_data, socket)
        for socket in entry.runtime_data.device.sockets
    )


class AlfenChargingPhases(AlfenSocketEntity, SelectEntity):
    """Whether a socket charges on one phase or three."""

    def __init__(self, coordinator: AlfenDataUpdateCoordinator, socket: Socket) -> None:
        """Initialize the select."""
        super().__init__(coordinator, socket, CHARGING_PHASES.key)
        self.entity_description = CHARGING_PHASES

    @property
    @override
    def current_option(self) -> str | None:
        """The phases the station reads back."""
        phases = self._socket.status.charging_phases
        return None if phases is None else phases.name.lower()

    @override
    async def async_select_option(self, option: str) -> None:
        """Switch the socket to one- or three-phase charging."""
        try:
            await self._socket.status.async_write_charging_phases(
                ChargingPhases[option.upper()]
            )
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="charging_phases_write_failed",
            ) from err
        # Read it back, so the state is what the station took.
        await self.coordinator.async_request_refresh()
