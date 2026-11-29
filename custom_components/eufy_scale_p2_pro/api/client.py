"""Read EufyLife measurements."""
import time
import aiohttp

BASE = "https://api.eufylife.com"
CLIENT_ID = "eufy-app"
CLIENT_SECRET = "8FHf22gaTKu7MZXqz5zytw"


class CloudError(Exception):
    """Cloud request failed."""


class AuthenticationError(CloudError):
    """Authentication rejected."""


class Client:
    def __init__(self, session, email, password, country):
        self.session, self.email, self.password = session, email, password
        self.country = country.upper()
        self.token = self.user_id = None
        self.expires_at = 0

    async def login(self):
        headers = {"User-Agent": "EufyLife-Android-3.3.12", "Category": "Health", "Language": "en", "Timezone": "UTC", "Country": self.country}
        payload = {"client_id": CLIENT_ID, "client_Secret": CLIENT_SECRET, "email": self.email, "password": self.password, "ab": self.country.lower(), "un_subscribe_flag": True}
        try:
            async with self.session.post(f"{BASE}/v1/user/v2/email/login/", headers=headers, json=payload, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status in (401, 403):
                    raise AuthenticationError("Login rejected")
                response.raise_for_status()
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CloudError("Login request failed") from err
        if not isinstance(data, dict):
            raise CloudError("Invalid login response")
        if data.get("res_code") != 1:
            raise AuthenticationError("Login rejected")
        if not isinstance(data.get("access_token"), str) or not isinstance(data.get("user_id"), str):
            raise CloudError("Incomplete login response")
        self.token, self.user_id = data["access_token"], data["user_id"]
        self.expires_at = time.time() + int(data.get("expires_in") or 2592000)

    async def measurements(self):
        if not self.token or time.time() >= self.expires_at - 300:
            await self.login()
        for attempt in range(2):
            headers = {"Uid": self.user_id, "Token": self.token, "User-Agent": "Eufylife-iOS-3.3.7-281", "Accept": "*/*"}
            try:
                async with self.session.get(f"{BASE}/v1/device/data", headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as response:
                    if response.status in (401, 403):
                        if not attempt:
                            await self.login()
                            continue
                        raise AuthenticationError("Session rejected")
                    response.raise_for_status()
                    data = await response.json(content_type=None)
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise CloudError("Measurement request failed") from err
            if isinstance(data, dict):
                if data.get("res_code") not in (None, 1):
                    raise CloudError("Measurement request rejected")
                data = data.get("data")
            if not isinstance(data, list):
                raise CloudError("Invalid measurement response")
            return [record for record in data if isinstance(record, dict)]
        raise AuthenticationError("Session rejected")
