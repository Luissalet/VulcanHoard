"""An agent's changes to a part, kept apart until the person keeps or discards each one (docs/commons/proposals.md).

The document of a model: its name, notes, tags, collection and listing; the parameters and the recipe of a CAD part; and
its cuts and additions (``edits``). A change of geometry is seen over the part: :func:`view` gives what goes and what
comes with the measures and the weight of the whole selection and of each change."""

from __future__ import annotations

import base64
import io
import json
from typing import Any

import numpy as np

from . import cad, cad_service, piece_edits, print_weight, solids
from .family_related import model_uri
from .hoard_link import fam_proposals
from .hoard_link.fam_proposals import MISSING

TEXT = ("name", "notes", "collection", "tags")
LISTING = ("title", "description", "tags", "category", "price_hint", "language")
GEOMETRY = ("params", "recipe", "edits")
NAMES = {"name": "Nombre", "notes": "Notas", "collection": "Colección", "tags": "Etiquetas", "recipe": "Receta de la pieza"}
LISTING_NAMES = {"title": "título", "description": "descripción", "tags": "etiquetas", "category": "categoría", "price_hint": "precio", "language": "idioma"}
REHEARSED = {"model_note", "model_tag", "model_listing_set", "model_info", "model_listing_get"}


# ---------------------------------------------------------------------------------------------------- the document
def split_spec(spec: dict) -> tuple[dict, dict]:
    """``(values, recipe)``: the parameter values apart from the shape they drive."""
    values, limits = {}, {}
    for name, entry in (spec.get("params") or {}).items():
        values[name] = entry.get("value") if isinstance(entry, dict) else entry
        limits[name] = {k: v for k, v in entry.items() if k != "value"} if isinstance(entry, dict) else {}
    return values, {**{k: v for k, v in spec.items() if k not in ("params", "name")}, "params": limits}


def join_spec(name: str, values: dict, recipe: dict) -> dict:
    params = {}
    for key, limits in recipe.get("params", {}).items():
        value = values.get(key, limits.get("initial"))
        own = {k: v for k, v in limits.items() if k != "initial"}
        params[key] = {**own, "value": value} if own else value
    return {"name": name, **{k: v for k, v in recipe.items() if k != "params"}, "params": params}


def load(services, ident: str) -> dict | None:
    model = services.models.get(int(ident)) if str(ident).isdigit() else None
    if model is None:
        return None
    listing = services.listings.get(model["id"]) or {}
    doc: dict[str, Any] = {key: model[key] for key in TEXT}
    doc["listing"] = {key: listing.get(key, [] if key == "tags" else "es" if key == "language" else "") for key in LISTING}
    spec = piece_edits.recipe_of(services, model["id"])
    if spec is not None:
        doc["params"], doc["recipe"] = split_spec(spec)
    if piece_edits.source_id(services, model["id"]) == model["id"]:
        doc["edits"] = piece_edits.listed(services, model["id"])
    return doc


def _rebuild(services, model_id: int, spec: dict) -> None:
    cad_service.get(services).regenerate(model_id, spec=spec)
    if piece_edits.listed(services, model_id):
        piece_edits.sync(services, model_id)


def apply(services, ref, value):
    model_id, parts = int(ref.id), ref.parts
    if parts[0] in TEXT and len(parts) == 1:
        services.models.patch(model_id, {parts[0]: value})
        return None
    if parts[0] == "listing" and len(parts) == 2:
        services.listings.set(model_id, {parts[1]: value}, source="assistant")
        return None
    if fam_proposals.rehearsing():                      # a rehearsal only touches the database: no meshes are written
        return None
    if parts[0] in ("params", "recipe"):
        spec = piece_edits.recipe_of(services, model_id)
        if spec is None:
            raise LookupError("This part has no recipe.")
        values, recipe = split_spec(spec)
        if parts[0] == "recipe":
            recipe = value
        elif value is MISSING:
            values.pop(parts[1], None)
        else:
            values[parts[1]] = value
        _rebuild(services, model_id, join_spec(spec.get("name") or "", values, recipe))
        return None
    if parts[0] == "edits" and len(parts) == 2:
        if value is MISSING:
            piece_edits.change_list(services, model_id, lambda: piece_edits.remove(services, model_id, parts[1]))
        elif ref.op == "insert":
            piece_edits.change_list(services, model_id, lambda: piece_edits.insert(services, model_id, {**value, "id": parts[1]}, after=ref.after))
        else:
            piece_edits.change_list(services, model_id, lambda: piece_edits.replace(services, model_id, parts[1], value))
        return None
    raise ValueError(f"{ref.path} cannot be changed.")


