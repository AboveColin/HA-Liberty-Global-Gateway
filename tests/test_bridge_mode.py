"""A gateway in bridge mode has no Wi-Fi and no clients, only DOCSIS (issue #10)."""

from __future__ import annotations

from types import SimpleNamespace

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from liberty_global_gateway.exceptions import GatewaySessionBusyError

from custom_components.liberty_global_gateway.const import DOMAIN

from .helpers import refresh, sensor_state, setup_entry, tracker_entries

BUSY = GatewaySessionBusyError("/wifi/band2g/state: router session slot is busy")


async def test_bridge_mode_sets_up_with_the_docsis_data(
    hass: HomeAssistant, config_entry, mock_client
) -> None:
    """The 503 on the router-only reads does not fail setup or later polls."""
    mock_client.get_modem_mode.return_value = SimpleNamespace(bridge_mode=True)
    mock_client.get_wifi_states.side_effect = BUSY
    mock_client.get_hosts.side_effect = BUSY

    await setup_entry(hass, config_entry)
    await refresh(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert sensor_state(hass, config_entry, "docsis_status").state == "OPERATIONAL"
    assert sensor_state(hass, config_entry, "downstream_power_min").state == "3.5"
    assert sensor_state(hass, config_entry, "connected_devices").state == STATE_UNKNOWN
    assert tracker_entries(hass, config_entry) == []
    bridge_mode = er.async_get(hass).async_get_entity_id(
        "binary_sensor", DOMAIN, f"{config_entry.entry_id}_bridge_mode"
    )
    assert hass.states.get(bridge_mode).state == STATE_ON
    assert hass.states.async_all("button"), "the reboot button must exist"


async def test_router_mode_still_reports_a_busy_session(
    hass: HomeAssistant, config_entry, mock_client
) -> None:
    """Outside bridge mode the same error still means the slot is taken."""
    mock_client.get_wifi_states.side_effect = BUSY

    await setup_entry(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
