"""Private remote transport for a single-owner Splitser instance."""

from __future__ import annotations

import hmac
import ipaddress
import json
import os
from pathlib import Path

import uvicorn
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse


class PrivateEndpoint:
    """Authenticate every MCP request before passing it to the SDK."""

    def __init__(self, app, token: str, prefixes=()):
        if len(token) < 32 or not token.isascii():
            raise ValueError("SPLITSER_MCP_TOKEN must be at least 32 ASCII characters")
        self.app = app
        self.expected = ("Bearer " + token).encode("ascii")
        self.prefixes = tuple(ipaddress.ip_network(prefix) for prefix in prefixes)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = scope.get("headers", [])
        if scope["path"] != "/mcp":
            response = JSONResponse({"error": "Not found"}, status_code=404)
        else:
            auth = [value for key, value in headers if key == b"authorization"]
            if len(auth) != 1 or not hmac.compare_digest(auth[0], self.expected):
                response = JSONResponse(
                    {"error": "Unauthorized"},
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                )
            elif self.prefixes and not self._trusted_visitor(headers):
                response = JSONResponse({"error": "Forbidden"}, status_code=403)
            else:
                return await self.app(scope, receive, send)
        await response(scope, receive, send)

    def _trusted_visitor(self, headers):
        # Trust this header ONLY on the private Unix socket mounted in cloudflared.
        addresses = [value for key, value in headers if key == b"cf-connecting-ip"]
        if len(addresses) != 1:
            return False
        try:
            address = ipaddress.ip_address(addresses[0].decode("ascii"))
        except ValueError, UnicodeError:
            return False
        return any(address in network for network in self.prefixes)


def build_app(server, *, token: str, host: str, prefixes=()):
    app = server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[host],
            allowed_origins=[f"https://{host}"],
        ),
        max_request_body_size=1024 * 1024,
    )
    return PrivateEndpoint(app, token, prefixes)


def load_prefixes(path: str) -> list[str]:
    with open(path, encoding="utf-8") as file:
        entries = json.load(file)["prefixes"]
    prefixes = [entry.get("ipv4Prefix") or entry.get("ipv6Prefix") for entry in entries]
    if not prefixes or any(not prefix for prefix in prefixes):
        raise ValueError("A nonempty official connector CIDR list is required")
    return prefixes


def run(server):
    """Serve on a private socket; never publish an unrestricted TCP port."""
    token = os.environ.get("SPLITSER_MCP_TOKEN", "")
    host = os.environ["SPLITSER_MCP_HOST"]
    socket = Path(os.environ.get("SPLITSER_MCP_SOCKET", "/run/splitser-mcp/mcp.sock"))
    prefixes = load_prefixes(os.environ["SPLITSER_MCP_IP_RANGES_FILE"])
    app = build_app(server, token=token, host=host, prefixes=prefixes)
    # Cookie jar and socket are owned by the unprivileged container user.
    os.umask(0o077)
    uvicorn.run(app, uds=str(socket), access_log=False, proxy_headers=False)
