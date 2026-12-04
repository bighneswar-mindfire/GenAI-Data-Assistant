import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from mcp.server.transport_security import TransportSecuritySettings

from app.config import settings
from app.mcp_server.auth import ApiKeyMiddleware
from app.mcp_server.server import mcp

logger = logging.getLogger("app.mcp")

MCP_PATH = "/mcp"


def mount_mcp(app: FastAPI) -> None:
    """Serve the MCP server (streamable HTTP) at /mcp on an existing FastAPI app.

    Routes are added directly to the app (not via Mount) so the path is exactly `/mcp` with no
    redirect and the rest of the API keeps FastAPI's normal 404/JSON behaviour. The MCP session
    manager's lifespan is chained onto the app's own lifespan.
    """
    hosts = settings.mcp_allowed_hosts_list
    transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection="*" not in hosts,
        allowed_hosts=hosts,
        allowed_origins=settings.mcp_allowed_origins_list,
    )
    mcp_app = mcp.streamable_http_app(streamable_http_path=MCP_PATH, transport_security=transport_security)
    endpoint = next(route.endpoint for route in mcp_app.routes if getattr(route, "path", None) == MCP_PATH)

    if settings.mcp_api_key:
        endpoint = ApiKeyMiddleware(endpoint, settings.mcp_api_key)
    else:
        logger.warning("MCP_API_KEY is not set: %s is open to anyone who can reach this server", MCP_PATH)

    app.add_route(MCP_PATH, endpoint, include_in_schema=False)

    outer_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(inner_app):
        async with outer_lifespan(inner_app):
            async with mcp_app.router.lifespan_context(mcp_app):
                yield

    app.router.lifespan_context = lifespan
