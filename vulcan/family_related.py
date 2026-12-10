"""Resolve related questions from saved library names and titles."""

from __future__ import annotations

import asyncio
import re
import sqlite3
from ipaddress import ip_address
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

from .hoard_link import fam_open, fam_related

APP = "vulcan"
SCOPE = {"sphere": "personal"}
URI_PREFIX = "hoard://vulcan/model/"
OPEN_PATH = "/library/#/modelo/{id}?family=1"
TITLE_CHARS = 120
RELATED_TIMEOUT = 4.0
_ADDRESS = re.compile(r"hoard://vulcan/(model|folder)/([1-9][0-9]{0,17})(?:#.*)?")


def model_uri(model_id: int) -> str:
    return f"{URI_PREFIX}{int(model_id)}"


def folder_uri(listing_id: int) -> str:
    return f"hoard://vulcan/folder/{int(listing_id)}"


def _question(services, uri):
    match = _ADDRESS.fullmatch(uri or "")
    if match is None:
        return None, None
    kind, serial = match.groups()
    ident = int(serial)
    if kind == "folder":
        listing = services.folder_listings.get_by_id(ident)
        if listing and listing["status"] in {"checked", "approved"}:
            return folder_uri(ident), _title(listing["title"])
        return None, None
    model = services.models.get(ident)
    if model is not None:
        return model_uri(ident), _title(model["name"])
    return None, None


def _title(value):
    text = " ".join((value or "").replace("_", " ").split())[:TITLE_CHARS].rstrip()
    return text if len(re.findall(r"[^\W_]+", text)) >= 2 else None


def _local_link(url, hostname):
    try:
        target = urlsplit(url or "")
        if target.scheme not in {"http", "https"} or not target.hostname or target.username is not None or target.password is not None:
            return False
        return target.hostname in {hostname, "localhost"} or ip_address(target.hostname).is_loopback
    except ValueError:
        return False


def install(app):
    """Serve the shared browser components and the library-specific question endpoint."""
    fam_open.install_fastapi(app)
    fam_related.install_fastapi(app, scope=SCOPE, exclude_app=APP)

    async def related_route(request):
        q = request.query_params
        try:
            limit = int(q.get("limit") or fam_related.DEFAULT_LIMIT)
        except ValueError:
            limit = fam_related.DEFAULT_LIMIT
        services = request.app.state.services
        try:
            uri, title = await asyncio.to_thread(_question, services, q.get("uri"))
        except (RuntimeError, OSError, sqlite3.Error):
            body = {"ok": False, "reason": "error", "items": []}
        else:
            if not uri:
                body = fam_related.declined("unknown_or_draft")
            elif not title:
                body = {"ok": True, "reason": "no_query", "items": []}
            else:
                body = await asyncio.to_thread(fam_related.related, uri=uri, title=title, scope=SCOPE,
                                               exclude_app=APP, limit=limit, timeout_s=RELATED_TIMEOUT)
                hostname = request.url.hostname
                body["apps"] = [{**entry, "url": "", "icon": entry.get("icon") if _local_link(entry.get("icon"), hostname) else ""}
                                for entry in body.get("apps", [])]
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    app.add_route(fam_related.RELATED_PATH, related_route, methods=["GET"], include_in_schema=False)
    routes = app.router.routes
    routes.insert(0, routes.pop())
