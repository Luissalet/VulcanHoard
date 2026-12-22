"""FastAPI application factory: request guard, API routers, static SPA. The guard, the error envelope, the health route
and the single-page-app server are the shared `hoard_link.guard` / `hoard_link.service`."""

from __future__ import annotations

import logging
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from . import __version__, family_milestones, family_related, piece_proposals
from .api import ROUTERS, make_agent_routes
from .config import Config
from .hoard_link import fam_proposals, family
from .hoard_link.copilot import install_copilot
from .hoard_link.guard import install_guard
from .hoard_link.service import health_router, install_error_handlers, install_spa
from .mesh_index import mesh_index_status
from .services import Services

STATIC_DIR = Path(__file__).resolve().parent / "static"
SERVICE = "vulcan-hoard"


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config.from_env()

    async def retry_shutdown():
        if hasattr(app.state, 'services'):
            await asyncio.to_thread(app.state.services.stop)
            await asyncio.to_thread(proposals.close)
            await app.state.services.link.aclose()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        services = Services(config)
        services.proposals = proposals
        app.state.services = services
        services.start()
        logging.getLogger("vulcan").info("Vulcan's Hoard %s — data in %s", __version__, config.data_dir)
        try:
            yield
        finally:
            await retry_shutdown()

    app = FastAPI(title="Vulcan's Hoard", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.config = config
    proposals = piece_proposals.make(config.data_dir, lambda: app.state.services)
    app.state.proposals = proposals                                  # the studio adds the pieces of its CAD module to them
    app.state.retry_shutdown = retry_shutdown
    # Hoard Link 0.4: this app on the family bus (agent.call events, calls to
    # siblings through the hub, the hoard_link block in /api/health).
    family.configure("vulcan", str(config.data_dir), token_file=str(config.token_path))

    install_guard(app, port_getter=lambda: config.port, allowed_hosts=config.allowed_hosts, allowed_env="VULCAN_ALLOWED_HOSTS")
    install_error_handlers(app)
    app.include_router(health_router(SERVICE, __version__, extra=lambda: {
        "dataDirConfigured": config.data_dir_configured,
        "mesh_index": mesh_index_status(),
    }))
    for router in (*ROUTERS, make_agent_routes(proposals)):
        app.include_router(router)
    fam_proposals.install_fastapi(app, proposals)
    install_copilot(app, "vulcan", config.data_dir, app_name="Vulcan's Hoard")
    family_related.install(app)         # model addresses: "Related across the family" on the model page
    family_milestones.install(app)      # what was printed between two dates, for the Hub's yearbook
    # manifest.webmanifest and sw.js are static files of the client build (client/public): the single-page-app server sends them.
    install_spa(app, STATIC_DIR)
    return app
