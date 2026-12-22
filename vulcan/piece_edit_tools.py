"""The MCP tools that cut, add and look at the changes of a part, and the weight settings."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from . import piece_edits, piece_proposals, print_weight
from .family_related import model_uri
from .hoard_link.agentkit import Tool, ann

SHAPES = ("A CAD node as in cad_spec_schema (box, cylinder, extrude, rotate, translate...) in the file's millimetres; or "
          "{type: 'drill', at: [x,y,z], direction: outward normal [x,y,z], diameter, depth? (through when omitted), countersink?: head diameter}; "
          "or {type: 'model', model_id, at: [x,y,z] of its foot, angles?, scale?} to use another library part. "
          "trim: {axis, at, keep: below|above}. scale: {factor: n or [x,y,z]}.")


OPS = {"hole": "cut", "drill": "cut", "subtract": "cut", "remove_material": "cut", "union": "add", "join": "add", "resize": "scale"}
SHAPE_KEYS = {"type", "at", "direction", "diameter", "depth", "countersink", "model_id", "angles", "axis", "keep", "factor", "size", "radius", "height", "children", "child"}


def _number(value):
    """The number of a part, also from its family address."""
    found = re.fullmatch(r"(?:hoard://vulcan/model/)?(\d+)", value.strip()) if isinstance(value, str) else None
    return int(found.group(1)) if found else value


PartId = Annotated[int, BeforeValidator(_number)]


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Edit(Args):
    op: Literal["cut", "add", "trim", "scale"] | None = Field(None, description="cut takes material away, add joins it, trim cuts flat, scale resizes.")
    shape: dict[str, Any] | None = Field(None, description=SHAPES)
    label: str = Field("", max_length=120, description="A short name the person reads, e.g. «Agujero para el tornillo».")
    reason: str = Field("", max_length=300, description="Why, in one sentence.")
    id: str | None = Field(None, max_length=40, description="An edit already kept, to change it.")
    remove: str | None = Field(None, max_length=40, description="The id of a kept edit to take away (alone).")

    @model_validator(mode="before")
    @classmethod
    def _as_meant(cls, value):
        """``{op: "hole", at, direction, diameter_mm}`` says the same as a cut whose shape is a drill."""
        if not isinstance(value, dict):
            return value
        out = {k.removesuffix("_mm") if k.removesuffix("_mm") in SHAPE_KEYS else k: v for k, v in value.items()}
        shape = dict(out.get("shape") or {}) if isinstance(out.get("shape"), dict) or not out.get("shape") else None
        if shape is None:
            return value
        shape = {k.removesuffix("_mm") if isinstance(k, str) else k: v for k, v in shape.items()}
        for key in [k for k in out if k in SHAPE_KEYS]:
            shape.setdefault(key, out.pop(key))
        op = str(out.get("op") or "").lower()
        if op in ("hole", "drill") or shape.get("type") == "hole":
            shape["type"] = "drill"
        if op in OPS:
            out["op"] = OPS[op]
        if shape:
            out["shape"] = shape
        return out


class PieceEditArgs(Args):
    id: PartId = Field(ge=1, description="Library model id.")
    edits: list[Edit] = Field(min_length=1, max_length=30)
    request: str = Field("", max_length=500, description="What the person asked for, in their words.")
    apply: bool = Field(False, description="true writes them at once. By default they wait on the part as a proposal, seen over it, for the person to keep or discard.")
    image: bool = Field(True, description="Return a picture of the part with what goes in red and what comes in amber.")


class PieceChangesArgs(Args):
    id: PartId = Field(ge=1, description="Library model id.")
    proposal: str = Field("", max_length=60, description="Only this proposal.")
    image: bool = Field(True, description="Return the picture of the change over the part.")


class WeightArgs(Args):
    material: str | None = Field(None, max_length=20, description=", ".join(print_weight.DENSITY))
    infill: float | None = Field(None, ge=0, le=1, description="0 to 1; 0.15 is 15 %.")
    walls: int | None = Field(None, ge=0, le=20)
    line_mm: float | None = Field(None, ge=0.1, le=2, description="Width of a printed line.")


def run_edit(services, args: PieceEditArgs) -> dict:
    model_id = piece_edits.source_id(services, args.id)
    changes = piece_proposals.edit_changes(services, model_id, [e.model_dump(exclude_none=True) for e in args.edits])
    if args.apply:
        def write():
            last = [e["id"] for e in piece_edits.listed(services, model_id)][-1:]
            for change in changes:
                ident = change["path"].split("/")[1]
                if change.get("op") == "delete":
                    piece_edits.remove(services, model_id, ident)
                elif change.get("op") == "insert":
                    piece_edits.insert(services, model_id, change["after"], after=last[0] if last else None)
                    last = [ident]
                else:
                    piece_edits.replace(services, model_id, ident, change["after"])
        done = piece_edits.change_list(services, model_id, write)
        return {"ok": True, "applied": True, "id": model_id, "edits": done["edits"], "result": done["output"] and
                {"id": done["output"]["id"], "ref": model_uri(done["output"]["id"]), "bbox_mm": done["output"]["bbox"], "volume_cm3": done["output"]["volume_cm3"]}}
    opened = services.proposals.open(model_uri(model_id), args.request or "Cambios en la pieza", agent="assistant", bind=False, changes=changes)
    try:
        seen = piece_proposals.view(services, model_id, opened["id"])
    except (ValueError, LookupError):
        services.proposals.withdraw(opened["id"])
        raise
    services.proposals.ready(opened["id"])
    return {"ok": True, "applied": False, "id": model_id, "proposal": opened["id"], **piece_proposals.seen_by_agent(services, seen, args.image)}


def run_changes(services, args: PieceChangesArgs) -> dict:
    model_id = piece_edits.source_id(services, args.id)
    seen = piece_proposals.view(services, model_id, args.proposal)
    return {"ok": True, "id": model_id, "kept_edits": piece_edits.listed(services, model_id), "result_id": piece_edits.output_id(services, model_id),
            **piece_proposals.seen_by_agent(services, seen, args.image and bool(seen["shown"]))}


def run_weight(services, args: WeightArgs) -> dict:
    return {"ok": True, "settings": print_weight.save(services.db, args.model_dump(exclude_none=True)), "materials": print_weight.DENSITY}


PIECE_EDIT_TOOLS = [
    Tool("piece_edit", "Cut, add, trim or scale any library part, STL included (write). Keywords: modificar pieza, agujero.\n"
         "The file of the part is never touched: the edits are kept as a list and the result is one variant. By default they wait as a "
         "proposal the person sees over the part, with the measures and the grams that change, and keeps or discards one by one. "
         "Find coordinates first with model_look and model_scene_info. Returns before and after measures, the weight change of each edit and a picture.\n"
         "Sinónimos: hazle un agujero, recorta la base, añade un refuerzo, ensancha, adapta esta pieza, repara la pieza rota.",
         PieceEditArgs, ann(False, False, False), run_edit, timeout_s=180, capped=False),
    Tool("piece_changes_get", "See the changes waiting on a part over it: measures, grams and picture. Keywords: cambios propuestos.\n"
         "Also lists the edits already kept and the variant that carries them.\n"
         "Sinónimos: qué cambia en la pieza, ver la propuesta, cortes y añadidos.", PieceChangesArgs, ann(True), run_changes, timeout_s=180, capped=False),
    Tool("print_weight_set", "Choose the filament, infill and walls behind the printed weight (write). Keywords: peso impreso, material.\n"
         "Called with no arguments it returns the current choice.\n"
         "Sinónimos: cuánto pesa impreso, cambiar a PETG, relleno, paredes.", WeightArgs, ann(False, False, True), run_weight),
]
