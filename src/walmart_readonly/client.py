from __future__ import annotations

import base64
import json
import os
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error, parse, request


class ReadOnlyViolation(RuntimeError):
    """Raised when code attempts a non-read business API request."""


def load_env(path: str | Path = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class WalmartConfig:
    client_id: str
    client_secret: str
    base_url: str = "https://marketplace.walmartapis.com"
    market: str = "US"

    @classmethod
    def from_env(cls, env_file: str | Path = ".env") -> "WalmartConfig":
        load_env(env_file)
        client_id = os.environ.get("WALMART_CLIENT_ID", "").strip()
        client_secret = os.environ.get("WALMART_CLIENT_SECRET", "").strip()
        if not client_id or not client_secret:
            raise ValueError("Missing WALMART_CLIENT_ID or WALMART_CLIENT_SECRET in .env")

        return cls(
            client_id=client_id,
            client_secret=client_secret,
            base_url=os.environ.get("WALMART_BASE_URL", "https://marketplace.walmartapis.com").rstrip("/"),
            market=os.environ.get("WALMART_MARKET", "US").strip() or "US",
        )


class WalmartReadOnlyClient:
    ALLOWED_BUSINESS_METHODS = {"GET"}
    TOKEN_PATH = "/v3/token"

    def __init__(self, config: WalmartConfig | None = None) -> None:
        self.config = config or WalmartConfig.from_env()
        self._access_token: str | None = None

    @classmethod
    def from_env_file(cls, env_file: str | Path) -> "WalmartReadOnlyClient":
        return cls(WalmartConfig.from_env(env_file))

    def get_access_token(self) -> str:
        if self._access_token:
            return self._access_token

        token_url = f"{self.config.base_url}{self.TOKEN_PATH}"
        credentials = f"{self.config.client_id}:{self.config.client_secret}".encode("utf-8")
        auth = base64.b64encode(credentials).decode("ascii")
        body = parse.urlencode({"grant_type": "client_credentials"}).encode("utf-8")
        req = request.Request(
            token_url,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Basic {auth}",
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
                "WM_SVC.NAME": "Walmart Marketplace",
                "WM_QOS.CORRELATION_ID": str(uuid.uuid4()),
            },
        )
        payload = self._open_json(req)
        token = payload.get("access_token")
        if not token:
            raise RuntimeError("Walmart token response did not include access_token")
        self._access_token = str(token)
        return self._access_token

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.request_business("GET", path, params=params)

    def request_business(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        method = method.upper()
        if method not in self.ALLOWED_BUSINESS_METHODS:
            raise ReadOnlyViolation(f"Blocked non-read Walmart business API method: {method}")

        clean_path = path if path.startswith("/") else f"/{path}"
        url = f"{self.config.base_url}{clean_path}"
        if params:
            query = parse.urlencode({k: v for k, v in params.items() if v is not None})
            url = f"{url}?{query}"

        req = request.Request(
            url,
            method=method,
            headers={
                "Accept": "application/json",
                "WM_SEC.ACCESS_TOKEN": self.get_access_token(),
                "WM_SVC.NAME": "Walmart Marketplace",
                "WM_QOS.CORRELATION_ID": str(uuid.uuid4()),
            },
        )
        return self._open_json(req)

    @staticmethod
    def _open_json(req: request.Request) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(1, 5):
            try:
                with request.urlopen(req, timeout=60) as resp:
                    raw = resp.read().decode("utf-8")
                break
            except error.HTTPError as exc:
                last_error = exc
                if exc.code not in {429, 500, 502, 503, 504} or attempt == 4:
                    body = exc.read().decode("utf-8", errors="replace")
                    detail = body[:1000] if body else exc.reason
                    raise RuntimeError(f"Walmart API request failed: HTTP {exc.code}: {detail}") from exc
                time.sleep(2 * attempt)
            except Exception as exc:
                last_error = exc
                if attempt == 4:
                    raise RuntimeError(f"Walmart API request failed: {exc}") from exc
                time.sleep(2 * attempt)
        else:
            raise RuntimeError(f"Walmart API request failed: {last_error}")

        if not raw.strip():
            return {}
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Walmart API response was not valid JSON") from exc
        if not isinstance(payload, dict):
            return {"data": payload}
        return payload
