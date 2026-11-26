"""Observe the fixed local Bookworm target."""

from http.client import HTTPConnection

from prohori_ai.domain.php_demo import PhpBookwormObservation


def read_php_bookworm_observation() -> PhpBookwormObservation:
    connection = HTTPConnection("127.0.0.1", 18082, timeout=3.0)

    try:
        connection.request(
            "GET", "/index.php", headers={"Accept": "application/json", "Connection": "close"}
        )
        response = connection.getresponse()

        if response.status != 200:
            raise ValueError("Unexpected Bookworm target status.")

        content_type = response.getheader("Content-Type", "")
        if content_type.partition(";")[0].strip().lower() != "application/json":
            raise ValueError("Unexpected Bookworm content type.")

        body = response.read(4097)
        if len(body) > 4096:
            raise ValueError("Bookworm response exceeds size limit.")

        return PhpBookwormObservation.model_validate_json(body)
    finally:
        connection.close()
