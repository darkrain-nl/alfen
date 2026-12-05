"""Support for Alfen sensors."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import override

from alfen_modbus import Mode3State, Socket, StationStatus

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import AlfenConfigEntry, AlfenDataUpdateCoordinator
from .entity import AlfenSocketEntity, AlfenStationEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AlfenSocketSensorEntityDescription(SensorEntityDescription):
    """Describe an Alfen socket sensor."""

    value_fn: Callable[[Socket], StateType]


@dataclass(frozen=True, kw_only=True)
class AlfenStationSensorEntityDescription(SensorEntityDescription):
    """Describe an Alfen station sensor."""

    value_fn: Callable[[StationStatus], StateType]


SOCKET_SENSORS: tuple[AlfenSocketSensorEntityDescription, ...] = (
    AlfenSocketSensorEntityDescription(
        key="real_power",
        translation_key="real_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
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
    AlfenSocketSensorEntityDescription(
        key="current_l1",
        translation_key="current_l1",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda socket: socket.meter.current_l1,
    ),
    AlfenSocketSensorEntityDescription(
        key="current_l2",
        translation_key="current_l2",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda socket: socket.meter.current_l2,
    ),
    AlfenSocketSensorEntityDescription(
        key="current_l3",
        translation_key="current_l3",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda socket: socket.meter.current_l3,
    ),
    AlfenSocketSensorEntityDescription(
        key="actual_max_current",
        translation_key="actual_max_current",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda socket: socket.status.actual_max_current,
    ),
    AlfenSocketSensorEntityDescription(
        key="safe_current",
        translation_key="safe_current",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda socket: socket.status.safe_current,
    ),
    AlfenSocketSensorEntityDescription(
        key="voltage_l1",
        translation_key="voltage_l1",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda socket: socket.meter.voltage_l1_n,
    ),
    AlfenSocketSensorEntityDescription(
        key="voltage_l2",
        translation_key="voltage_l2",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda socket: socket.meter.voltage_l2_n,
    ),
    AlfenSocketSensorEntityDescription(
        key="voltage_l3",
        translation_key="voltage_l3",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda socket: socket.meter.voltage_l3_n,
    ),
)

STATION_SENSORS: tuple[AlfenStationSensorEntityDescription, ...] = (
    AlfenStationSensorEntityDescription(
        key="board_temperature",
        translation_key="board_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.temperature,
    ),
    AlfenStationSensorEntityDescription(
        key="active_max_current",
        translation_key="active_max_current",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.active_max_current,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlfenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alfen sensors based on a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        AlfenSocketSensor(coordinator, socket, description)
        for socket in coordinator.device.sockets
        for description in SOCKET_SENSORS
    )
    async_add_entities(
        AlfenStationSensor(coordinator, description) for description in STATION_SENSORS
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


class AlfenStationSensor(AlfenStationEntity, SensorEntity):
    """Defines an Alfen station sensor."""

    entity_description: AlfenStationSensorEntityDescription

    def __init__(
        self,
        coordinator: AlfenDataUpdateCoordinator,
        description: AlfenStationSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    @override
    def native_value(self) -> StateType:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.device.status)
