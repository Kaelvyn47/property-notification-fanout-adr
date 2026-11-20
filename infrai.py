import os
import time
from types import SimpleNamespace
from typing import Any, Dict, Optional

import requests

BASE_URL = "https://api.infrai.cc"


class InfraiError(Exception):
    def __init__(self, code: str, error: Dict[str, Any], status_code: int):
        self.code = code
        self.error = error
        self.status_code = status_code
        message = error.get("message") or error.get("hint") or code
        super().__init__(message)


class TransportError(Exception):
    pass


def _headers() -> Dict[str, str]:
    api_key = os.environ["INFRAI_API_KEY"]
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _request(method: str, path: str, json_body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    url = f"{BASE_URL}{path}"
    attempts = 0
    backoff = 1.0

    while True:
        response = requests.request(
            method=method,
            url=url,
            json=json_body,
            headers=_headers(),
            timeout=30,
        )

        try:
            envelope = response.json()
        except ValueError as exc:
            if response.status_code >= 500:
                raise TransportError(f"Server error {response.status_code}") from exc
            raise TransportError("Invalid JSON response") from exc

        if not envelope.get("ok"):
            error = envelope.get("error") or {}
            if response.status_code == 429 and attempts < 4:
                retry_after = response.headers.get("Retry-After")
                sleep_for = float(retry_after) if retry_after else backoff
                time.sleep(sleep_for)
                attempts += 1
                backoff *= 2
                continue
            raise InfraiError(error.get("code", "UNKNOWN_ERROR"), error, response.status_code)

        if response.status_code >= 500:
            raise TransportError(f"Server error {response.status_code}")

        return {
            "data": envelope.get("data", {}),
            "metadata": envelope.get("metadata", {}),
        }


queue = SimpleNamespace(
    publish=lambda **kw: _request("POST", "/v1/queue/publish", kw)["data"],
    consume=lambda **kw: _request("POST", "/v1/queue/consume", kw)["data"],
    ack=lambda **kw: _request("POST", "/v1/queue/ack", kw)["data"],
)