def label(doc, path: str) -> str:
    parts = fam_proposals.split_path(path)
    if parts[0] == "listing":
        return "Ficha, " + LISTING_NAMES.get(parts[1] if len(parts) > 1 else "", "")
    if parts[0] == "params" and len(parts) > 1:
        return parts[1].replace("_", " ").capitalize()
    if parts[0] == "edits" and len(parts) > 1:
        found = next((e for e in doc.get("edits") or [] if e["id"] == parts[1]), None)
        return (found or {}).get("label") or "Cambio en la pieza"
    return NAMES.get(parts[0], parts[0])


# ---------------------------------------------------------------------------------------------------- normal calls as changes
def translate(services, name: str, arguments: dict) -> dict | None:
    """The changes a normal geometry call means, so that it waits as a proposal instead of writing files."""
    if name == "cad_regenerate":
        model_id = int(arguments.get("id") or 0)
        spec = piece_edits.recipe_of(services, model_id)
        if spec is None:
            raise LookupError(f"Model {model_id} was not generated by cad_from_text, so it has no recipe.")
        values, recipe = split_spec(spec)
        if arguments.get("spec") is not None:
            fresh = cad.parse_spec(arguments["spec"])
            new_values, new_recipe = split_spec(fresh)
        else:
            new_values, new_recipe = dict(values), recipe
        for key, value in (arguments.get("params") or {}).items():
            if key not in new_values:
                raise ValueError(f"unknown parameter '{key}' (known: {', '.join(new_values) or 'none'})")
            new_values[key] = value
        cad.compile_spec(join_spec(spec.get("name") or "", new_values, new_recipe))          # refused now, not when it is kept
        changes = []
        if new_recipe != recipe:
            new_recipe = {**new_recipe, "params": {k: ({**v, "initial": new_values[k]} if k not in values else v) for k, v in new_recipe.get("params", {}).items()}}
            changes.append({"path": "recipe", "after": new_recipe, "ref": "recipe"})
        changes += [{"path": f"params/{k}", "after": v} for k, v in new_values.items() if k in values and values[k] != v]
        return {"uri": model_uri(model_id), "changes": changes}
    if name == "piece_edit":
        model_id = piece_edits.source_id(services, int(arguments.get("id") or 0))
        return {"uri": model_uri(model_id), "changes": edit_changes(services, model_id, arguments.get("edits") or [])}
    return None


def with_params(services, model_id: int, params: dict) -> dict | None:
    """The recipe of a CAD part with other numbers, checked but not kept; None when nothing changes."""
    if not params:
        return None
    spec = piece_edits.recipe_of(services, model_id)
    if spec is None:
        raise LookupError(f"Model {model_id} was not generated by cad_from_text, so it has no recipe.")
    values, recipe = split_spec(spec)
    for key in params:
        if key not in values:
            raise ValueError(f"unknown parameter '{key}' (known: {', '.join(values) or 'none'})")
    fresh = join_spec(spec.get("name") or "", {**values, **params}, recipe)
    cad.compile_spec(fresh)
    return fresh


