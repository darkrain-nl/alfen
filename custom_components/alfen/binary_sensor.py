"""Support for Alfen binary sensors."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import override

from alfen_modbus import Socket, StationStatus

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AlfenConfigEntry, AlfenDataUpdateCoordinator
from .entity import AlfenSocketEntity, AlfenStationEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AlfenSocketBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describe an Alfen socket binary sensor."""

    value_fn: Callable[[Socket], bool | None]


@dataclass(frozen=True, kw_only=True)
class AlfenStationBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describe an Alfen station binary sensor."""

    value_fn: Callable[[StationStatus], bool | None]


SOCKET_BINARY_SENSORS: tuple[AlfenSocketBinarySensorEntityDescription, ...] = (
    AlfenSocketBinarySensorEntityDescription(
        key="operative",
        translation_key="operative",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda socket: socket.status.operative,
    ),
)

STATION_BINARY_SENSORS: tuple[AlfenStationBinarySensorEntityDescription, ...] = (
    AlfenStationBinarySensorEntityDescription(
        key="backoffice_connected",
        translation_key="backoffice_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.backoffice_connected,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlfenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alfen binary sensors based on a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        AlfenSocketBinarySensor(coordinator, socket, description)
        for socket in coordinator.device.sockets
        for description in SOCKET_BINARY_SENSORS
    )
    async_add_entities(
        AlfenStationBinarySensor(coordinator, description)
        for description in STATION_BINARY_SENSORS
    )


class AlfenSocketBinarySensor(AlfenSocketEntity, BinarySensorEntity):
    """Defines an Alfen socket binary sensor."""

    entity_description: AlfenSocketBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: AlfenDataUpdateCoordinator,
        socket: Socket,
        description: AlfenSocketBinarySensorEntityDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, socket, description.key)
        self.entity_description = description

    @property
    @override
    def is_on(self) -> bool | None:
        """Return the state of the binary sensor."""
        return self.entity_description.value_fn(self._socket)


class AlfenStationBinarySensor(AlfenStationEntity, BinarySensorEntity):
    """Defines an Alfen station binary sensor."""

    entity_description: AlfenStationBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: AlfenDataUpdateCoordinator,
        description: AlfenStationBinarySensorEntityDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    @override
    def is_on(self) -> bool | None:
        """Return the state of the binary sensor."""
        return self.entity_description.value_fn(self.coordinator.device.status)
