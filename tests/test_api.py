from __future__ import annotations

import errno
import unittest

from custom_components.fleetpulse.api import (
    CannotConnect,
    FleetPulseClient,
    InvalidAuth,
    InvalidResponse,
)

VALID_STATS = {
    "timestamp": "2026-07-28T12:00:00Z",
    "schema_version": "v1",
    "target": {
        "hostname": "server-room",
        "platform": "linux",
        "architecture": "x86_64",
        "machine_id": "machine-123",
    },
    "system": {"status": "available", "scope": "host"},
    "cpu": {"status": "available", "scope": "host"},
    "memory": {"status": "available", "scope": "host"},
    "disks": {"status": "available", "scope": "host", "volumes": []},
    "gpu": {"status": "unsupported", "scope": "unavailable", "devices": []},
}


class FakeResponse:
    def __init__(
        self, *, status: int = 200, payload=VALID_STATS, json_error=None
    ) -> None:
        self.status = status
        self._payload = payload
        self._json_error = json_error

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    async def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._payload


class FakeSession:
    def __init__(self, response=None, *, error: Exception | None = None) -> None:
        self.response = response or FakeResponse()
        self.error = error
        self.calls: list[tuple[str, dict]] = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error is not None:
            raise self.error
        return self.response


class FleetPulseClientTest(unittest.IsolatedAsyncioTestCase):
    async def test_client_builds_http_url_and_sends_bearer_token(self) -> None:
        session = FakeSession()
        client = FleetPulseClient(
            session, ip="10.0.0.7", port=35338, token="secret", ssl=False
        )

        stats = await client.async_get_stats()

        self.assertEqual(stats, VALID_STATS)
        self.assertEqual(
            session.calls,
            [
                (
                    "http://10.0.0.7:35338/v1/stats",
                    {"headers": {"Authorization": "Bearer secret"}, "timeout": 10},
                )
            ],
        )

    async def test_client_builds_https_url(self) -> None:
        session = FakeSession()
        client = FleetPulseClient(
            session, ip="fleetpulse.local", port=443, token="secret", ssl=True
        )

        await client.async_get_stats()

        self.assertEqual(session.calls[0][0], "https://fleetpulse.local:443/v1/stats")

    async def test_client_maps_timeout_to_cannot_connect(self) -> None:
        client = FleetPulseClient(
            FakeSession(error=TimeoutError()),
            ip="10.0.0.7",
            port=35338,
            token="secret",
            ssl=False,
        )

        with self.assertRaises(CannotConnect):
            await client.async_get_stats()

    async def test_client_maps_connection_refused_to_cannot_connect(self) -> None:
        refused = OSError(errno.ECONNREFUSED, "Connection refused")
        client = FleetPulseClient(
            FakeSession(error=refused),
            ip="10.0.0.7",
            port=35338,
            token="secret",
            ssl=False,
        )

        with self.assertRaises(CannotConnect) as ctx:
            await client.async_get_stats()

        self.assertIs(ctx.exception.__cause__, refused)
        self.assertEqual(refused.errno, errno.ECONNREFUSED)

    async def test_client_maps_401_to_invalid_auth(self) -> None:
        client = FleetPulseClient(
            FakeSession(FakeResponse(status=401)),
            ip="10.0.0.7",
            port=35338,
            token="secret",
            ssl=False,
        )

        with self.assertRaises(InvalidAuth):
            await client.async_get_stats()

    async def test_client_maps_invalid_json_to_invalid_response(self) -> None:
        client = FleetPulseClient(
            FakeSession(FakeResponse(json_error=ValueError("not json"))),
            ip="10.0.0.7",
            port=35338,
            token="secret",
            ssl=False,
        )

        with self.assertRaises(InvalidResponse):
            await client.async_get_stats()

    async def test_client_maps_schema_failure_to_invalid_response(self) -> None:
        client = FleetPulseClient(
            FakeSession(FakeResponse(payload={"schema_version": "v1"})),
            ip="10.0.0.7",
            port=35338,
            token="secret",
            ssl=False,
        )

        with self.assertRaises(InvalidResponse):
            await client.async_get_stats()

    def test_token_is_not_exposed_by_client_repr(self) -> None:
        client = FleetPulseClient(
            FakeSession(), ip="10.0.0.7", port=35338, token="super-secret", ssl=False
        )

        self.assertNotIn("super-secret", repr(client))
