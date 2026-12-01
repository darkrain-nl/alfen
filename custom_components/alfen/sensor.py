"""Support for Alfen sensors."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import override

from alfen_modbus import Mode3State, Socket

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import AlfenConfigEntry, AlfenDataUpdateCoordinator
from .entity import AlfenSocketEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AlfenSocketSensorEntityDescription(SensorEntityDescription):
    """Describe an Alfen socket sensor."""

    value_fn: Callable[[Socket], StateType]


SOCKET_SENSORS: tuple[AlfenSocketSensorEntityDescription, ...] = (
    AlfenSocketSensorEntityDescription(
        key="real_power",
        translation_key="real_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda socket: socket.meter.real_power_sum,
    ),
    AlfenSocketSensorEntityDescription(
        key="energy_delivered",
        translation_key="energy_delivered",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda socket: socket.meter.real_energy_delivered_sum,
    ),
    AlfenSocketSensorEntityDescription(
        key="mode_3_state",
        translation_key="mode_3_state",
        device_class=SensorDeviceClass.ENUM,
        options=[state.lower() for state in Mode3State],
        value_fn=lambda socket: (
            None
            if socket.status.mode_3_state is None
            else socket.status.mode_3_state.lower()
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlfenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alfen sensors based on a config entry."""
    async_add_entities(
        AlfenSocketSensor(entry.runtime_data, socket, description)
        for socket in entry.runtime_data.device.sockets
        for description in SOCKET_SENSORS
    )


class AlfenSocketSensor(AlfenSocketEntity, SensorEntity):
    """Defines an Alfen socket sensor."""

    entity_description: AlfenSocketSensorEntityDescription

    def __init__(
        self,
        coordinator: AlfenDataUpdateCoordinator,
        socket: Socket,
        description: AlfenSocketSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, socket, description.key)
        self.entity_description = description

    @property
    @override
    def native_value(self) -> StateType:
        """Return the sensor value."""
        return self.entity_description.value_fn(self._socket)
