"""Tests for EufyLife cloud client and automatic re-login."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import aiohttp
import pytest

from custom_components.eufy_scale_p2_pro.api import client as client_module
from custom_components.eufy_scale_p2_pro.api.client import (
    DEFAULT_TOKEN_TTL,
    AuthenticationError,
    Client,
    CloudError,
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
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class _FakeSession:
    def __init__(self, post_responses: list[_FakeResponse], get_responses: list[_FakeResponse]) -> None:
        self._post = list(post_responses)
        self._get = list(get_responses)
        self.post_calls = 0
        self.get_calls = 0
        self.measurement_headers: list[dict[str, str]] = []

    def post(self, *args: Any, **kwargs: Any) -> _FakeResponse:
        self.post_calls += 1
        return self._post.pop(0)

    def get(self, *args: Any, **kwargs: Any) -> _FakeResponse:
        self.get_calls += 1
        self.measurement_headers.append(dict(kwargs["headers"]))
        return self._get.pop(0)


def _login_ok(token: str = "tok1", expires_in: int = 2592000) -> _FakeResponse:
    return _FakeResponse(
        200,
        {"res_code": 1, "access_token": token, "user_id": "u1", "expires_in": expires_in},
    )


def test_relogins_proactively_before_expiry(monkeypatch) -> None:
    monkeypatch.setattr(client_module, "time", SimpleNamespace(monotonic=lambda: 400.0))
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

    client.expires_at = 400 + client_module.REFRESH_BUFFER
    asyncio.run(client.measurements())
    assert session.post_calls == 2
    assert client.token == "tok2"
    assert [(h["Uid"], h["Token"]) for h in session.measurement_headers] == [
        ("u1", "tok1"), ("u1", "tok2"),
    ]


def test_relogins_on_http_401() -> None:
    session = _FakeSession(
        post_responses=[_login_ok("tok1"), _login_ok("tok2")],
        get_responses=[
            _FakeResponse(401, {}),
            _FakeResponse(200, {"res_code": 1, "data": [{"product_code": "T9149", "profile_id": "fixture-a", "weight": 71.2}]}),
        ],
    )
    client = Client(session, "a@example.com", "secret", "ie")  # type: ignore[arg-type]

    records = asyncio.run(client.measurements())
    assert records == [{"product_code": "T9149", "profile_id": "fixture-a", "weight": 71.2}]
    assert session.post_calls == 2
    assert session.get_calls == 2
    assert client.token == "tok2"
    assert [(h["Uid"], h["Token"]) for h in session.measurement_headers] == [
        ("u1", "tok1"), ("u1", "tok2"),
    ]


def test_relogins_on_non_ok_res_code() -> None:
    session = _FakeSession(
        post_responses=[_login_ok("tok1"), _login_ok("tok2")],
        get_responses=[
            _FakeResponse(200, {"res_code": 26006, "message": "token expired"}),
            _FakeResponse(200, {"res_code": 1, "data": [{"product_code": "T9149", "profile_id": "fixture-b", "weight": 64.5}]}),
        ],
    )
    client = Client(session, "a@example.com", "secret", "ie")  # type: ignore[arg-type]

    records = asyncio.run(client.measurements())
    assert records == [{"product_code": "T9149", "profile_id": "fixture-b", "weight": 64.5}]
    assert session.post_calls == 2
    assert session.get_calls == 2
    assert client.token == "tok2"
    assert [(h["Uid"], h["Token"]) for h in session.measurement_headers] == [
        ("u1", "tok1"), ("u1", "tok2"),
    ]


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
            {"id": "c1", "nick_name": "Alex"},
            {"customer_id": "c2", "name": "Maria"},
            {"id": "c3", "name": "  "},
        ]
    )
    assert names == {"c1": "Alex", "c2": "Maria"}


def _client(session: _FakeSession) -> Client:
    return Client(session, "scale-user@example.invalid", "synthetic-password", "ie")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("expires_in", "ttl"),
    [
        (None, DEFAULT_TOKEN_TTL),
        ("no timestamp", DEFAULT_TOKEN_TTL),
        ({}, DEFAULT_TOKEN_TTL),
        (0, DEFAULT_TOKEN_TTL),
        ("120.5", 120.5),
        (1_800_000_120, 120),
        (1_799_999_999, 0),
    ],
)
def test_expiry_normalizes_absolute_and_relative_values(monkeypatch, expires_in, ttl) -> None:
    monkeypatch.setattr(
        client_module, "time", SimpleNamespace(time=lambda: 1_800_000_000, monotonic=lambda: 400.0)
    )
    client = _client(_FakeSession([], []))

    assert client._compute_expiry(expires_in) == 400 + ttl


@pytest.mark.parametrize("body", [[], {"res_code": 1, "user_id": "missing-token"}])
def test_login_rejects_malformed_response(body) -> None:
    client = _client(_FakeSession([_FakeResponse(200, body)], []))

    with pytest.raises(CloudError, match="login response"):
        asyncio.run(client.login())

    assert client.token is None
    assert client.user_id is None


@pytest.mark.parametrize("status", [401, 403])
def test_login_http_rejection_clears_previous_token(status) -> None:
    client = _client(_FakeSession([_login_ok(), _FakeResponse(status, {})], []))
    asyncio.run(client.login())

    with pytest.raises(AuthenticationError, match="Login rejected"):
        asyncio.run(client.login())

    assert client.token is None
    assert client.expires_at == 0


@pytest.mark.parametrize(
    "error",
    [
        aiohttp.ClientConnectionError("offline"),
        TimeoutError("timed out"),
        ValueError("invalid JSON"),
    ],
)
def test_login_wraps_transport_and_decoding_errors(error) -> None:
    client = _client(_FakeSession([_FakeResponse(200, error)], []))

    with pytest.raises(CloudError, match="Login request failed") as raised:
        asyncio.run(client.login())

    assert raised.value.__cause__ is error


def test_login_merges_names_and_valid_session_skips_reauthentication() -> None:
    first = _FakeResponse(
        200,
        {
            "res_code": 1,
            "access_token": "first",
            "user_id": "u1",
            "customers": ["junk", {"id": 123, "nickname": " First "}],
        },
    )
    second = _FakeResponse(
        200,
        {
            "res_code": 1,
            "access_token": "second",
            "user_id": "u1",
            "customers": [{"customer_id": "second", "name": "Second"}],
        },
    )
    session = _FakeSession(
        [first, second], [_FakeResponse(200, [{}, "malformed", {"product_code": "T9149"}])]
    )
    client = _client(session)
    asyncio.run(client.login())
    asyncio.run(client.login())

    assert asyncio.run(client.measurements()) == [{}, {"product_code": "T9149"}]
    assert session.post_calls == 2
    assert session.get_calls == 1
    assert client.token == "second"
    assert client.customer_names == {"123": "First", "second": "Second"}
    assert parse_customer_names({"id": "not-a-list"}) == {}


@pytest.mark.parametrize(
    ("rejection", "error", "message"),
    [
        (_FakeResponse(403, {}), AuthenticationError, "Session rejected"),
        (_FakeResponse(200, {"res_code": 26006}), CloudError, "Measurement request rejected"),
    ],
)
def test_measurement_rejection_after_one_relogin_is_not_retried(rejection, error, message) -> None:
    session = _FakeSession([_login_ok("first"), _login_ok("second")], [rejection, rejection])
    client = _client(session)

    with pytest.raises(error, match=message):
        asyncio.run(client.measurements())

    assert session.post_calls == session.get_calls == 2
    assert client.token is None
    assert client.expires_at == 0


@pytest.mark.parametrize("body", [{"data": {}}, "not-a-list"])
def test_measurement_rejects_malformed_body(body) -> None:
    session = _FakeSession([_login_ok()], [_FakeResponse(200, body)])

    with pytest.raises(CloudError, match="Invalid measurement response"):
        asyncio.run(_client(session).measurements())

    assert session.get_calls == 1
    assert session.post_calls == 1


@pytest.mark.parametrize(
    "error",
    [
        aiohttp.ClientConnectionError("offline"),
        TimeoutError("timed out"),
        ValueError("invalid JSON"),
    ],
)
def test_measurement_wraps_transport_and_decoding_errors(error) -> None:
    session = _FakeSession([_login_ok()], [_FakeResponse(200, error)])

    with pytest.raises(CloudError, match="Measurement request failed") as raised:
        asyncio.run(_client(session).measurements())

    assert raised.value.__cause__ is error
    assert session.get_calls == 1
