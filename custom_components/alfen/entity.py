"""Base entities for Alfen devices."""

from typing import override

from alfen_modbus import Socket

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import AlfenDataUpdateCoordinator


class AlfenEntity(CoordinatorEntity[AlfenDataUpdateCoordinator]):
    """Defines a base Alfen entity."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AlfenDataUpdateCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.serial_number}_{key}"
        self._attr_device_info = coordinator.device_info


class AlfenSocketEntity(AlfenEntity):
    """Defines a base Alfen socket entity."""

    def __init__(
        self, coordinator: AlfenDataUpdateCoordinator, socket: Socket, key: str
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator, f"socket_{socket.number}_{key}")
        self._socket = socket
        self._attr_translation_placeholders = {"socket": str(socket.number)}

    @property
    @override
    def available(self) -> bool:
        """Whether this entity's socket answered the last poll."""
        return super().available and self._socket in self.coordinator.data.updated


class AlfenStationEntity(AlfenEntity):
    """Defines a base Alfen station entity."""

    @property
    @override
    def available(self) -> bool:
        """Whether the station status answered the last poll."""
        return (
            super().available
            and self.coordinator.device.status in self.coordinator.data.updated
        )