def edit_changes(services, model_id: int, edits: list[dict]) -> list[dict]:
    if services.models.get(model_id) is None:
        raise LookupError(f"Model {model_id} does not exist.")
    if not edits:
        raise ValueError("Say at least one edit in edits, each with op and shape.")
    why = lambda raw: {"reason": raw["reason"]} if raw.get("reason") else {}         # else the reason of the whole call stays
    kept = [e["id"] for e in piece_edits.listed(services, model_id)]
    out = []
    for raw in edits:
        if raw.get("remove"):
            out.append({"path": f"edits/{raw['remove']}", "op": "delete", **why(raw)})
            continue
        edit = piece_edits.clean(raw)
        edit["label"] = edit["label"] or describe(edit)
        entry = {"path": f"edits/{edit['id']}", "after": edit, "label": edit["label"], **why(raw)}
        if edit["id"] not in kept:                  # each one after what there is by then, in the order they were said
            entry.update(op="insert", position={"after": piece_edits.END})
        out.append(entry)
    return out


def _mm(value) -> str:
    return f"{float(value):.2f}".rstrip("0").rstrip(".").replace(".", ",")


def describe(edit: dict) -> str:
    """A name for an edit that came without one."""
    op, shape = edit["op"], edit["shape"]
    if op == "trim":
        return f"Corte plano en {shape['axis'].upper()} = {_mm(shape['at'])} mm"
    if op == "scale":
        factor = shape["factor"]
        return f"Escala {_mm(factor[0] * 100)} %" if len(set(factor)) == 1 else "Escala " + " × ".join(_mm(f * 100) + " %" for f in factor)
    kind = shape.get("type")
    if kind in ("drill", "hole"):
        wide = shape.get("diameter") or 2 * float(shape.get("radius") or 0)
        return f"Agujero de {_mm(wide)} mm" + (f", {_mm(shape['depth'])} mm de fondo" if shape.get("depth") else "")
    if kind == "model":
        return "Otra pieza, " + ("restada" if op == "cut" else "unida")
    return "Vaciado" if op == "cut" else "Añadido"


# ---------------------------------------------------------------------------------------------------- what is seen
def _patched(doc: dict, changes: list[dict]) -> dict:
    """The document with some changes put in, in memory."""
    out = json.loads(json.dumps({k: doc.get(k) for k in GEOMETRY if k in doc}))
    out.setdefault("edits", [])
    for change in changes:
        parts, value = fam_proposals.split_path(change["path"]), change["after"]
        if parts[0] == "recipe":
            out["recipe"] = value
        elif parts[0] == "params":
            out["params"][parts[1]] = value
        elif parts[0] == "edits":
            at = next((i for i, e in enumerate(out["edits"]) if e["id"] == parts[1]), None)
            if change["op"] == "delete":
                if at is not None:
                    out["edits"].pop(at)
            elif at is not None:
                out["edits"][at] = {**value, "id": parts[1]}
            else:
                after = (change.get("position") or {}).get("after")
                spot = next((i + 1 for i, e in enumerate(out["edits"]) if e["id"] == after), len(out["edits"]))
                out["edits"].insert(spot, {**value, "id": parts[1]})
    return out


def _state(name: str, doc: dict) -> dict:
    return {"edits": doc["edits"], "spec": join_spec(name, doc["params"], doc["recipe"]) if "recipe" in doc else None}


def is_geometry(change: dict) -> bool:
    return change["op"] != "call" and bool(change["path"]) and fam_proposals.split_path(change["path"])[0] in GEOMETRY


def view(services, model_id: int, proposal: str = "", chosen: list[str] | None = None, *, each: bool = True) -> dict:
    """The pending geometry of a part over the part as it is now. ``chosen`` keeps only those changes (ids)."""
    model_id = piece_edits.source_id(services, model_id)
    doc = load(services, str(model_id))
    if doc is None:
        raise LookupError(f"Model {model_id} does not exist.")
    store = services.proposals
    ids = [proposal] if proposal else [p["id"] for p in store.list(uri=model_uri(model_id))["proposals"]]
    pending = [c for pid in ids for c in store.get(pid)["changes"] if c["status"] == "pending" and is_geometry(c)]
    shown = [c for c in pending if chosen is None or c["id"] in chosen]
    before = _state(doc["name"], _patched(doc, []))
    out: dict[str, Any] = {"model_id": model_id, "pending": [c["id"] for c in pending], "shown": [c["id"] for c in shown], "changes": []}
    out.update(piece_edits.compared(services, model_id, before, _state(doc["name"], _patched(doc, shown))))
    if each and len(shown) > 1 and len(shown) <= 16 and (services.models.get(model_id)["triangles"] or 0) < 1_500_000:
        for change in shown:
            try:
                alone = piece_edits.compared(services, model_id, before, _state(doc["name"], _patched(doc, [change])))
                out["changes"].append({"id": change["id"], **{k: alone[k] for k in ("removed_mm3", "added_mm3", "weight_change_g", "meshes")}, "bbox_mm": alone["after"]["bbox_mm"]})
            except (ValueError, LookupError) as error:
                out["changes"].append({"id": change["id"], "error": str(error)[:300]})
    elif len(shown) == 1:
        out["changes"].append({"id": shown[0]["id"], **{k: out[k] for k in ("removed_mm3", "added_mm3", "weight_change_g", "meshes")}, "bbox_mm": out["after"]["bbox_mm"]})
    return out


