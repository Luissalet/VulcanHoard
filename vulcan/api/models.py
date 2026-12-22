"""Models: paginated listing with filters, detail, edits, thumbnail, original file (with Range), listing, search, dupes."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from .. import piece_edits, print_weight
from ..family_related import model_uri
from ..search import SORT_NAMES, Filters
from .deps import services
from ..model_comparison import CompareArgs, Units, compare_models, read_model

router = APIRouter(prefix="/api")

MEDIA = {"stl": "model/stl", "obj": "model/obj", "3mf": "model/3mf", "glb": "model/gltf-binary", "gltf": "model/gltf+json"}


class ListQuery(BaseModel):
    q: str = Field("", max_length=300)
    root: int | None = Field(None, ge=1)
    format: str | None = Field(None, max_length=40, description="stl, obj, 3mf, glb, gltf, fbx or a comma-separated list.")
    tag: str | None = Field(None, max_length=300, description="One tag or a comma-separated list (all must match).")
    collection: str | None = Field(None, max_length=300)
    album: int | None = Field(None, ge=1)
    watertight: bool | None = None
    has_listing: bool | None = None
    dupes: bool = False
    status: str | None = Field(None, pattern="^(ok|error|skipped)$")
    size_min: int | None = Field(None, ge=0)
    size_max: int | None = Field(None, ge=0)
    bbox_min: float | None = Field(None, ge=0)
    bbox_max: float | None = Field(None, ge=0)
    triangles_min: int | None = Field(None, ge=0)
    triangles_max: int | None = Field(None, ge=0)
    sort: str = Field("name", pattern="^(" + "|".join(s.replace("-", r"\-") for s in SORT_NAMES) + ")$")
    limit: int = Field(60, ge=1, le=500)
    offset: int = Field(0, ge=0)
    group: str | None = Field(None, pattern="^(copies|shelf)$", description="copies: equal files once, with how many there are; shelf: also what one job left behind, once.")
    job: str | None = Field(None, max_length=600, description="Only what this job left (a key of the jobs in /api/models/facets).")
    same: int | None = Field(None, ge=1, description="Every file equal to this model, one by one.")

    def filters(self) -> Filters:
        return Filters(q=self.q, root_id=self.root, format=self.format, tag=self.tag, collection=self.collection, album_id=self.album,
                       watertight=self.watertight, has_listing=self.has_listing, dupes_only=self.dupes, status=self.status,
                       size_min=self.size_min, size_max=self.size_max, bbox_min=self.bbox_min, bbox_max=self.bbox_max,
                       triangles_min=self.triangles_min, triangles_max=self.triangles_max, sort=self.sort, limit=self.limit, offset=self.offset,
                       group=self.group, job=self.job, same=self.same)


class ModelPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=300)
    tags: list[str] | None = Field(None, max_length=100)
    notes: str | None = Field(None, max_length=20000)
    collection: str | None = Field(None, max_length=300)


class ListingIn(BaseModel):
    title: str | None = Field(None, max_length=300)
    description: str | None = Field(None, max_length=20000)
    tags: list[str] | None = Field(None, max_length=100)
    category: str | None = Field(None, max_length=200)
    price_hint: str | None = Field(None, max_length=100)
    language: str | None = Field(None, max_length=10)
    source: str = Field("manual", pattern="^(manual|assistant)$")


def _model_or_404(svc, model_id: int) -> dict:
    model = svc.models.get(model_id)
    if model is None:
        raise HTTPException(404, "Model not found.")
    return model


@router.get("/models")
def list_models(request: Request, query: Annotated[ListQuery, Query()]):
    return services(request).search.query(query.filters())


@router.get("/models/facets")
def facets(request: Request):
    return services(request).search.facets()


@router.post('/model-comparison')
def model_comparison(request: Request, body: CompareArgs):
    return compare_models(services(request), body)


@router.get('/models/{model_id}/comparison-mesh')
def comparison_mesh(request: Request, model_id: int, units: Units = 'auto', sha: str | None = None):
    mesh, source = read_model(services(request), model_id, units, expected_sha=sha)
    return Response(mesh.export(file_type='stl'), media_type='model/stl',
                    headers={'X-Source-Sha256': source['sha256'], 'Cache-Control': 'no-store'})


@router.get("/search")
def search(request: Request, query: Annotated[ListQuery, Query()]):
    if query.sort == "name" and query.q.strip():
        query.sort = "relevance"
    return services(request).search.query(query.filters())


@router.get("/models/{model_id}")
def get_model(request: Request, model_id: int):
    svc = services(request)
    model = _model_or_404(svc, model_id)
    ref = model_uri(model_id)
    svc.knowledge.observe(ref)
    return {**model, "ref": ref, "print_weight": print_weight.of_model(model, print_weight.load(svc.db)) if max(model["bbox"] or [0]) <= 1500 else None,
            "has_recipe": piece_edits.recipe_of(svc, model_id) is not None, "listing": svc.listings.get(model_id), "dupes": svc.dupes.for_model(model), "albums": svc.albums.for_model(model_id)}


@router.get("/models/{model_id}/similar")
def similar_models(request: Request, model_id: int, limit: int = Query(10, ge=1, le=50),
                   minimum_score: float = Query(0.75, ge=0.5, le=1.0)):
    svc = services(request)
    model = _model_or_404(svc, model_id)
    matches = svc.dupes.similar_shapes(model, limit=limit, minimum_score=minimum_score)
    return {"model_id": model_id, "matches": matches, "count": len(matches),
            "note": "Only closed meshes can be compared by filled shape; scores suggest similarity, not duplicate status."}


@router.patch("/models/{model_id}")
def patch_model(request: Request, model_id: int, body: ModelPatch):
    svc = services(request)
    model = svc.models.patch(model_id, body.model_dump())
    if model is None:
        raise HTTPException(404, "Model not found.")
    return model


@router.delete("/models/{model_id}")
def delete_model(request: Request, model_id: int, exclude: bool = False, dry_run: bool = False):
    """Remove a model from the library. Files in Vulcan's data folder go with it; a user's file is never deleted."""
    from ..model_delete import delete_model as remove

    try:
        return remove(services(request), model_id, exclude=exclude, dry_run=dry_run)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.get("/models/{model_id}/thumb")
def thumb(request: Request, model_id: int):
    model = _model_or_404(services(request), model_id)
    path = Path(model["thumb_path"]) if model["thumb_path"] else None
    if path is None or not path.is_file():
        return Response(status_code=204)
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/models/{model_id}/file")
def file(request: Request, model_id: int):
    model = _model_or_404(services(request), model_id)
    path = Path(model["path"])
    if not path.is_file():
        raise HTTPException(404, "The file is no longer on disk.")
    return FileResponse(path, media_type=MEDIA.get(model["format"], "application/octet-stream"), filename=path.name,
                        content_disposition_type="inline", headers={"Accept-Ranges": "bytes"})


@router.get("/models/{model_id}/glb")
def glb(request: Request, model_id: int):
    """A library GLB, glTF (external buffers and textures packed) or FBX (converted with Blender, cached) as one GLB for the viewer."""
    model = _model_or_404(services(request), model_id)
    path = Path(model["path"])
    if not path.is_file():
        raise HTTPException(404, "The file is no longer on disk.")
    headers = {"Cache-Control": "no-cache"}
    if model["format"] == "glb":
        return FileResponse(path, media_type="model/gltf-binary", filename=path.name, content_disposition_type="inline", headers=headers)
    if model["format"] == "gltf":
        from ..asset_animation import Doc
        try:
            return Response(Doc.load(path).to_glb(), media_type="model/gltf-binary", headers=headers)
        except (ValueError, KeyError, OSError) as error:
            raise HTTPException(400, f"The glTF could not be packed: {error}") from error
    if model["format"] == "fbx":
        from ..geometry import fbx_as_glb
        try:
            converted = fbx_as_glb(path)
        except RuntimeError as error:
            raise HTTPException(503, str(error)) from error
        return FileResponse(converted, media_type="model/gltf-binary", filename=f"{path.stem}.glb", content_disposition_type="inline", headers=headers)
    raise HTTPException(400, "Only GLB, glTF and FBX models have a GLB view.")


@router.get("/models/{model_id}/listing")
def get_listing(request: Request, model_id: int):
    svc = services(request)
    _model_or_404(svc, model_id)
    return {"listing": svc.listings.get(model_id)}


@router.put("/models/{model_id}/listing")
def put_listing(request: Request, model_id: int, body: ListingIn):
    svc = services(request)
    _model_or_404(svc, model_id)
    data = body.model_dump(exclude={"source"})
    return {"listing": svc.listings.set(model_id, data, body.source)}


@router.delete("/models/{model_id}/listing")
def delete_listing(request: Request, model_id: int):
    svc = services(request)
    _model_or_404(svc, model_id)
    return {"ok": svc.listings.remove(model_id)}


@router.get("/dupes")
def dupes(request: Request, kind: str = Query("exact", pattern="^(exact|near)$"), limit: int = Query(200, ge=1, le=2000)):
    svc = services(request)
    groups = svc.dupes.exact(limit) if kind == "exact" else svc.dupes.near(limit)
    return {"kind": kind, "groups": groups, "count": len(groups)}
