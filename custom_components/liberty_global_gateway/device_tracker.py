"""Device tracker platform for the Liberty Global cable gateway integration.

Every host in the gateway's DHCP/association table becomes a router-source
``device_tracker`` entity, so presence detection follows devices joining and
leaving the network.

Entities exist per MAC in the format_mac() form (lower case, colon separated).
The gateway does not always send a MAC in the same letter case, so every
comparison goes through that form. The platform is not loaded when the
"Track clients" option is off.
"""

from __future__ import annotations

from homeassistant.components.device_tracker import ScannerEntity, SourceType
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import GatewayDataUpdateCoordinator
from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up device trackers, adding new ones as hosts appear."""
    coordinator: GatewayDataUpdateCoordinator = hass.data[DOMAIN][
        config_entry.entry_id
    ]["coordinator"]
    tracked: set[str] = set()

    @callback
    def _add_new_hosts() -> None:
        new_entities = []
        for host in (coordinator.data or {}).get("hosts") or []:
            if not host.mac_address:
                continue
            mac = format_mac(host.mac_address)
            if mac in tracked:
                continue
            tracked.add(mac)
            new_entities.append(
                GatewayDeviceTracker(coordinator, config_entry.entry_id, mac)
            )
        if new_entities:
            async_add_entities(new_entities)

    config_entry.async_on_unload(coordinator.async_add_listener(_add_new_hosts))
    _add_new_hosts()


class GatewayDeviceTracker(
    CoordinatorEntity[GatewayDataUpdateCoordinator], ScannerEntity
):
    """Presence for a single host seen by the gateway."""

    _attr_has_entity_name = False

    def __init__(
        self, coordinator: GatewayDataUpdateCoordinator, entry_id: str, mac: str
    ) -> None:
        """Initialize the tracker for one MAC address, in format_mac() form."""
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._mac = mac
        # No _attr_unique_id here: ScannerEntity overrides the unique_id property
        # to return mac_address, so setting the attribute would have no effect.

    @property
    def _host(self):
        """Return the current host record for this MAC, if present.

        The table can hold the same MAC twice in a different letter case, for
        example an old record next to the current one. A connected record wins.
        """
        match = None
        for host in (self.coordinator.data or {}).get("hosts") or []:
            if not host.mac_address or format_mac(host.mac_address) != self._mac:
                continue
            if host.connected:
                return host
            match = match or host
        return match

    @property
    def available(self) -> bool:
        """Return False while the client list is too old to trust."""
        return super().available and bool(
            (self.coordinator.data or {}).get("hosts_available")
        )

    @property
    def name(self) -> str | None:
        """Return the friendly device name."""
        host = self._host
        return host.name if host else self._mac

    @property
    def source_type(self) -> SourceType:
        """Return the source type of the device."""
        return SourceType.ROUTER

    @property
    def is_connected(self) -> bool:
        """Return whether the device is currently connected."""
        host = self._host
        return bool(host and host.connected)

    @property
    def ip_address(self) -> str | None:
        """Return the device's IPv4 address."""
        host = self._host
        return host.ip_address if host else None

    @property
    def mac_address(self) -> str:
        """Return the device's MAC address."""
        return self._mac

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for the tracked device.

        Links the tracker to a device registry entry keyed by the MAC address,
        so orphaned client devices can be removed from Settings → Devices via
        ``async_remove_config_entry_device``.

        Newly discovered devices get the hostname (or the MAC address as a
        fallback) as their name so the device is identifiable in Settings
        → Devices even before the user renames it.
        """
        host = self._host
        name = (
            host.hostname
            if host and host.hostname
            else (host.name if host else self._mac)
        )
        return DeviceInfo(
            connections={(CONNECTION_NETWORK_MAC, self._mac)},
            identifiers={(DOMAIN, self._mac)},
            name=name,
        )

    @property
    def hostname(self) -> str | None:
        """Return the device's hostname."""
        host = self._host
        return host.hostname if host else None

    @property
    def extra_state_attributes(self) -> dict[str, str | int | float | None]:
        """Return connection details for the tracked device."""
        host = self._host
        if host is None:
            return {}
        return {
            "interface": host.interface,
            "device_type": host.device_type,
            "band": host.band,
            "ssid": host.ssid,
            "rssi": host.rssi,
            "link_speed": host.speed,
            "ethernet_port": host.ethernet_port,
            "ipv6_address": host.ipv6_address,
            "lease_time_remaining": host.lease_time_remaining,
        }