def picture(services, seen: dict, size: int = 640) -> bytes:
    """The overlay as a PNG, for an agent to look at: what stays in grey, what goes in red, what comes in amber."""
    from PIL import Image

    from .thumbnail import face_normals, project, rasterise, shade, view_basis

    folder = piece_edits.views_dir(services) / seen["digest"]
    tints = {"common": None, "removed": (214, 84, 66), "added": (232, 178, 70)}
    vertices, faces, colours = [], [], []
    basis, count = view_basis("iso"), 0
    import trimesh

    for name in seen["parts"]:
        mesh = trimesh.load(folder / f"{name}.stl", process=False)
        if len(mesh.faces) > 200_000:
            mesh.update_faces(np.arange(0, len(mesh.faces), len(mesh.faces) // 200_000 + 1))
        v, f = np.asarray(mesh.vertices), np.asarray(mesh.faces)
        colour = shade(v, f, face_normals(v, f, basis)).astype(np.float64)
        if tints[name]:
            light = colour[:, :3].mean(axis=1, keepdims=True) / 215
            colour[:, :3] = np.clip(np.array(tints[name]) * light, 0, 255)
        vertices.append(v)
        faces.append(f + count)
        colours.append(colour)
        count += len(v)
    v, f = np.vstack(vertices), np.vstack(faces)
    pixels = rasterise(project(v, size * 2, basis=basis), f, np.vstack(colours).astype(np.uint8), size * 2)
    paper = Image.new("RGBA", (size, size), (33, 33, 32, 255))
    paper.alpha_composite(Image.fromarray(pixels, "RGBA").resize((size, size), Image.LANCZOS))
    buffer = io.BytesIO()
    paper.convert("RGB").save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


def seen_by_agent(services, seen: dict, image: bool) -> dict:
    out = {k: v for k, v in seen.items() if k not in ("meshes", "parts", "digest")}
    out["changes"] = [{k: v for k, v in c.items() if k != "meshes"} for c in seen["changes"]]
    if image:
        out["_image"] = {"data": base64.b64encode(picture(services, seen)).decode("ascii"), "mime": "image/png"}
    return out


def make(data_dir, services) -> fam_proposals.Proposals:
    """The proposals of the library. ``services`` is a callable: the store outlives a restart of the module."""
    from .agent_tools import TOOLS, call_tool

    store = fam_proposals.Proposals(data_dir, app="vulcan", ctx=services, sandbox=lambda svc: svc.db.tx())
    store.kind("model", load=load, apply=apply, label=label, title=lambda svc, ident: (svc.models.get(int(ident)) or {}).get("name", ""),
               url=lambda ident, path: f"/library/#/modelo/{ident}")

    def things(name, arguments, result):
        ident = arguments.get("id") if name.startswith(("model_", "cad_", "piece_", "code_model", "asset_")) else None
        return [model_uri(ident)] if isinstance(ident, int) else []

    store.tools(TOOLS, call=lambda svc, name, args: call_tool(svc, name, args, cap=False), rehearse=REHEARSED,
                covers={"models", "models_fts*", "listings"}, things=things, propose=translate)
    return store
