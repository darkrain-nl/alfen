"""Data update coordinator for Alfen devices."""

from datetime import timedelta
import logging
from typing import TYPE_CHECKING, override

from alfen_modbus import (
    AlfenCharger,
    NothingAnsweredError,
    Pollable,
    PollReport,
    Socket,
    StationStatus,
)
from modbus_connection import ModbusConnectionError, ModbusError, ModbusTimeoutError
from propcache.api import cached_property

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=10)

type AlfenConfigEntry = ConfigEntry[AlfenDataUpdateCoordinator]


class AlfenDataUpdateCoordinator(DataUpdateCoordinator[PollReport]):
    """Class to manage fetching Alfen data."""

    config_entry: AlfenConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: AlfenConfigEntry, device: AlfenCharger
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=SCAN_INTERVAL,
        )
        self.device = device
        self._failing: set[Pollable] = set()
        self._resend_failing: set[Pollable] = set()
        if TYPE_CHECKING:
            assert entry.unique_id is not None
        self.serial_number = entry.unique_id

    @cached_property
    def device_info(self) -> DeviceInfo:
        """Return device information."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.serial_number)},
            manufacturer=self.device.identity.manufacturer,
            model=self.device.identity.platform_type,
            sw_version=self.device.identity.firmware_version,
            serial_number=self.serial_number,
        )

    @property
    def _polled(self) -> list[Pollable]:
        """The sub-systems with entities."""
        polled: list[Pollable] = [self.device.status, *self.device.sockets]
        if self.device.scn is not None:
            polled.append(self.device.scn)
        return polled

    @override
    async def _async_update_data(self) -> PollReport:
        try:
            await self.device.async_setup()
            report = await self.device.async_update(self._polled)
        except (ModbusConnectionError, ModbusTimeoutError) as err:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="station_unreachable",
            ) from err
        except NothingAnsweredError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="no_component_answered",
            ) from err
        except ModbusError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="modbus_error",
            ) from err
        for component in self._polled:
            if component in report.failed and component not in self._failing:
                _LOGGER.warning(
                    "%s: %s failed to refresh, its entities are unavailable: %s",
                    self.name,
                    _label(component),
                    report.failed[component],
                )
            elif component in report.updated and component in self._failing:
                _LOGGER.info("%s: %s is available again", self.name, _label(component))
        for component in report.setpoint_taken_over:
            _LOGGER.warning(
                "%s: another Modbus client changed the max current of %s, "
                "so Home Assistant stops holding it",
                self.name,
                _label(component),
            )
        for component, error in report.rewrite_failed.items():
            if component not in self._resend_failing:
                _LOGGER.warning(
                    "%s: resending the max current of %s failed; it lapses to "
                    "the safe current unless a later resend gets through: %s",
                    self.name,
                    _label(component),
                    error,
                )
        for component in self._resend_failing - set(report.rewrite_failed):
            _LOGGER.info(
                "%s: the max current of %s is sent again", self.name, _label(component)
            )
        self._failing = set(report.failed)
        self._resend_failing = set(report.rewrite_failed)
        return report


def _label(component: Pollable) -> str:
    """Name a sub-system, for the log."""
    if isinstance(component, Socket):
        return f"socket {component.number}"
    if isinstance(component, StationStatus):
        return "the station status"
    return "the Smart Charging Network"
