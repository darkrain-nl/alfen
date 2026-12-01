"""Support for Alfen numbers."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import override

from alfen_modbus import MIN_CHARGING_CURRENT, Phase, SmartChargingNetwork, Socket
from modbus_connection import ModbusError

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
)
from homeassistant.const import UnitOfElectricCurrent
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import AlfenConfigEntry, AlfenDataUpdateCoordinator
from .entity import AlfenEntity, AlfenSocketEntity

PARALLEL_UPDATES = 1

# Type 2 caps a socket at 32 A per phase.
MAX_CURRENT = 32.0

SOCKET_MAX_CURRENT = NumberEntityDescription(
    key="max_current",
    translation_key="max_current",
    device_class=NumberDeviceClass.CURRENT,
    native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    native_min_value=0,
    native_max_value=MAX_CURRENT,
    native_step=0.1,
)


@dataclass(frozen=True, kw_only=True)
class AlfenScnNumberEntityDescription(NumberEntityDescription):
    """Describe the max current of one Smart Charging Network phase."""

    phase: Phase
    value_fn: Callable[[SmartChargingNetwork], float | None]


SCN_MAX_CURRENTS: tuple[AlfenScnNumberEntityDescription, ...] = tuple(
    AlfenScnNumberEntityDescription(
        key=f"scn_max_current_{phase.name.lower()}",
        translation_key=f"scn_max_current_{phase.name.lower()}",
        device_class=NumberDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        native_min_value=0,
        native_max_value=MAX_CURRENT,
        native_step=0.1,
        phase=phase,
        value_fn=value_fn,
    )
    for phase, value_fn in (
        (Phase.L1, lambda scn: scn.max_current_l1),
        (Phase.L2, lambda scn: scn.max_current_l2),
        (Phase.L3, lambda scn: scn.max_current_l3),
    )
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlfenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alfen numbers based on a config entry."""
    coordinator = entry.runtime_data
    entities: list[NumberEntity] = [
        AlfenSocketMaxCurrent(coordinator, socket)
        for socket in coordinator.device.sockets
    ]
    if (scn := coordinator.device.scn) is not None:
        entities.extend(
            AlfenScnMaxCurrent(coordinator, scn, description)
            for description in SCN_MAX_CURRENTS
        )
    async_add_entities(entities)


async def _async_hold(write: Awaitable[None]) -> None:
    """Run a hold write, turning its errors into Home Assistant errors."""
    try:
        await write
    except ValueError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_max_current",
            translation_placeholders={"min": f"{MIN_CHARGING_CURRENT:g}"},
        ) from err
    except ModbusError as err:
        # The library keeps the hold, so the next poll sends it again.
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="write_failed",
        ) from err


class AlfenSocketMaxCurrent(AlfenSocketEntity, NumberEntity):
    """The max current of one socket, held in force while set."""

    def __init__(self, coordinator: AlfenDataUpdateCoordinator, socket: Socket) -> None:
        """Initialize the number."""
        super().__init__(coordinator, socket, SOCKET_MAX_CURRENT.key)
        self.entity_description = SOCKET_MAX_CURRENT

    @property
    @override
    def native_value(self) -> float | None:
        """The max current the station reads back."""
        return self._socket.status.max_current

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Hold the max current; the library resends it before it lapses."""
        await _async_hold(self._socket.status.async_hold_max_current(value))
        self.async_write_ha_state()


class AlfenScnMaxCurrent(AlfenEntity, NumberEntity):
    """The max current of one Smart Charging Network phase."""

    entity_description: AlfenScnNumberEntityDescription

    def __init__(
        self,
        coordinator: AlfenDataUpdateCoordinator,
        scn: SmartChargingNetwork,
        description: AlfenScnNumberEntityDescription,
    ) -> None:
        """Initialize the number."""
        super().__init__(coordinator, description.key)
        self._scn = scn
        self.entity_description = description

    @property
    @override
    def available(self) -> bool:
        """Whether the Smart Charging Network answered the last poll."""
        return super().available and self._scn in self.coordinator.data.updated

    @property
    @override
    def native_value(self) -> float | None:
        """The max current the station reads back for this phase."""
        return self.entity_description.value_fn(self._scn)

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Hold this phase's max current; the others are held apart."""
        await _async_hold(
            self._scn.async_hold_max_current(self.entity_description.phase, value)
        )
        self.async_write_ha_state()
