"""The variants of a piece over REST: read, relate, compare, send and the shared projects."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import variants
from .deps import services

router = APIRouter(prefix="/api")


class LinkBody(BaseModel):
    variant_of: int = Field(ge=1)
    kind: str = Field("", pattern="^(geometry|colour)?$")
    label: str = Field("", max_length=120)


def _guard(call):
    try:
        return call()
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/models/{model_id}/piece")
def get_piece(request: Request, model_id: int):
    return _guard(lambda: variants.piece(services(request), model_id))


@router.put("/models/{model_id}/piece")
def link_piece(request: Request, model_id: int, body: LinkBody):
    return _guard(lambda: variants.link(services(request), model_id, body.variant_of, body.kind, body.label))


@router.delete("/models/{model_id}/piece")
def unlink_piece(request: Request, model_id: int):
    return _guard(lambda: variants.unlink(services(request), model_id))


@router.get("/models/{model_id}/piece/preview")
def preview(request: Request, model_id: int):
    row = variants._row(services(request), model_id)
    path = Path(row["preview_path"]) if row and row["preview_path"] else None
    if path is None or not path.is_file():
        raise HTTPException(404, "This variant has no preview.")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/piece-comparison")
def comparison(request: Request, a: int = Query(ge=1), b: int = Query(ge=1), surface: bool = False,
               tolerance_mm: float = Query(0.1, gt=0, le=1000, allow_inf_nan=False)):
    return _guard(lambda: variants.compare(services(request), a, b, surface, tolerance_mm))


@router.post("/variant-deliveries")
def send(request: Request, body: variants.SendArgs):
    return _guard(lambda: variants.send(services(request), body))


@router.get("/shared-projects")
def shared_projects(query: str = Query("", max_length=200)):
    return variants.projects(query)
