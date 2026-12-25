"""System health for the Liberty Global cable gateway integration."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN


@callback
def async_register(
    hass: HomeAssistant, register: Any  # type: ignore[type-arg]
) -> None:
    """Register system health callbacks."""
    register.async_register_info(async_check_gateway_health)


async def async_check_gateway_health(hass: HomeAssistant) -> dict[str, Any]:
    """Report whether the gateway(s) are being polled successfully."""
    data: dict[str, Any] = {}

    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        data["status"] = "not_configured"
        return data

    healthy = 0
    total = len(entries)
    for entry in entries:
        entry_data = hass.data.get(DOMAIN, {}).get(entry.entry_id)
        if entry_data is None:
            continue
        coordinator = entry_data.get("coordinator")
        if coordinator and coordinator.last_update_success:
            healthy += 1

    data["status"] = "ok" if healthy == total else "error"
    data["configured_gateways"] = total
    data["healthy_gateways"] = healthy
    if healthy < total:
        data["error"] = f"{total - healthy} of {total} gateways are not responding"
    return data