"""CORS middleware that allows registered site domains.

``ALLOWED_ORIGINS`` still lists origins that are not sites, such as the
admin UI. Every active site's primary domain, additional domains, ``www``
host and subdomains are allowed as well, read from the database on demand.
"""

from __future__ import annotations

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.services.cors import origin_is_allowed

_ALL_METHODS = ("DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT")


class DynamicCORSMiddleware:
    """Apply CORS headers for static origins and registered site hosts."""

    def __init__(
        self,
        app: ASGIApp,
        allow_origins: list[str],
        allow_methods: list[str] | tuple[str, ...] = ("*",),
        allow_headers: list[str] | tuple[str, ...] = ("*",),
        allow_credentials: bool = True,
        max_age: int = 600,
    ) -> None:
        self.app = app
        self.allow_origins = list(allow_origins)
        self.allow_methods = _ALL_METHODS if "*" in allow_methods else tuple(allow_methods)
        self.allow_all_headers = "*" in allow_headers
        self.allow_headers = [header.lower() for header in allow_headers]
        self.allow_credentials = allow_credentials
        self.max_age = max_age

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin is None:
            await self.app(scope, receive, send)
            return

        allowed = await origin_is_allowed(origin, self.allow_origins)
        if scope["method"] == "OPTIONS" and "access-control-request-method" in headers:
            response = self._preflight(headers, origin, allowed)
            await response(scope, receive, send)
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start" and allowed:
                raw = list(message.get("headers", []))
                self._apply_allow(MutableHeaders(raw=raw), origin)
                message = {**message, "headers": raw}
            await send(message)

        await self.app(scope, receive, send_with_cors)

    def _apply_allow(self, headers: MutableHeaders, origin: str) -> None:
        headers["Access-Control-Allow-Origin"] = origin
        headers.add_vary_header("Origin")
        if self.allow_credentials:
            headers["Access-Control-Allow-Credentials"] = "true"

    def _preflight(self, request_headers: Headers, origin: str, allowed: bool) -> PlainTextResponse:
        requested_method = request_headers["access-control-request-method"]
        requested_headers = request_headers.get("access-control-request-headers")
        response_headers: dict[str, str] = {
            "Access-Control-Allow-Methods": ", ".join(self.allow_methods),
            "Access-Control-Max-Age": str(self.max_age),
        }
        failures: list[str] = []

        if allowed:
            response_headers["Access-Control-Allow-Origin"] = origin
            response_headers["Vary"] = "Origin"
            if self.allow_credentials:
                response_headers["Access-Control-Allow-Credentials"] = "true"
        else:
            failures.append("origin")

        if requested_method not in self.allow_methods:
            failures.append("method")

        if self.allow_all_headers and requested_headers is not None:
            response_headers["Access-Control-Allow-Headers"] = requested_headers
        elif requested_headers is not None:
            requested = [header.lower().strip() for header in requested_headers.split(",")]
            if any(header not in self.allow_headers for header in requested):
                failures.append("headers")
            else:
                response_headers["Access-Control-Allow-Headers"] = requested_headers

        if failures:
            return PlainTextResponse(
                "Disallowed CORS " + ", ".join(failures),
                status_code=400,
                headers=response_headers,
            )
        return PlainTextResponse("OK", status_code=200, headers=response_headers)
