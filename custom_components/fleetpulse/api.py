"""Async client for the FleetPulse stats API."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

StatsPayload = dict[str, Any]


class FleetPulseError(Exception):
    """Base error for FleetPulse API failures."""


class CannotConnect(FleetPulseError):
    """FleetPulse could not be reached."""


class InvalidAuth(FleetPulseError):
    """FleetPulse rejected the bearer token."""


class InvalidResponse(FleetPulseError):
    """FleetPulse returned malformed stats data."""


class ApiPathError(FleetPulseError):
    """FleetPulse did not expose the expected stats path."""


class ServerError(FleetPulseError):
    """FleetPulse returned a server-side error."""


@dataclass(slots=True)
class FleetPulseClient:
    """Small API client that only fetches ``/v1/stats``."""

    session: Any = field(repr=False)
    ip: str
    port: int
    token: str = field(repr=False)
    ssl: bool = False
    timeout: int = 10

    @property
    def stats_url(self) -> str:
        """Return the configured stats endpoint."""
        scheme = "https" if self.ssl else "http"
        return f"{scheme}://{self.ip}:{self.port}/v1/stats"

    async def async_get_stats(self) -> StatsPayload:
        """Fetch and validate a FleetPulse stats snapshot."""
        headers = {"Authorization": f"Bearer {self.token}"}
        try:
            response_cm = self.session.get(
                self.stats_url,
                headers=headers,
                timeout=self.timeout,
            )
            async with response_cm as response:
                if response.status == 401:
                    raise InvalidAuth("FleetPulse rejected the token")
                if response.status == 404:
                    raise ApiPathError("FleetPulse /v1/stats endpoint was not found")
                if 500 <= response.status <= 599:
                    raise ServerError("FleetPulse returned a server error")
                if response.status >= 400:
                    raise CannotConnect(f"FleetPulse returned HTTP {response.status}")

                try:
                    payload = await response.json()
                except (TypeError, ValueError) as err:
                    raise InvalidResponse("FleetPulse returned non-JSON stats") from err
        except (InvalidAuth, InvalidResponse, ApiPathError, ServerError):
            raise
        except (OSError, TimeoutError) as err:
            raise CannotConnect("Could not connect to FleetPulse") from err

        validate_stats_payload(payload)
        return payload


def validate_stats_payload(payload: Any) -> None:
    """Validate the minimum FleetPulse stats schema required during setup."""
    if not isinstance(payload, dict):
        raise InvalidResponse("FleetPulse stats response must be a JSON object")

    required_top_level = (
        "timestamp",
        "schema_version",
        "target",
        "system",
        "cpu",
        "memory",
        "disks",
        "gpu",
    )
    for key in required_top_level:
        if key not in payload:
            raise InvalidResponse(f"FleetPulse stats response is missing {key}")

    if not payload["timestamp"] or not payload["schema_version"]:
        raise InvalidResponse("FleetPulse stats response is missing API metadata")

    if not isinstance(payload["target"], dict):
        raise InvalidResponse("FleetPulse target must be an object")

    for section in ("system", "cpu", "memory", "disks", "gpu"):
        value = payload[section]
        if not isinstance(value, dict):
            raise InvalidResponse(f"FleetPulse {section} section must be an object")
        if "status" not in value or "scope" not in value:
            raise InvalidResponse(
                f"FleetPulse {section} section must include status and scope"
            )
