"""EufyLife cloud client with automatic session re-login."""

from __future__ import annotations

import time
from typing import Any

import aiohttp

BASE_URL = "https://api.eufylife.com"
CLIENT_ID = "eufy-app"
CLIENT_SECRET = "8FHf22gaTKu7MZXqz5zytw"
DEFAULT_TOKEN_TTL = 2592000
REFRESH_BUFFER = 300
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


class CloudError(Exception):
    """Cloud request failed."""


class AuthenticationError(CloudError):
    """Authentication rejected."""


class Client:
    """EufyLife cloud API client."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        country: str,
    ) -> None:
        self.session = session
        self.email = email
        self.password = password
        self.country = country.upper()
        self.token: str | None = None
        self.user_id: str | None = None
        self.expires_at: float = 0.0
        self.login_meta: dict[str, Any] = {}

    def _clear_session(self) -> None:
        self.token = None
        self.expires_at = 0.0

    def _compute_expiry(self, raw_expires: Any) -> float:
        try:
            expires = float(raw_expires) if raw_expires is not None else float(DEFAULT_TOKEN_TTL)
        except (TypeError, ValueError):
            expires = float(DEFAULT_TOKEN_TTL)
        if expires > 1_000_000_000:
            ttl = max(expires - time.time(), 0.0)
        else:
            ttl = max(expires, 0.0) if expires > 0 else float(DEFAULT_TOKEN_TTL)
        return time.monotonic() + ttl

    def _session_valid(self) -> bool:
        return bool(self.token and self.user_id and time.monotonic() < self.expires_at - REFRESH_BUFFER)

    async def login(self) -> None:
        headers = {
            "User-Agent": "EufyLife-Android-3.3.12",
            "Category": "Health",
            "Language": "en",
            "Timezone": "UTC",
            "Country": self.country,
        }
        payload = {
            "client_id": CLIENT_ID,
            "client_Secret": CLIENT_SECRET,
            "email": self.email,
            "password": self.password,
            "ab": self.country.lower(),
            "un_subscribe_flag": True,
        }
        try:
            async with self.session.post(
                f"{BASE_URL}/v1/user/v2/email/login/",
                headers=headers,
                json=payload,
                timeout=REQUEST_TIMEOUT,
            ) as response:
                if response.status in (401, 403):
                    self._clear_session()
                    raise AuthenticationError("Login rejected")
                response.raise_for_status()
                data = await response.json(content_type=None)
        except AuthenticationError:
            raise
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CloudError("Login request failed") from err

        if not isinstance(data, dict):
            raise CloudError("Invalid login response")
        if data.get("res_code") != 1:
            self._clear_session()
            raise AuthenticationError("Login rejected")

        token = data.get("access_token")
        user_id = data.get("user_id")
        if not isinstance(token, str) or not isinstance(user_id, str):
            raise CloudError("Incomplete login response")

        self.token = token
        self.user_id = user_id
        self.expires_at = self._compute_expiry(data.get("expires_in"))
        self.login_meta = {
            "keys": sorted(data.keys()),
            "domain": data.get("domain"),
            "has_customers": bool(data.get("customers") or data.get("customer")),
        }

    async def probe_endpoint(
        self, path: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if not self._session_valid():
            await self.login()
        headers = {
            "Uid": self.user_id or "",
            "Token": self.token or "",
            "User-Agent": "Eufylife-iOS-3.3.7-281",
            "Accept": "*/*",
        }
        try:
            async with self.session.get(
                f"{BASE_URL}{path}",
                headers=headers,
                params=params,
                timeout=REQUEST_TIMEOUT,
            ) as response:
                status = response.status
                body = await response.json(content_type=None)
        except Exception as err:
            return {"error": type(err).__name__}
        if isinstance(body, dict):
            data = body.get("data")
            out: dict[str, Any] = {
                "status": status,
                "res_code": body.get("res_code"),
                "keys": sorted(body.keys()),
                "data_type": type(data).__name__,
            }
            if isinstance(data, list):
                out["count"] = len(data)
                if data and isinstance(data[0], dict):
                    out["first_keys"] = sorted(data[0].keys())
                    out["first_time"] = data[0].get("update_time") or data[0].get("create_time")
                    out["last_time"] = data[-1].get("update_time") or data[-1].get("create_time")
            elif isinstance(data, dict):
                out["data_keys"] = sorted(data.keys())
            return out
        if isinstance(body, list):
            return {"status": status, "count": len(body)}
        return {"status": status, "type": type(body).__name__}

    async def measurements(self) -> list[dict[str, Any]]:
        if not self._session_valid():
            await self.login()

        for attempt in range(2):
            headers = {
                "Uid": self.user_id or "",
                "Token": self.token or "",
                "User-Agent": "Eufylife-iOS-3.3.7-281",
                "Accept": "*/*",
            }
            try:
                async with self.session.get(
                    f"{BASE_URL}/v1/device/data",
                    headers=headers,
                    timeout=REQUEST_TIMEOUT,
                ) as response:
                    if response.status in (401, 403):
                        self._clear_session()
                        if attempt == 0:
                            await self.login()
                            continue
                        raise AuthenticationError("Session rejected")
                    response.raise_for_status()
                    data = await response.json(content_type=None)
            except AuthenticationError:
                raise
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise CloudError("Measurement request failed") from err

            if isinstance(data, dict):
                if data.get("res_code") not in (None, 1):
                    self._clear_session()
                    if attempt == 0:
                        await self.login()
                        continue
                    raise CloudError("Measurement request rejected")
                data = data.get("data")

            if not isinstance(data, list):
                raise CloudError("Invalid measurement response")

            return [record for record in data if isinstance(record, dict)]

        raise AuthenticationError("Session rejected")
