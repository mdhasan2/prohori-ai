import json
from collections.abc import Iterator
from http.client import HTTPResponse
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from prohori_ai.interfaces.api import create_app

PATH = "/api/demos/php/lab-health"

OBSERVATION = {
    "fixture_id": "prohori-php-health",
    "php_version": "8.4.99",
    "sapi": "cli-server",
    "architecture": "aarch64",
}


@pytest.fixture
def health_client(
    tmp_path: Path,
) -> Iterator[tuple[TestClient, MagicMock, MagicMock]]:
    with patch(
        "prohori_ai.infrastructure.php_lab_health.HTTPConnection",
        autospec=True,
    ) as factory:
        connection = factory.return_value
        response = connection.getresponse.return_value
        response.status = 200
        response.getheader.return_value = "application/json"
        response.read.return_value = json.dumps(OBSERVATION).encode()

        with TestClient(
            create_app(directory=tmp_path / "operator"),
            base_url="http://127.0.0.1",
            client=("127.0.0.1", 50000),
        ) as client:
            yield client, factory, connection


def test_health_uses_fixed_target_without_enabling_execution(
    health_client: tuple[TestClient, MagicMock, MagicMock],
) -> None:
    client, factory, connection = health_client

    with patch(
        "subprocess.Popen",
        side_effect=AssertionError("Health must not launch a process."),
    ):
        response = client.get(PATH)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "status": "available",
        "observation": OBSERVATION,
    }

    factory.assert_called_once_with("127.0.0.1", 18081, timeout=2.0)
    connection.request.assert_called_once_with(
        "GET",
        "/health",
        headers={"Accept": "application/json", "Connection": "close"},
    )
    connection.getresponse.return_value.read.assert_called_once_with(2049)
    connection.close.assert_called_once()

    readiness = client.get("/api/demos/php/readiness").json()
    assert readiness["execution_enabled"] is False
    assert readiness["readiness"] == "not_configured"

    assets = client.get("/api/assets").json()
    asset = next(item for item in assets if item["asset_id"] == "demo-php-app")
    assert asset["record_origin"] == "synthetic"
    assert asset["verification_state"] == "unverified"


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (ConnectionRefusedError(), "unreachable"),
        (TimeoutError(), "timeout"),
    ],
)
def test_health_reports_connection_failures(
    health_client: tuple[TestClient, MagicMock, MagicMock],
    failure: OSError,
    reason: str,
) -> None:
    client, _, connection = health_client
    connection.request.side_effect = failure

    assert client.get(PATH).json() == {
        "status": "unavailable",
        "reason": reason,
    }
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    ("status", "content_type", "body"),
    [
        (302, "application/json", b"{}"),
        (500, "application/json", b"{}"),
        (200, "text/html", b"<html></html>"),
        (200, "application/json", b"not-json"),
        (200, "application/json", b"{}"),
        (
            200,
            "application/json",
            json.dumps({**OBSERVATION, "fixture_id": "another-service"}).encode(),
        ),
        (
            200,
            "application/json",
            json.dumps({**OBSERVATION, "php_version": 80499}).encode(),
        ),
        (
            200,
            "application/json",
            json.dumps({**OBSERVATION, "unexpected": True}).encode(),
        ),
    ],
)
def test_health_rejects_invalid_responses(
    health_client: tuple[TestClient, MagicMock, MagicMock],
    status: int,
    content_type: str,
    body: bytes,
) -> None:
    client, _, connection = health_client
    response = connection.getresponse.return_value
    response.status = status
    response.getheader.return_value = content_type
    response.read.return_value = body

    assert client.get(PATH).json() == {
        "status": "unavailable",
        "reason": "invalid_response",
    }
    assert connection.request.call_count == 1
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Origin": "https://untrusted.example"}, 403),
        ({"Host": "untrusted.example"}, 400),
    ],
)
def test_access_denial_prevents_target_contact(
    health_client: tuple[TestClient, MagicMock, MagicMock],
    headers: dict[str, str],
    status: int,
) -> None:
    client, factory, _ = health_client

    assert client.get(PATH, headers=headers).status_code == status
    factory.assert_not_called()


def test_health_rejects_remote_peer(tmp_path: Path) -> None:
    with (
        patch(
            "prohori_ai.infrastructure.php_lab_health.HTTPConnection",
            autospec=True,
        ) as factory,
        TestClient(
            create_app(directory=tmp_path / "operator"),
            base_url="http://127.0.0.1",
            client=("198.51.100.10", 50000),
        ) as client,
    ):
        assert client.get(PATH).status_code == 403
        factory.assert_not_called()


def test_health_does_not_accept_execution_requests(
    health_client: tuple[TestClient, MagicMock, MagicMock],
) -> None:
    client, factory, _ = health_client

    assert client.post(PATH, json={"execute": True}).status_code == 405
    factory.assert_not_called()
