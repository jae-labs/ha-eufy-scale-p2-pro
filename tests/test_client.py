"""Tests for EufyLife cloud client and automatic re-login."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest

from custom_components.eufy_scale_p2_pro.api.client import (
    AuthenticationError,
    Client,
    parse_customer_names,
)


class _FakeResponse:
    def __init__(self, status: int, body: Any) -> None:
        self.status = status
        self._body = body

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise AssertionError(f"Unexpected HTTP {self.status}")

    async def json(self, content_type: Any = None) -> Any:
        return self._body


class _FakeSession:
    def __init__(self, post_responses: list[_FakeResponse], get_responses: list[_FakeResponse]) -> None:
        self._post = list(post_responses)
        self._get = list(get_responses)
        self.post_calls = 0
        self.get_calls = 0

    def post(self, *args: Any, **kwargs: Any) -> _FakeResponse:
        self.post_calls += 1
        return self._post.pop(0)

    def get(self, *args: Any, **kwargs: Any) -> _FakeResponse:
        self.get_calls += 1
        return self._get.pop(0)


def _login_ok(token: str = "tok1", expires_in: int = 2592000) -> _FakeResponse:
    return _FakeResponse(
        200,
        {"res_code": 1, "access_token": token, "user_id": "u1", "expires_in": expires_in},
    )


def test_relogins_proactively_before_expiry() -> None:
    session = _FakeSession(
        post_responses=[_login_ok("tok1", 2592000), _login_ok("tok2", 2592000)],
        get_responses=[
            _FakeResponse(200, {"res_code": 1, "data": [{"product_code": "T9149"}]}),
            _FakeResponse(200, {"res_code": 1, "data": [{"product_code": "T9149"}]}),
        ],
    )
    client = Client(session, "a@example.com", "secret", "ie")  # type: ignore[arg-type]

    asyncio.run(client.measurements())
    assert session.post_calls == 1
    assert client.token == "tok1"

    client.expires_at = time.monotonic() + 100
    asyncio.run(client.measurements())
    assert session.post_calls == 2
    assert client.token == "tok2"


def test_relogins_on_http_401() -> None:
    session = _FakeSession(
        post_responses=[_login_ok("tok1"), _login_ok("tok2")],
        get_responses=[
            _FakeResponse(401, {}),
            _FakeResponse(200, {"res_code": 1, "data": [{"product_code": "T9149"}]}),
        ],
    )
    client = Client(session, "a@example.com", "secret", "ie")  # type: ignore[arg-type]

    records = asyncio.run(client.measurements())
    assert len(records) == 1
    assert session.post_calls == 2
    assert session.get_calls == 2
    assert client.token == "tok2"


def test_relogins_on_non_ok_res_code() -> None:
    session = _FakeSession(
        post_responses=[_login_ok("tok1"), _login_ok("tok2")],
        get_responses=[
            _FakeResponse(200, {"res_code": 26006, "message": "token expired"}),
            _FakeResponse(200, {"res_code": 1, "data": [{"product_code": "T9149"}]}),
        ],
    )
    client = Client(session, "a@example.com", "secret", "ie")  # type: ignore[arg-type]

    records = asyncio.run(client.measurements())
    assert len(records) == 1
    assert session.post_calls == 2
    assert session.get_calls == 2
    assert client.token == "tok2"


def test_raises_auth_error_when_credentials_rejected() -> None:
    session = _FakeSession(
        post_responses=[_FakeResponse(200, {"res_code": 26001, "message": "invalid password"})],
        get_responses=[],
    )
    client = Client(session, "a@example.com", "wrong", "ie")  # type: ignore[arg-type]

    with pytest.raises(AuthenticationError):
        asyncio.run(client.measurements())


def test_parse_customer_names() -> None:
    names = parse_customer_names(
        [
            {"id": "c1", "nick_name": "Luiz"},
            {"customer_id": "c2", "name": "Maria"},
            {"id": "c3", "name": "  "},
        ]
    )
    assert names == {"c1": "Luiz", "c2": "Maria"}
