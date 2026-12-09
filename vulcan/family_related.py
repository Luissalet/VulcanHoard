"""Family address and "Related across the family" for a model of the library.

A model is ``hoard://vulcan/model/<id>`` and the library opens it at ``#/modelo/<id>`` (``x-family.open`` in
``faustus-plugin.json``, which also declares where the items of the hosted modules open). On top of the shared routes
(:func:`fam_related.install_fastapi`):

* **The question is built here, from the stored model**: its name plus its collection (the last folder of it), never
  what the page sends. ``title`` and ``text`` from the browser are ignored; no path, note, listing or tag travels.
* **A URI that names no model of this library asks nothing** (``reason: no_query``).
* **The scope is imposed**: models live in the personal sphere, whatever the page's ``scope`` parameter says, and this
  app's own items are left out.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any, Callable, Optional

from .hoard_link import fam_related

APP = "vulcan"
SCOPE = {"sphere": "personal"}
URI_PREFIX = "hoard://vulcan/model/"
OPEN_PATH = "/library/#/modelo/{id}"
TITLE_CHARS = 120
TAG_CHARS = 40
_ID = re.compile(r"^\d{1,18}$")


def model_uri(model_id: Any) -> str:
    return f"{URI_PREFIX}{int(model_id)}"


def model_id_of(uri: Any) -> Optional[int]:
    text = str(uri or "").strip().split("#", 1)[0]
    if not text.startswith(URI_PREFIX) or not _ID.match(text[len(URI_PREFIX):]):
        return None
    return int(text[len(URI_PREFIX):])


def _clip(value: Any, limit: int) -> str:
    return " ".join(str(value or "").replace("_", " ").split())[:limit].rstrip()


def question_for(lookup: Callable[[int], Optional[dict[str, Any]]], uri: Any) -> dict[str, Any]:
    """``{"uri", "title", "text"}`` asked for this model: its name and its collection. Nothing for an unknown one."""
    ident = model_id_of(uri)
    model = None
    if ident is not None:
        try:
            model = lookup(ident)
        except Exception:  # noqa: BLE001 - an unknown id asks nothing
            model = None
    if not isinstance(model, dict) or model.get("id") is None:
        return {"uri": None, "title": None, "text": None}
    collection = str(model.get("collection") or "").replace("\\", "/").strip("/")
    tag = _clip(collection.rsplit("/", 1)[-1], TAG_CHARS)
    return {"uri": model_uri(model["id"]), "title": _clip(model.get("name"), TITLE_CHARS) or None, "text": tag or None}


def install(app: Any) -> dict[str, Any]:
    """The shared routes (open, element) plus this app's own ``GET /api/family/related`` ahead of the shared one."""
    from starlette.responses import JSONResponse

    installed = fam_related.install_fastapi(app, scope=SCOPE, exclude_app=APP)

    async def related_route(request: Any) -> Any:
        q = request.query_params
        try:
            limit = int(q.get("limit") or fam_related.DEFAULT_LIMIT)
        except ValueError:
            limit = fam_related.DEFAULT_LIMIT
        models = request.app.state.services.models
        asked = await asyncio.to_thread(question_for, models.get, q.get("uri"))
        body = await asyncio.to_thread(fam_related.related, uri=asked["uri"], title=asked["title"], text=asked["text"],
                                       scope=SCOPE, exclude_app=APP, limit=limit)
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    routes = app.router.routes
    before = len(routes)
    app.add_route(fam_related.RELATED_PATH, related_route, methods=["GET"], include_in_schema=False)
    ours = routes[before:]
    del routes[before:]
    routes[0:0] = ours                  # ahead of the shared route of the same path (and of the SPA catch-all)
    return {**installed, "question": "model name and collection", "scope": SCOPE}