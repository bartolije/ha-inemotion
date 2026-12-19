"""Client for the IN&motion cloud API (no Home Assistant imports)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import aiohttp

from .const import API_KEY, API_URL, APP_BUILD, APP_VERSION, BFF_URL

NOT_LOGGED_IN = "not logged in"

TIMEOUT = aiohttp.ClientTimeout(total=30)
# Error codes the API returns when the refresh token is no longer valid.
REFRESH_INVALID_CODES = {"NF00072", "RP00086"}


class InemotionError(Exception):
    """Base error."""


class InemotionAuthError(InemotionError):
    """Credentials or tokens rejected."""


class InemotionConnectionError(InemotionError):
    """Server unreachable or unexpected answer."""


@dataclass(frozen=True)
class Token:
    """Access and refresh tokens, expirations in Unix seconds."""

    access: str
    access_expires: int
    refresh: str
    refresh_expires: int

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> Token:
        """Build from the API `token` object."""
        return cls(
            data["access"],
            int(data["access_expiration_date"]),
            data["refresh_access"],
            int(data["refresh_access_expiration_date"]),
        )


class InemotionClient:
    """Minimal async client for the endpoints the app reads."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: Token | None = None,
        on_token: Callable[[Token], None] | None = None,
    ) -> None:
        """Initialize with an optional saved token and a callback for new ones."""
        self._session = session
        self.token = token
        self._on_token = on_token
        self._refresh_lock = asyncio.Lock()

    @staticmethod
    def _headers() -> dict[str, str]:
        return {
            "Client-Platform": "Android",
            "App-Version": APP_VERSION,
            "Build-Version": APP_BUILD,
            "Accept-Language": "en",
        }

    async def _raw(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        json: dict[str, Any] | None = None,
    ) -> tuple[int, Any]:
        try:
            async with self._session.request(
                method, url, headers=headers, json=json, timeout=TIMEOUT
            ) as resp:
                try:
                    body = await resp.json(content_type=None)
                except ValueError:
                    body = None
                return resp.status, body
        except (aiohttp.ClientError, TimeoutError) as err:
            raise InemotionConnectionError(str(err)) from err

    async def login(self, email: str, password: str) -> int:
        """Log in, store the token and return the account id."""
        status, body = await self._raw(
            "POST",
            f"{API_URL}user/login.json",
            {**self._headers(), "Api-Key": API_KEY},
            {"email": email, "password": password},
        )
        if status in (400, 401, 403, 404):
            raise InemotionAuthError(_message(body))
        data = _data(status, body)
        self._set_token(Token.from_api(data["token"]))
        return int(data["user"]["id"])

    async def refresh(self) -> None:
        """Exchange the refresh token for a new token pair."""
        if self.token is None:
            raise InemotionAuthError(NOT_LOGGED_IN)
        status, body = await self._raw(
            "POST",
            f"{API_URL}token/refresh.json",
            {**self._headers(), "Api-Key": API_KEY},
            {"refresh_token": self.token.refresh},
        )
        if status in (400, 401, 403) or _code(body) in REFRESH_INVALID_CODES:
            raise InemotionAuthError(_message(body))
        self._set_token(Token.from_api(_data(status, body)["token"]))

    def _set_token(self, token: Token) -> None:
        self.token = token
        if self._on_token:
            self._on_token(token)

    async def _get(self, url: str) -> Any:
        if self.token is None:
            raise InemotionAuthError(NOT_LOGGED_IN)
        if self.token.access_expires < time.time() + 60:
            await self._refresh_once(self.token)
        sent = self.token
        status, body = await self._raw(
            "GET", url, {**self._headers(), "Auth-Token": sent.access}
        )
        if status == HTTPStatus.UNAUTHORIZED:
            await self._refresh_once(sent)
            status, body = await self._raw(
                "GET", url, {**self._headers(), "Auth-Token": self.token.access}
            )
            if status == HTTPStatus.UNAUTHORIZED:
                raise InemotionAuthError(_message(body))
        return (
            body
            if url.startswith(BFF_URL) and status == HTTPStatus.OK
            else _data(status, body)
        )

    async def _refresh_once(self, stale: Token) -> None:
        async with self._refresh_lock:
            if self.token is stale:  # another request may have refreshed already
                await self.refresh()

    async def masters(self) -> list[dict[str, Any]]:
        """In&box units paired to the account."""
        return list((await self._get(f"{API_URL}masters.json"))["masters"])

    async def account_summary(self) -> dict[str, Any]:
        """Membership, options and billing summary."""
        return dict(await self._get(f"{API_URL}user/account/summary.json"))

    async def me(self) -> dict[str, Any]:
        """User profile."""
        return dict((await self._get(f"{API_URL}user/me.json"))["user"])

    async def rides_summary(self, modes: list[int]) -> dict[str, Any]:
        """Distance ridden over the last 12 months for these detection modes."""
        query = "&".join(f"detection_modes[]={m}" for m in modes)
        return dict(await self._get(f"{API_URL}dataviz/ridessummary.json?{query}"))

    async def inflations(self) -> list[dict[str, Any]]:
        """Airbag inflations recorded for the account."""
        return list(await self._get(f"{BFF_URL}inflations.json"))


def _data(status: int, body: Any) -> Any:
    if (
        status != HTTPStatus.OK
        or not isinstance(body, dict)
        or body.get("status") != "success"
    ):
        msg = f"HTTP {status}: {_message(body)}"
        raise InemotionConnectionError(msg)
    return body.get("data")


def _message(body: Any) -> str:
    if isinstance(body, dict):
        return str(body.get("message") or body.get("code") or body)
    return str(body)


def _code(body: Any) -> str | None:
    if isinstance(body, dict):
        data = body.get("data")
        if isinstance(data, dict) and "code" in data:
            return str(data["code"])
        return str(body["code"]) if "code" in body else None
    return None
