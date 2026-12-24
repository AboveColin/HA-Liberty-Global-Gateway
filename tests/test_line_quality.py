"""The warning for a bad cable line."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.liberty_global_gateway.const import DOMAIN
from custom_components.liberty_global_gateway.line_quality import LineQuality, signal_problems

from .helpers import refresh, setup_entry

HEALTHY = {
    "downstream_power_min": 12.1,
    "downstream_power_max": 13.2,
    "downstream_snr_min": 37,
    "upstream_power_max": 40.3,
    "t3_timeouts": 100,
    "t4_timeouts": 5,
    "uncorrected_errors": 50_000,
}
START = datetime(2026, 12, 24, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("change", "problems"),
    [
        ({}, []),
        ({"downstream_power_min": -15.1}, ["downstream_power_low"]),
        ({"downstream_power_max": 15.1}, ["downstream_power_high"]),
        ({"downstream_snr_min": 32}, ["downstream_snr_low"]),
        ({"upstream_power_max": 51.5}, ["upstream_power_high"]),
        ({"downstream_snr_min": None}, []),
    ],
)
def test_signal_limits(change: dict, problems: list[str]) -> None:
    assert signal_problems({**HEALTHY, **change}) == problems


def problems_per_poll(*changes: dict, minutes: int = 5) -> list[list[str]]:
    quality = LineQuality()
    return [
        quality.problems({**HEALTHY, **change}, START + timedelta(minutes=minutes * i))
        for i, change in enumerate(changes)
    ]


def test_old_errors_are_not_a_problem_but_new_ones_are() -> None:
    assert problems_per_poll({}, {"t4_timeouts": 6}) == [[], ["t4_timeouts"]]


def test_the_worst_hour_of_a_healthy_line_is_not_a_problem() -> None:
    assert problems_per_poll({}, {"t3_timeouts": 109, "uncorrected_errors": 52_392}) == [[], []]


def test_errors_add_up_over_an_hour_and_then_expire() -> None:
    slow = [{"t3_timeouts": 100 + 10 * i} for i in (0, 1, 2)]
    assert problems_per_poll(*slow, minutes=20) == [[], [], ["t3_timeouts"]]
    then_quiet = [*slow, *[slow[-1]] * 3]
    assert problems_per_poll(*then_quiet, minutes=20)[-1] == []


def test_a_reboot_does_not_count_as_errors() -> None:
    after_reboot = {"t3_timeouts": 3, "t4_timeouts": 0, "uncorrected_errors": 0}
    assert problems_per_poll({}, after_reboot) == [[], []]


async def test_the_sensor_names_the_problem(hass: HomeAssistant, config_entry, mock_client) -> None:
    await setup_entry(hass, config_entry)
    entity_id = er.async_get(hass).async_get_entity_id(
        "binary_sensor", DOMAIN, f"{config_entry.entry_id}_line_problem"
    )
    assert hass.states.get(entity_id).state == "off"

    mock_client.get_downstream_channels.return_value[0].snr = 25.0
    await refresh(hass, config_entry)
    assert hass.states.get(entity_id).state == "on"
    assert hass.states.get(entity_id).attributes["problems"] == ["downstream_snr_low"]
