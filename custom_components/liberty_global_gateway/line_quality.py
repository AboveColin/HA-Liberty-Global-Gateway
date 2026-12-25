"""Signs that the cable line itself has a problem.

The signal limits are those of DOCSIS 3.0 for 256-QAM downstream and for four or
more upstream channels. The error limits come from 3,529 hours of one healthy
Ziggo F3896LG, recorded up to 2026-12-24. Its worst hour had 9 T3 timeouts and
2,392 uncorrected errors, and it never had a T4 timeout. Its signal stayed at
10.9 to 13.2 dBmV, an SNR of 37 to 39 dB and 38.8 to 40.3 dBmV upstream.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
from typing import Any

DOWNSTREAM_POWER_MIN_DBMV = -15
DOWNSTREAM_POWER_MAX_DBMV = 15
DOWNSTREAM_SNR_MIN_DB = 33
UPSTREAM_POWER_MAX_DBMV = 51

# The number of new errors in ERROR_WINDOW from which a counter is a problem.
ERROR_WINDOW = timedelta(hours=1)
ERROR_LIMITS = {
    "t3_timeouts": 20,
    "t4_timeouts": 1,
    "uncorrected_errors": 10_000,
}


def signal_problems(signal: dict[str, Any]) -> list[str]:
    """Return the signal values that are outside the DOCSIS limits."""
    checks = {
        "downstream_power_low": (signal.get("downstream_power_min"), DOWNSTREAM_POWER_MIN_DBMV, None),
        "downstream_power_high": (signal.get("downstream_power_max"), None, DOWNSTREAM_POWER_MAX_DBMV),
        "downstream_snr_low": (signal.get("downstream_snr_min"), DOWNSTREAM_SNR_MIN_DB, None),
        "upstream_power_high": (signal.get("upstream_power_max"), None, UPSTREAM_POWER_MAX_DBMV),
    }
    return [
        problem
        for problem, (value, lowest, highest) in checks.items()
        if value is not None
        and ((lowest is not None and value < lowest) or (highest is not None and value > highest))
    ]


class LineQuality:
    """Counts new errors over the last hour, across polls."""

    def __init__(self) -> None:
        self._increases: deque[tuple[datetime, dict[str, int]]] = deque()
        self._counters: dict[str, int] = {}

    def problems(self, signal: dict[str, Any], now: datetime) -> list[str]:
        """Record the counters of one poll and return every current problem."""
        increase = {}
        for name in ERROR_LIMITS:
            value = signal.get(name)
            if value is None:
                continue
            before = self._counters.get(name)
            # A reboot of the gateway sets its counters back to 0.
            if before is not None:
                increase[name] = value - before if value >= before else value
            self._counters[name] = value
        self._increases.append((now, increase))
        while now - self._increases[0][0] >= ERROR_WINDOW:
            self._increases.popleft()

        too_many = [
            name
            for name, limit in ERROR_LIMITS.items()
            if sum(row.get(name, 0) for _, row in self._increases) >= limit
        ]
        return signal_problems(signal) + too_many
