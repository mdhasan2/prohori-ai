import json
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from prohori_ai.interfaces.api import create_app

PATH = "/api/demos/php/bookworm-status"

OBSERVATION = {
    "fixture_id": "prohori-php-bookworm",
    "php_version": "8.4.26",
    "sapi": "apache2handler",
    "architecture": "x86_64",
    "distribution_id": "debian",
    "distribution_version": "12",
    "apache_version": "Apache/2.4.68 (Debian)",
    "prefork_loaded": True,
    "memory_limit": "8M",
    "max_input_vars": "1000",
    "session_upload_progress_enabled": True,
}


@pytest.fixture
def bookworm_client(
    tmp_path: Path,
) -> Iterator[tuple[TestClient, MagicMock, MagicMock]]:
    with patch(
        "prohori_ai.infrastructure.php_bookworm_health.HTTPConnection",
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


def test_bookworm_observes_fixed_target(
    bookworm_client: tuple[TestClient, MagicMock, MagicMock],
) -> None:
    client, factory, connection = bookworm_client

    with patch(
        "subprocess.Popen",
        side_effect=AssertionError("Observation must not launch a process."),
    ):
        response = client.get(PATH)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "status": "available",
        "profile_match": True,
        "observation": OBSERVATION,
    }
    factory.assert_called_once_with("127.0.0.1", 18082, timeout=3.0)
    connection.request.assert_called_once_with(
        "GET",
        "/index.php",
        headers={"Accept": "application/json", "Connection": "close"},
    )
    connection.getresponse.return_value.read.assert_called_once_with(4097)
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("php_version", "8.4.28"),
        ("sapi", "clie-server"),
        ("architecture", "aarch64"),
        ("distribution_id", "ubuntu"),
        ("distribution_version", "13"),
        ("apache_version", "nginx/1.0"),
        ("prefork_loaded", False),
        ("memory_limit", "128M"),
        ("max_input_vars", "999"),
        ("session_upload_progress_enabled", False),
    ],
)
def test_bookworm_reports_runtime_mismatch(
    bookworm_client: tuple[TestClient, MagicMock, MagicMock],
    field: str,
    value: object,
) -> None:
    client, _, connection = bookworm_client
    connection.getresponse.return_value.read.return_value = json.dumps(
        {**OBSERVATION, field: value}
    ).encode()

    response = client.get(PATH)

    assert response.status_code == 200
    assert response.json()["status"] == "available"
    assert response.json()["profile_match"] is False


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (ConnectionRefusedError(), "unreachable"),
        (TimeoutError(), "timeout"),
    ],
)
def test_bookworm_reports_connection_failures(
    bookworm_client: tuple[TestClient, MagicMock, MagicMock],
    failure: OSError,
    reason: str,
) -> None:
    client, _, connection = bookworm_client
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
            json.dumps({**OBSERVATION, "fixture_id": "wrong-fixture"}).encode(),
        ),
        (
            200,
            "application/json",
            json.dumps({**OBSERVATION, "unexpected": True}).encode(),
        ),
        (200, "application/json", b"x" * 4097),
    ],
)
def test_bookworm_rejects_invalid_response(
    bookworm_client: tuple[TestClient, MagicMock, MagicMock],
    status: int,
    content_type: str,
    body: bytes,
) -> None:
    client, _, connection = bookworm_client
    response = connection.getresponse.return_value
    response.status = status
    response.getheader.return_value = content_type
    response.read.return_value = body

    assert client.get(PATH).json() == {
        "status": "unavailable",
        "reason": "invalid_response",
    }
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Origin": "https://untrusted.example"}, 403),
        ({"Host": "untrusted.example"}, 400),
    ],
)
def test_bookworm_denies_untrusted_request_before_contract(
    bookworm_client: tuple[TestClient, MagicMock, MagicMock],
    headers: dict[str, str],
    status: int,
) -> None:
    client, factory, _ = bookworm_client

    assert client.get(PATH, headers=headers).status_code == status
    factory.assert_not_called()


def test_bookworm_rejects_remote_peer(tmp_path: Path) -> None:
    with (
        patch(
            "prohori_ai.infrastructure.php_bookworm_health.HTTPConnection",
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


def test_bookworm_rejects_post(
    bookworm_client: tuple[TestClient, MagicMock, MagicMock],
) -> None:
    client, factory, _ = bookworm_client

    assert client.post(PATH, json={"execute": True}).status_code == 405
    factory.assert_not_called()
