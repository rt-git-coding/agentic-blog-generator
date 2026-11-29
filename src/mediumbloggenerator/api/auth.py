"""HTTP Basic authentication for the whole application."""

from __future__ import annotations

import base64
import binascii
import os
import secrets

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send


# Reachable without a login, so the host can check that the server is up.
PUBLIC_PATHS = {"/api/health"}


def get_credentials() -> tuple[str, str]:
    """Read the login from the environment. Refuse to run without one."""

    username = os.getenv("APP_USERNAME")
    password = os.getenv("APP_PASSWORD")

    if not username or not password:
        raise ValueError(
            "APP_USERNAME and APP_PASSWORD must be set in .env "
            "or in the server's environment variables."
        )

    return username, password


class BasicAuthMiddleware:
    """
    Require a username and password on every request.

    Written as plain ASGI middleware so that streaming
    responses pass through unchanged.
    """

    def __init__(
        self,
        app: ASGIApp,
        username: str,
        password: str,
    ) -> None:
        self.app = app
        self.expected = f"{username}:{password}".encode("utf-8")

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if (
            scope["type"] == "lifespan"
            or scope.get("path") in PUBLIC_PATHS
            or self._is_authorized(scope)
        ):
            await self.app(scope, receive, send)
            return

        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return

        response = PlainTextResponse(
            "Authentication required.",
            status_code=401,
            headers={
                "WWW-Authenticate": 'Basic realm="Blog Agent", charset="UTF-8"',
            },
        )
        await response(scope, receive, send)

    def _is_authorized(self, scope: Scope) -> bool:
        header = Headers(scope=scope).get("authorization", "")
        scheme, _, encoded = header.partition(" ")

        if scheme.lower() != "basic":
            return False

        try:
            supplied = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            return False

        # Constant-time comparison avoids leaking how much matched.
        return secrets.compare_digest(supplied, self.expected)
