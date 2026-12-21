"""The cuts and additions of a part over REST: the kept list, a preview before keeping and the changes a proposal brings."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import piece_edits, piece_proposals, print_weight
from .deps import services

router = APIRouter(prefix="/api")


class EditBody(BaseModel):
    op: str = Field(max_length=10)
    shape: dict
    label: str = Field("", max_length=120)


class PreviewBody(BaseModel):
    edits: list[EditBody] = Field(default_factory=list, max_length=30)
    params: dict[str, float] = Field(default_factory=dict, max_length=60)
    without: list[str] = Field(default_factory=list, max_length=60)


class WeightBody(BaseModel):
    material: str | None = None
    infill: float | None = None
    walls: int | None = None
    line_mm: float | None = None


def _guard(call):
    try:
        return call()
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


def _all(svc, model_id: int) -> dict:
    source = piece_edits.source_id(svc, model_id)
    model = svc.models.get(source)
    if model is None:
        raise LookupError(f"Model {model_id} does not exist.")
    return {"model_id": source, "name": model["name"], "edits": [{**e, "label": e["label"] or piece_proposals.describe(e)} for e in piece_edits.listed(svc, source)],
            "output_id": piece_edits.output_id(svc, source)}


@router.get("/models/{model_id}/edits")
def edits(request: Request, model_id: int):
    return _guard(lambda: _all(services(request), model_id))


@router.post("/models/{model_id}/edits")
def add(request: Request, model_id: int, body: EditBody):
    svc = services(request)

    def work():
        source = piece_edits.source_id(svc, model_id)
        edit = piece_edits.clean(body.model_dump())
        edit["label"] = edit["label"] or piece_proposals.describe(edit)
        last = [e["id"] for e in piece_edits.listed(svc, source)]
        piece_edits.change_list(svc, source, lambda: piece_edits.insert(svc, source, edit, after=last[-1] if last else None))
        return {**_all(svc, source), "added": edit["id"]}
    return _guard(work)


@router.put("/models/{model_id}/edits/{edit_id}")
def change(request: Request, model_id: int, edit_id: str, body: EditBody):
    svc = services(request)

    def work():
        source = piece_edits.source_id(svc, model_id)
        piece_edits.change_list(svc, source, lambda: piece_edits.replace(svc, source, edit_id, body.model_dump()))
        return _all(svc, source)
    return _guard(work)


@router.delete("/models/{model_id}/edits/{edit_id}")
def remove(request: Request, model_id: int, edit_id: str):
    svc = services(request)

    def work():
        source = piece_edits.source_id(svc, model_id)
        taken = next((e for e in piece_edits.listed(svc, source) if e["id"] == edit_id), None)
        piece_edits.change_list(svc, source, lambda: piece_edits.remove(svc, source, edit_id))
        return {**_all(svc, source), "removed": taken}
    return _guard(work)


@router.post("/models/{model_id}/edits/preview")
def preview(request: Request, model_id: int, body: PreviewBody):
    """What some edits would do over the part as it is now, without keeping them."""
    svc = services(request)

    def work():
        source = piece_edits.source_id(svc, model_id)
        kept = piece_edits.listed(svc, source)
        extra = [piece_edits.clean(e.model_dump()) for e in body.edits]
        spec = piece_proposals.with_params(svc, source, body.params)
        now = {"edits": kept, **({"spec": piece_edits.recipe_of(svc, source)} if spec else {})}
        return piece_edits.compared(svc, source, now, {"edits": [e for e in kept if e["id"] not in body.without] + extra, **({"spec": spec} if spec else {})})
    return _guard(work)


@router.get("/models/{model_id}/part-changes")
def waiting(request: Request, model_id: int, proposal: str = "", only: str | None = None):
    chosen = None if only is None else [i for i in only.split(",") if i]
    return _guard(lambda: piece_proposals.view(services(request), model_id, proposal, chosen))


@router.get("/part-changes/{digest}/{name}.stl")
def mesh(request: Request, digest: str, name: str):
    if not re.fullmatch(r"[0-9a-f]{24}", digest) or name not in ("common", "added", "removed"):
        raise HTTPException(404, "Not found.")
    path = piece_edits.views_dir(services(request)) / digest / f"{name}.stl"
    if not path.is_file():
        raise HTTPException(404, "Not found.")
    return FileResponse(path, media_type="model/stl", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/print-weight")
def weight(request: Request):
    return {"settings": print_weight.load(services(request).db), "materials": [{"id": k, "name": print_weight.NAMES[k], "density": v} for k, v in print_weight.DENSITY.items()]}


@router.put("/print-weight")
def set_weight(request: Request, body: WeightBody):
    svc = services(request)
    return _guard(lambda: {"settings": print_weight.save(svc.db, body.model_dump(exclude_none=True))})
