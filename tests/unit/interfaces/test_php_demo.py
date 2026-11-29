from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from prohori_ai.application.local_workflow import Runtime
from prohori_ai.application.local_workflow_service import LocalWorkflowService
from prohori_ai.interfaces.api import create_app

PATH = "/api/demos/php/readiness"

EXPECTED = {
    "scenario_id": "php2shell-lab",
    "asset_id": "demo-php-app",
    "readiness": "not_configured",
    "execution_enabled": False,
    "poc_revision": "df8b16fe69ab7218f496b5d88127253fc90ff92e",
}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(
        create_app(directory=tmp_path / "operator"),
        base_url="http://127.0.0.1",
        client=("127.0.0.1", 50000),
    ) as instance:
        yield instance


def test_readiness_contract_without_execution(
    client: TestClient,
    tmp_path: Path,
) -> None:
    with (
        patch.object(
            Runtime,
            "get_path",
            side_effect=AssertionError("Readiness must not contact a target"),
        ) as target,
        patch.object(
            LocalWorkflowService,
            "create_run",
            side_effect=AssertionError("Readiness must not create a run"),
        ) as create_run,
        patch(
            "subprocess.Popen",
            side_effect=AssertionError("Readiness must not start a process."),
        ) as process,
    ):
        response = client.get(PATH)

        assert response.status_code == 200
        assert response.json() == EXPECTED
        target.assert_not_called()
        create_run.assert_not_called()
        process.assert_not_called()

    assert not (tmp_path / "operator").exists()

    assets = client.get("/api/assets").json()
    php_asset = next(item for item in assets if item["asset_id"] == "demo-php-app")
    assert php_asset["record_origin"] == "synthetic"
    assert php_asset["verification_state"] == "unverified"


@pytest.mark.parametrize(
    ("headers", "expected_status"),
    [
        ({"Origin": "https://untrusted.example"}, 403),
        ({"Host": "untrusted.example"}, 400),
    ],
)
def test_readiness_rejects_untrusted_headers(
    client: TestClient,
    headers: dict[str, str],
    expected_status: int,
) -> None:
    assert client.get(PATH, headers=headers).status_code == expected_status


def test_readiness_rejects_remote_peer(tmp_path: Path) -> None:
    with TestClient(
        create_app(directory=tmp_path / "operator"),
        base_url="http://127.0.0.1",
        client=("198.51.100.10", 50000),
    ) as remote:
        assert remote.get(PATH).status_code == 403


def test_readiness_cannot_be_enabled_by_post(client: TestClient) -> None:
    response = client.post(PATH, json={"execution_enabled": True})

    assert response.status_code == 405
    assert client.get(PATH).json()["execution_enabled"] is False


def test_readiness_openapi_contract(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()

    operation = schema["paths"][PATH]["get"]
    assert operation["operationId"] == "getPhpDemoReadiness"

    properties = schema["components"]["schemas"]["PhpDemoReadiness"]["properties"]
    assert properties["execution_enabled"]["type"] == "boolean"
    assert properties["execution_enabled"]["default"] is False
    assert set(properties["readiness"]["enum"]) == {
        "not_configured",
        "configured",
    }
    assert properties["readiness"]["default"] == "not_configured"


def test_poc_compatibility_contract_without_target_contact(
    client: TestClient,
) -> None:
    with patch(
        "prohori_ai.infrastructure.php_bookworm_health.HTTPConnection",
        side_effect=AssertionError("Comparison must not contact the target."),
    ) as target:
        response = client.get("/api/demos/php/poc-compatibility")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "profile": "bookworm",
        "expected_architecture": "linux/amd64",
        "expected_distribution": "debian:bookworm-slim",
        "observed_architecture": "linux/amd64",
        "observed_distribution": "debian:trixie-slim",
        "observed_manifest_digest": (
            "sha256:b0ae0e0d4a3b7f0e800017482752b94f58ab049f2d7fcd108e5452afce3f50d1"
        ),
        "status": "mismatch",
        "reason": "base_distribution_differs",
        "execution_enabled": False,
    }
    target.assert_not_called()


def test_poc_compatibility_cannot_enable_execution(client: TestClient) -> None:
    assert (
        client.post(
            "/api/demos/php/poc-compatibility",
            json={"execution_enabled": True},
        ).status_code
        == 405
    )
