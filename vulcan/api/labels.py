"""Printed labels, what a model was made for and printing it again, over REST."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from .. import print_recipes
from ..hoard_link import family
from ..label_agent_tools import AgainArgs, Args, ForLinkArgs, LabelArgs, MakeArgs, RecipeArgs, run_again, run_for_link, run_make, run_plan, run_recipe
from .deps import services

router = APIRouter(prefix="/api")


def _guard(call):
    try:
        return call()
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/labels3d/plan")
def plan(request: Request, body: LabelArgs):
    return _guard(lambda: run_plan(services(request), body))


@router.post("/labels3d")
def make(request: Request, body: MakeArgs):
    return _guard(lambda: run_make(services(request), body))


@router.get("/labels3d/stl/{name}")
def stl(request: Request, name: str):
    folder = services(request).config.data_dir / "labels3d"
    path = folder / name
    if Path(name).name != name or not name.endswith(".stl") or not path.is_file():
        raise HTTPException(404, "That file does not exist.")
    return FileResponse(path, media_type="model/stl", filename=name)


@router.get("/models/{model_id}/print")
def recipe(request: Request, model_id: int):
    return _guard(lambda: print_recipes.get_recipe(services(request), model_id))


class RecipeBody(Args):
    set: dict | None = None
    from_file: str | None = None


@router.put("/models/{model_id}/print")
def save_recipe(request: Request, model_id: int, body: RecipeBody):
    return _guard(lambda: run_recipe(services(request), RecipeArgs(id=model_id, **body.model_dump())))


class AgainBody(Args):
    copies: int = 1
    slicer: str | None = None
    for_ref: str | None = None
    dry_run: bool = False


@router.post("/models/{model_id}/print")
def again(request: Request, model_id: int, body: AgainBody):
    return _guard(lambda: run_again(services(request), AgainArgs(id=model_id, **body.model_dump())))


class LinkBody(Args):
    ref: str
    name: str = ""
    label: str = ""
    remove: bool = False


@router.post("/models/{model_id}/made-for")
def made_for(request: Request, model_id: int, body: LinkBody):
    return _guard(lambda: run_for_link(services(request), ForLinkArgs(id=model_id, **body.model_dump())))


@router.get("/home-things")
def home_things(q: str):
    """Things of the home by name, to say what a model was made for."""
    answer = family.call("homehoard", "home_find_item", {"query": q[:200], "limit": 10}, timeout=12)
    if not answer.get("ok"):
        return {"ok": False, "things": []}
    found = answer.get("result") or {}
    return {"ok": True, "things": [{"ref": m.get("uri") or f"hoard://homehoard/item/{m['id']}", "name": m.get("name"), "where": m.get("location")} for m in found.get("matches") or []]}

