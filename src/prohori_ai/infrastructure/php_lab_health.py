"""Read the single local PHP health fixture."""

from http.client import HTTPConnection

from prohori_ai.domain.php_demo import PhpLabObservation

HOST = "127.0.0.1"
PORT = 18081
PATH = "/health"
TIMEOUT_SECONDS = 2.0
MAX_BODY_BYTES = 2048


def read_php_lab_observation() -> PhpLabObservation:
    """Perform one fixed GET without redirects, retries, or proxy discovery."""
    connection = HTTPConnection(HOST, PORT, timeout=TIMEOUT_SECONDS)

    try:
        connection.request(
            "GET",
            PATH,
            headers={
                "Accept": "application/json",
                "Connection": "close",
            },
        )
        response = connection.getresponse()

        if response.status != 200:
            raise ValueError("Unexpected PHP health status.")

        content_type = response.getheader("Content-Type", "")
        media_type = content_type.partition(";")[0].strip().lower()
        if media_type != "application/json":
            raise ValueError("Unexpected PHP health content type.")

        body = response.read(MAX_BODY_BYTES + 1)
        if len(body) > MAX_BODY_BYTES:
            raise ValueError("PHP health response exceeds the size limit.")

        return PhpLabObservation.model_validate_json(body)
    finally:
        connection.close()
