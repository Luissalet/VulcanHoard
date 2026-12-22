"""Pieces for sale over REST: the queue of photos and checks, and the files it makes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from ..product import studio
from ..product.tools import CheckArgs, PrepareArgs, options_of, run_check
from .deps import services

router = APIRouter(prefix="/api/products")
TYPES = {".jpg": "image/jpeg", ".mp4": "video/mp4", ".3mf": "model/3mf", ".json": "application/json"}


def _guard(call):
    try:
        return call()
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/looks")
def looks():
    return studio.looks()


@router.get("/scan")
def scan(request: Request, folder: str = Query(..., max_length=2000), group: str = Query("auto", max_length=10)):
    """What a folder would give, before starting."""
    return {"products": _guard(lambda: services(request).products.items(folder, group=group))}


@router.post("/check")
def check(request: Request, body: CheckArgs):
    return _guard(lambda: run_check(services(request), body))


@router.get("/jobs")
def jobs(request: Request):
    return {"jobs": services(request).products.list()}


@router.post("/jobs")
def start(request: Request, body: PrepareArgs):
    svc = services(request)
    return _guard(lambda: svc.products.start(svc.products.items(body.folder, body.paths, body.ids, body.group, body.names), options_of(body), body.title))


@router.get("/jobs/{job_id}")
def job(request: Request, job_id: str):
    return _guard(lambda: services(request).products.view(job_id))


@router.post("/jobs/{job_id}/cancel")
def cancel(request: Request, job_id: str):
    return _guard(lambda: services(request).products.cancel(job_id))


@router.post("/jobs/{job_id}/resume")
def resume(request: Request, job_id: str):
    return _guard(lambda: services(request).products.resume(job_id))


@router.get("/files/{output}/{name}")
def file(request: Request, output: str, name: str):
    path = _guard(lambda: services(request).products.file(output, name))
    return FileResponse(path, media_type=TYPES.get(path.suffix.lower(), "application/octet-stream"), headers={"Cache-Control": "private, max-age=3600"})
