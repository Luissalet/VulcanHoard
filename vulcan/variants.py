"""One piece, its geometric and colour variants, and the deliveries that make or use them.

A piece is the set of library models connected by "made from": the variants Vulcan writes itself (`source_ref` points at
the original), the ones another app delivers and the ones the person links by hand. The base is the model nothing else
in the set comes from. Reads never write, so a piece exists as soon as two models are related.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import re
import struct
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urljoin

from pydantic import BaseModel, ConfigDict, Field

from .family_related import model_uri
from .hoard_link import atomic, fam_open, family

log = logging.getLogger("vulcan.variants")

KINDS = ("geometry", "colour")
UNIT_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0}
MAX_PIECE = 200
REGION_FACES = 60_000          # body regions travel inside the request: past this the receiver segments the mesh itself
CHUNK = 512 * 1024
MESH_TYPES = {"stl": "model/stl", "obj": "model/obj", "3mf": "model/3mf", "glb": "model/gltf-binary"}
_palettes: dict[str, list[str]] = {}      # by content digest: reading a large 3MF again for every view is slow
_MODEL = re.compile(r"hoard://vulcan/model/([1-9][0-9]{0,17})(?:#.*)?")


class Ref(BaseModel):
    uri: str = Field(min_length=1, max_length=2000)
    revision: str = Field(min_length=1, max_length=300)
    locator: str | None = None


class Asset(BaseModel):
    file: Ref
    mime: str
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    size_bytes: int = Field(ge=0)


class VariantPayload(BaseModel):
    geometry: Asset
    preview: Asset | None = None
    unit: Literal["mm", "cm", "m"]
    variant_of: Ref | None = None


class VariantDelivery(BaseModel):
    v: Literal[1]
    request_id: str = Field(min_length=1, max_length=300)
    flow_id: str = Field("", max_length=300)
    origin: Ref
    scope: dict = Field(default_factory=dict)
    project: Ref | None = None
    payload: VariantPayload


class SendArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(ge=1, description="Library model id: the exact variant to send.")
    to: Literal["remodel", "colour", "thermal", "batch", "enclosure"] = Field(
        description="remodel = editable sculpting project; colour = colouring project; thermal = thermal study; batch = workshop plan; enclosure = case of a sensor record.")
    project: str = Field("", max_length=500, description="hoard://atlas/project/<id> that keeps the files. Defaults to the last one used for this piece.")
    material: str = Field("abs", max_length=80, description="thermal: material id of the study app, e.g. abs, aluminium_6061_t6, copper, fr4_board or steel_s235.")
    ambient_c: float = Field(20.0, ge=-273.15, le=2000, allow_inf_nan=False, description="thermal: ambient temperature in °C.")
    quantity: int = Field(1, ge=1, le=100000, description="batch: how many finished sets.")
    requested_by: str = Field("", max_length=10, pattern=r"^(\d{4}-\d{2}-\d{2})?$", description="batch: date needed, YYYY-MM-DD.")
    also: list[int] = Field(default_factory=list, max_length=60, description="batch: other model ids to make in the same plan.")
    palette: list[str] = Field(default_factory=list, max_length=32, description="colour: starting colours as #RRGGBB. Defaults to the variant's own.")
    design: str = Field("", max_length=500, description="enclosure: hoard:// address of the sensor record.")
    study: str = Field("", max_length=500, description="enclosure: hoard:// address of the thermal study, if any.")


# ---------------------------------------------------------------------------------------------------------- the piece
def model_id_of(uri: str | None) -> int | None:
    match = _MODEL.fullmatch(uri or "")
    return int(match.group(1)) if match else None


def _loads(text: str | None) -> Any:
    return json.loads(text) if text else None


def _row(services, model_id: int) -> dict | None:
    with services.db.lock:
        row = services.db.conn.execute("SELECT * FROM piece_variants WHERE model_id = ?", (model_id,)).fetchone()
    return dict(row) if row else None


def _save(services, model_id: int, **fields) -> None:
    current = _row(services, model_id) or {"model_id": model_id, "parent_model_id": None, "detached": 0, "kind": "", "label": "",
                                           "origin": None, "variant_of": None, "palette": None, "preview_path": None}
    current.update(fields, updated_at=time.time())
    names = list(current)
    with services.db.transaction() as conn:
        conn.execute(f"INSERT OR REPLACE INTO piece_variants({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
                     tuple(current[name] for name in names))


def parent_of(services, model: dict, row: dict | None) -> int | None:
    """The model this one was made from: the recorded one, or the library model its source_ref names."""
    if row is not None:
        if row["detached"]:
            return None
        if row["parent_model_id"]:
            return row["parent_model_id"]
    parent = model_id_of(model.get("source_ref"))
    return parent if parent and parent != model["id"] and services.models.get(parent) else None


def _children(services, model_id: int) -> list[int]:
    with services.db.lock:
        rows = services.db.conn.execute(
            """SELECT m.id FROM models m LEFT JOIN piece_variants v ON v.model_id = m.id
               WHERE COALESCE(v.detached, 0) = 0 AND (v.parent_model_id = ? OR (v.parent_model_id IS NULL AND m.source_ref = ?))
               ORDER BY m.id""", (model_id, model_uri(model_id))).fetchall()
    return [row["id"] for row in rows if row["id"] != model_id]


def members(services, model_id: int) -> dict[int, dict]:
    """Every model of the piece: {id: {model, row, parent}}. The first one is the base."""
    start = services.models.get(model_id)
    if start is None:
        raise LookupError(f"Model {model_id} does not exist.")
    base, seen = start, set()
    while base["id"] not in seen:          # climb to the base; a loop stops where it closes
        seen.add(base["id"])
        parent = parent_of(services, base, _row(services, base["id"]))
        above = services.models.get(parent) if parent else None
        if above is None or above["id"] in seen:
            break
        base = above
    found: dict[int, dict] = {}
    queue: list[tuple[int, int | None]] = [(base["id"], None)]
    while queue and len(found) < MAX_PIECE:
        current, parent = queue.pop(0)
        if current in found:
            continue
        model = services.models.get(current)
        if model is None:
            continue
        found[current] = {"model": model, "row": _row(services, current), "parent": parent}
        queue += [(child, current) for child in _children(services, current)]
    return found


def same_shape(a: dict, b: dict) -> bool:
    """Same triangle count and the same three sides within 1 %: only the surface changed."""
    if not a.get("bbox") or not b.get("bbox") or a["triangles"] != b["triangles"]:
        return False
    return all(abs(x - y) <= 0.01 * max(x, y, 1e-6) for x, y in zip(sorted(a["bbox"]), sorted(b["bbox"])))


def palette_of(model: dict) -> list[str]:
    """The colours stored in a 3MF (base materials and colour groups) in file order; [] for the other formats."""
    if model["format"] != "3mf" or not Path(model["path"]).is_file():
        return []
    if model["sha256"] not in _palettes:
        from .asset_3mf import read_3mf_materials

        try:
            info = read_3mf_materials(Path(model["path"]))
        except Exception:  # noqa: BLE001 - a 3MF without a readable material block has no palette
            info = {"base_materials": [], "colours": []}
        colours = [row["color"] for row in info["base_materials"]] + info["colours"]
        _palettes[model["sha256"]] = list(dict.fromkeys(str(c)[:7].upper() for c in colours if c))[:32]
    return _palettes[model["sha256"]]


def _pct(value, base):
    return None if value is None or not base else round((value / base - 1) * 100, 2)


def _view(services, entry: dict, base: dict, sent: list[dict]) -> dict:
    model, row = entry["model"], entry["row"] or {}
    is_base = model["id"] == base["id"]
    parent = services.models.get(entry["parent"]) if entry["parent"] else None
    palette = _loads(row.get("palette"))
    if palette is None:
        palette = palette_of(model)
    kind = row.get("kind") or ("base" if is_base else "colour" if parent and (palette or model["format"] == "glb") and same_shape(model, parent) else "geometry")
    preview = row.get("preview_path")
    bbox, other = model["bbox"], base["bbox"]
    return {
        "id": model["id"], "uri": model_uri(model["id"]), "revision": model["sha256"], "name": model["name"],
        "label": row.get("label") or "", "kind": kind, "base": is_base, "parent_id": entry["parent"],
        "format": model["format"], "bbox_mm": bbox, "volume_cm3": model["volume_cm3"], "surface_cm2": model["surface_cm2"],
        "triangles": model["triangles"], "watertight": model["watertight"], "bodies": model["bodies"], "palette": palette,
        "origin": _loads(row.get("origin")) or ({"uri": model["source_ref"]} if model["source_ref"] and not model_id_of(model["source_ref"]) else None),
        "variant_of": _loads(row.get("variant_of")), "sha256": model["sha256"], "has_thumb": model["has_thumb"],
        "thumb_url": f"/api/models/{model['id']}/thumb?v={model['sha256'][:8]}" if model["has_thumb"] else None,
        "preview_url": f"/api/models/{model['id']}/piece/preview?v={model['sha256'][:8]}" if preview and Path(preview).is_file() else None,
        "changes": None if is_base else {
            "size_mm": [round(a - b, 3) for a, b in zip(bbox, other)] if bbox and other else None,
            "volume_pct": _pct(model["volume_cm3"], base["volume_cm3"]), "triangles_pct": _pct(model["triangles"], base["triangles"])},
        "results": [item for item in sent if item["model_id"] == model["id"]],
    }


def piece(services, model_id: int) -> dict:
    found = members(services, model_id)
    base = next(iter(found.values()))["model"]
    ids = list(found)
    marks = ",".join("?" for _ in ids)
    with services.db.lock:
        rows = services.db.conn.execute(f"SELECT * FROM family_outbox WHERE model_id IN ({marks}) ORDER BY created_at DESC", ids).fetchall()
    sent = [_sent(dict(row)) for row in rows]
    project = next((item["project"] for item in sent if item["project"]), None)
    if project is None:
        project = next((ref for entry in found.values() if (ref := (_loads((entry["row"] or {}).get("origin")) or {}).get("project"))), None)
    return {"id": model_id, "base_id": base["id"], "name": base["name"], "count": len(found), "project": project,
            "variants": [_view(services, entry, base, sent) for entry in found.values()]}


def _sent(row: dict) -> dict:
    arguments, answer = json.loads(row["arguments"]), json.loads(row["response"])
    return {"model_id": row["model_id"], "to": row["operation"], "app": row["app"], "request_id": row["request_id"],
            "status": answer.get("status"), "result": answer.get("result"), "code": answer.get("code"),
            "revision": arguments["origin"]["revision"], "project": arguments["project"], "sent_at": row["created_at"]}


# ------------------------------------------------------------------------------------------------- linking by hand
def link(services, model_id: int, variant_of: int, kind: str = "", label: str = "") -> dict:
    if model_id == variant_of:
        raise ValueError("A model cannot be a variant of itself.")
    if services.models.get(model_id) is None:
        raise LookupError(f"Model {model_id} does not exist.")
    target = members(services, variant_of)
    if model_id == next(iter(target)):
        raise ValueError("This model is the base of that piece. Link the other one to it instead.")
    below, queue = set(), [model_id]
    while queue:
        current = queue.pop()
        if current not in below:
            below.add(current)
            queue += _children(services, current)
    if variant_of in below:
        raise ValueError("That model already comes from this one.")
    _save(services, model_id, parent_model_id=variant_of, detached=0, kind=kind if kind in KINDS else "", label=label.strip()[:120])
    return piece(services, model_id)


def unlink(services, model_id: int) -> dict:
    """Take a model out of its piece. The file, its notes and where it came from stay."""
    if services.models.get(model_id) is None:
        raise LookupError(f"Model {model_id} does not exist.")
    _save(services, model_id, parent_model_id=None, detached=1)
    return piece(services, model_id)


ROWS = (("bbox_mm", "mm"), ("volume_cm3", "cm³"), ("surface_cm2", "cm²"), ("triangles", ""), ("bodies", ""))


def compare(services, a: int, b: int, surface: bool = False, tolerance_mm: float = 0.1) -> dict:
    """Two models side by side: every measure with its difference, and the colours they share."""
    sides = []
    for model_id in (a, b):
        found = members(services, model_id)
        sides.append(_view(services, found[model_id], next(iter(found.values()))["model"], []) | {"piece_id": next(iter(found))})
    left, right = sides
    rows = []
    for key, unit in ROWS:
        x, y = left[key], right[key]
        if isinstance(x, list) and isinstance(y, list):
            rows += [{"key": f"{axis}_mm", "unit": unit, "a": p, "b": q, "delta": round(q - p, 3), "pct": _pct(q, p)} for axis, p, q in zip("xyz", x, y)]
        elif x is not None and y is not None:
            rows.append({"key": key, "unit": unit, "a": x, "b": y, "delta": round(y - x, 4), "pct": _pct(y, x)})
    result = {"a": left, "b": right, "same_piece": left["piece_id"] == right["piece_id"], "same_shape": same_shape(
        {**left, "bbox": left["bbox_mm"]}, {**right, "bbox": right["bbox_mm"]}), "measures": rows,
        "colours": {"shared": [c for c in left["palette"] if c in right["palette"]],
                    "only_a": [c for c in left["palette"] if c not in right["palette"]],
                    "only_b": [c for c in right["palette"] if c not in left["palette"]]}}
    if surface:
        from .model_comparison import CompareArgs, compare_models

        measured = compare_models(services, CompareArgs(model_a=a, model_b=b, alignment="none", tolerance_mm=tolerance_mm))
        result["surface"] = {"max_mm": measured["raw"]["max_sampled_mm"], "outside": measured["raw"]["outside_count"],
                             "within_tolerance": measured["raw"]["within_sampled_tolerance"], "tolerance_mm": tolerance_mm,
                             "samples_per_direction": measured["samples_per_direction"]}
    return result


# ------------------------------------------------------------------------------------------------------- receiving
def _failed(request_id: str, code: str, retryable: bool = False, **more) -> dict:
    return {"status": "failed", "request_id": request_id, "code": code, "retryable": retryable, **more}


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def download(asset: Asset) -> tuple[bytes, str] | None:
    """The exact bytes of a shared file (size and digest checked) and its name; None when that revision is gone."""
    target = fam_open.parse(asset.file.uri)
    if not target or (target["app"], target["kind"]) != ("atlas", "file"):
        raise ValueError("The geometry must be a file of a shared project.")
    answer = family.call("atlas", "atlas_file_download", {"file_id": target["id"], "revision": asset.file.revision}, timeout=20)
    info = answer.get("result") or {}
    base = (fam_open.apps().get("atlas") or {}).get("url")
    if not answer.get("ok") or not base:
        raise ConnectionError("the shared files are not reachable")
    if not info.get("download_url"):
        return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(urljoin(base.rstrip("/") + "/", info["download_url"].lstrip("/")), timeout=90) as stream:
        data = stream.read(asset.size_bytes + 1)
    if len(data) != asset.size_bytes or hashlib.sha256(data).hexdigest() != asset.sha256.lower():
        return None
    return data, Path(info.get("filename") or "variant").name


def in_millimetres(data: bytes, suffix: str, unit: str) -> bytes:
    """The file with its coordinates declared as `unit`, in the convention the library reads: STL and OBJ in mm, 3MF by
    its unit attribute, GLB in metres. Faces keep their order and colours stay."""
    if suffix == ".3mf":
        name = {"mm": "millimeter", "cm": "centimeter", "m": "meter"}[unit]
        source = zipfile.ZipFile(io.BytesIO(data))
        models = [item for item in source.namelist() if item.lower().endswith(".model")]
        changed = {}
        for item in models:
            xml = source.read(item)
            head = re.search(rb"<(?:\w+:)?model\b[^>]*>", xml)
            if head is None:
                continue
            tag = head.group(0)
            found = re.search(rb'\bunit\s*=\s*"([^"]*)"', tag)
            if (found.group(1).decode() if found else "millimeter") == name:
                continue
            new = tag.replace(found.group(0), b'unit="' + name.encode() + b'"') if found else tag[:-1] + b' unit="' + name.encode() + b'">'
            changed[item] = xml.replace(tag, new, 1)
        if not changed:
            return data
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
            for item in source.infolist():
                target.writestr(item, changed.get(item.filename, source.read(item.filename)))
        return out.getvalue()
    if suffix == ".glb":
        if unit == "m":
            return data
        return _scaled_glb(data, UNIT_MM[unit] / 1000)
    factor = UNIT_MM[unit]
    if factor == 1:
        return data
    if suffix == ".obj":
        def scale(match):
            return match.group(1) + b" ".join(repr(float(v) * factor).encode() for v in match.group(2).split()[:3]) + b" " + b" ".join(match.group(2).split()[3:])
        return re.sub(rb"(?m)^(v[ \t]+)([^\r\n]+)", scale, data)
    import trimesh

    mesh = trimesh.load(io.BytesIO(data), file_type="stl", process=False)
    mesh.apply_scale(factor)
    return mesh.export(file_type="stl")


def _scaled_glb(data: bytes, factor: float) -> bytes:
    if data[:4] != b"glTF":
        raise ValueError("The file is not a GLB.")
    length, _ = struct.unpack("<II", data[12:20])
    gltf = json.loads(data[20:20 + length])
    rest = data[20 + length:]
    nodes = gltf.setdefault("nodes", [])
    for scene in gltf.get("scenes", []):
        nodes.append({"name": "units", "scale": [factor] * 3, "children": scene.get("nodes", [])})
        scene["nodes"] = [len(nodes) - 1]
    body = json.dumps(gltf, separators=(",", ":")).encode()
    body += b" " * (-len(body) % 4)
    return b"glTF" + struct.pack("<II", 2, 20 + len(body) + len(rest)) + struct.pack("<I4s", len(body), b"JSON") + body + rest


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-").lower()[:60] or "variant"


def _known_source(services, ref: Ref | None) -> int | None:
    """The library model a family address stands for: itself, or the newest one that came from that address."""
    if ref is None:
        return None
    direct = model_id_of(ref.uri)
    if direct:
        return direct if services.models.get(direct) else None
    uri = ref.uri.split("#", 1)[0]
    with services.db.lock:
        row = services.db.conn.execute(
            """SELECT m.id FROM models m LEFT JOIN piece_variants v ON v.model_id = m.id
               WHERE m.source_ref = ? OR json_extract(v.origin, '$.uri') = ? OR json_extract(v.variant_of, '$.uri') = ? ORDER BY m.id LIMIT 1""",
            (uri, uri, uri)).fetchone()
    return row["id"] if row else None


def delivery_get(services, request_id: str) -> dict:
    with services.db.lock:
        rows = services.db.conn.execute("SELECT response FROM family_inbox WHERE request_id = ? LIMIT 2", (request_id,)).fetchall()
    if not rows:
        return {"status": "missing", "request_id": request_id}
    return json.loads(rows[0]["response"]) if len(rows) == 1 else _failed(request_id, "ambiguous_request")


def receive(services, delivery: VariantDelivery) -> dict:
    """Catalogue a geometry another app made and relate it to the variant it comes from."""
    from .family_tools import import_file

    envelope = delivery.model_dump(exclude_none=True)
    fingerprint = _fingerprint(envelope)
    with services.receive_lock:
        with services.db.lock:
            seen = services.db.conn.execute("SELECT fingerprint, response FROM family_inbox WHERE request_id = ? AND origin = ?",
                                            (delivery.request_id, delivery.origin.uri)).fetchone()
        if seen:
            return json.loads(seen["response"]) if seen["fingerprint"] == fingerprint else _failed(delivery.request_id, "request_mismatch")
        payload = delivery.payload
        try:
            found = download(payload.geometry)
        except ValueError as error:
            return _failed(delivery.request_id, "invalid_source", message=str(error))
        except OSError:
            return _failed(delivery.request_id, "source_unavailable", True)
        if found is None:
            return _failed(delivery.request_id, "revision_unavailable", True)
        data, filename = found
        suffix = Path(filename).suffix.lower()
        if suffix.lstrip(".") not in MESH_TYPES:
            return _failed(delivery.request_id, "unsupported_format", message=f"Use STL, OBJ, 3MF or GLB, not {suffix or 'a file without extension'}.")
        parent = _known_source(services, payload.variant_of)
        earlier = _known_source(services, delivery.origin)
        if parent is None and earlier is not None:
            parent = next(iter(members(services, earlier)))
        folder = services.config.data_dir / "variants"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{_slug(Path(filename).stem)}-{payload.geometry.sha256[:10].lower()}-{_fingerprint(delivery.origin.uri)[:6]}{suffix}"
        try:
            atomic.write_bytes_atomic(path, in_millimetres(data, suffix, payload.unit))
            indexed = import_file(services, str(path), delivery.origin.uri)
        except (ValueError, KeyError, OSError, zipfile.BadZipFile) as error:
            path.unlink(missing_ok=True)
            return _failed(delivery.request_id, "invalid_geometry", message=str(error)[:300])
        model_id = indexed["id"]
        if indexed["created"]:      # the stored file name carries digests; the person sees the name it was sent with
            sent_name = re.sub(r"\s*\(\d+\)$", "", Path(filename).stem).replace("_", " ").replace("-", " ").strip()
            services.models.patch(model_id, {"name": sent_name[:1].upper() + sent_name[1:] or "Variant"})
        model = services.models.get(model_id)
        origin_app = (fam_open.parse(delivery.origin.uri) or {}).get("app") or ""
        base = services.models.get(parent) if parent and parent != model_id else None
        palette = palette_of(model)
        kind = "colour" if base is not None and same_shape(model, base) or (palette and origin_app == "nikias") else "geometry"
        preview_path = None
        if payload.preview is not None:
            try:
                picture = download(payload.preview)
            except (OSError, ValueError):
                picture = None
            if picture is not None:
                preview_path = services.config.data_dir / "previews" / f"{payload.preview.sha256.lower()}{Path(picture[1]).suffix.lower() or '.png'}"
                preview_path.parent.mkdir(parents=True, exist_ok=True)
                atomic.write_bytes_atomic(preview_path, picture[0])
        _save(services, model_id, parent_model_id=base["id"] if base else None, detached=0, kind=kind if base else "", label="",
              origin=json.dumps({**delivery.origin.model_dump(exclude_none=True), "flow_id": delivery.flow_id, "scope": delivery.scope,
                                 "project": delivery.project.model_dump(exclude_none=True) if delivery.project else None}),
              variant_of=json.dumps(payload.variant_of.model_dump(exclude_none=True)) if payload.variant_of else None,
              palette=json.dumps(palette), preview_path=str(preview_path) if preview_path else None)
        group = members(services, model_id)
        result = {"status": "done", "request_id": delivery.request_id,
                  "result": {"uri": model_uri(model_id), "revision": model["sha256"]}, "outputs": [],
                  "details": {"piece": model_uri(next(iter(group))), "kind": kind, "variants": len(group), "unit": "mm",
                              "bbox_mm": model["bbox"], "volume_cm3": model["volume_cm3"], "watertight": model["watertight"],
                              "palette": palette, "preview": preview_path is not None, "linked": base is not None}}
        with services.db.transaction() as conn:
            conn.execute("INSERT INTO family_inbox(request_id, origin, fingerprint, response, created_at) VALUES (?,?,?,?,?)",
                         (delivery.request_id, delivery.origin.uri, fingerprint, json.dumps(result), time.time()))
        return result


# --------------------------------------------------------------------------------------------------------- sending
DESTINATIONS = {
    "remodel": ("phidias", "remodel_mesh"), "colour": ("nikias", "colour_mesh"), "thermal": ("maxwell", "maxwell_from_variant"),
    "batch": ("dantzig", "plan_from_parts"), "enclosure": ("shannon", "attach_enclosure"),
}


def projects(query: str = "") -> dict:
    """The shared projects that can hold the files of a delivery."""
    answer = family.call("atlas", "atlas_projects", {"state": "active", "query": query}, timeout=15)
    if not answer.get("ok"):
        return {"ok": False, "projects": []}
    rows = (answer.get("result") or {}).get("projects") or []
    return {"ok": True, "projects": [{"uri": f"hoard://atlas/project/{row['id']}", "name": row["name"], "sphere": row.get("sphere") or "personal",
                                      "revision": str(row.get("revision") or row.get("updated") or row.get("created") or row["id"])} for row in rows]}


def _project(services, args: SendArgs) -> tuple[dict, dict]:
    uri = args.project.strip()
    known = piece(services, args.id)["project"]
    if known and (not uri or uri == known["uri"]):
        return {key: known[key] for key in ("uri", "revision")}, {"sphere": known.get("sphere") or "personal"}
    target = fam_open.parse(uri)
    if not target or (target["app"], target["kind"]) != ("atlas", "project"):
        raise ValueError("Choose the shared project that will keep the files: project = hoard://atlas/project/<id>.")
    listed = projects()
    row = next((item for item in listed["projects"] if item["uri"] == target["uri"]), None)
    if row is None:
        raise ValueError("That shared project is not available." if listed["ok"] else "The shared projects are not reachable right now.")
    return {"uri": row["uri"], "revision": row["revision"]}, {"sphere": row["sphere"]}


def exported(services, model: dict, fmt: str) -> tuple[bytes, Any]:
    """The variant in millimetres and Z up, in the format the receiver reads, with the faces in file order."""
    from .model_comparison import read_model

    mesh, _ = read_model(services, model["id"], "auto" if model["format"] in ("stl", "obj", "3mf") else "m")
    if model["format"] in ("glb", "gltf", "fbx"):      # Y up in the file, Z up in the library
        import numpy as np

        mesh.apply_transform(np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=float))
    data = mesh.export(file_type=fmt)
    return (data.encode() if isinstance(data, str) else data), mesh


def body_regions(mesh) -> list[dict]:
    """One region per separate body, with stable names by size, so the receiver keeps which part is which."""
    import numpy as np
    from trimesh.graph import connected_component_labels

    count = len(mesh.faces)
    if count > REGION_FACES:
        return []
    welded = mesh.copy()
    welded.merge_vertices()
    if len(welded.faces) != count:
        return []
    labels = connected_component_labels(welded.face_adjacency, node_count=count)
    sizes = np.bincount(labels)
    if len(sizes) < 2 or len(sizes) > 64:
        return []
    return [{"id": f"body-{rank + 1}", "label": f"Body {rank + 1}", "face_indices": np.flatnonzero(labels == label).tolist()}
            for rank, label in enumerate(np.argsort(-sizes, kind="stable"))]


def upload(project_uri: str, name: str, data: bytes) -> dict:
    """Register bytes in the shared project and return the Asset that names that exact revision."""
    project_id = fam_open.parse(project_uri)["id"]
    digest = hashlib.sha256(data).hexdigest()
    upload_id = _fingerprint([project_id, name, digest])
    offset, file = 0, None
    while file is None:
        answer = family.call("atlas", "atlas_file_upload", {
            "project_id": project_id, "upload_id": upload_id, "name": name, "size": len(data), "offset": offset,
            "data": base64.b64encode(data[offset:offset + CHUNK]).decode()}, timeout=60)
        reply = answer.get("result") or {}
        if not answer.get("ok"):
            raise ConnectionError("the shared project did not take the file")
        file = reply.get("file")
        if file is None:
            advanced = int(reply.get("written") or 0)
            if not offset < advanced < len(data):
                raise ConnectionError("the shared project did not confirm the file")
            offset = advanced
    return {"file": {"uri": file["uri"], "revision": str(file["revision"])}, "mime": MESH_TYPES[name.rsplit(".", 1)[-1]],
            "sha256": digest, "size_bytes": len(data)}


def _origin(model: dict) -> dict:
    return {"uri": model_uri(model["id"]), "revision": model["sha256"]}


def _remote_ref(uri: str, what: str) -> dict:
    if not fam_open.parse(uri):
        raise ValueError(f"Give the hoard:// address of the {what}.")
    plain = uri.split("#", 1)[0]
    return {"uri": plain, "revision": plain.rsplit("/", 1)[-1]}


def _payload(services, args: SendArgs, model: dict, project: dict) -> dict:
    name = f"{_slug(model['name'])}-{model['sha256'][:8]}"
    if args.to == "batch":
        if not args.requested_by:
            raise ValueError("Say when the batch is needed: requested_by = YYYY-MM-DD.")
        rows = []
        for identity in dict.fromkeys([args.id, *args.also]):
            item = services.models.get(identity)
            if item is None:
                raise LookupError(f"Model {identity} does not exist.")
            rows.append({"line_id": f"{_slug(item['name'])}-{identity}", "part_ref": _origin(item), "quantity": 1, "unit": "piece"})
        return {"parts": rows, "quantity": args.quantity, "requested_by": args.requested_by}
    if args.to == "enclosure":
        return {"design": _remote_ref(args.design, "sensor record"), "model": _origin(model), "unit": "mm",
                **({"study": _remote_ref(args.study, "study")} if args.study else {})}
    data, mesh = exported(services, model, "obj" if args.to == "remodel" else "stl")
    asset = upload(project["uri"], f"{name}.{'obj' if args.to == 'remodel' else 'stl'}", data)
    if args.to == "remodel":
        return {"mesh": asset, "unit": "mm", "up": "+Z", "handedness": "right"}
    if args.to == "thermal":
        return {"mesh": asset, "unit": "mm", "material": args.material.strip() or "abs", "ambient_c": args.ambient_c}
    colours = [c.upper() for c in args.palette if re.fullmatch(r"#[0-9a-fA-F]{6}", c)]
    if not colours:
        row = _row(services, model["id"]) or {}
        colours = _loads(row.get("palette")) or palette_of(model)
    return {"mesh": asset, "unit": "mm", "regions": body_regions(mesh), "palette": colours or ["#BCB3A8"]}


def send(services, args: SendArgs) -> dict:
    """Hand one exact variant to another app and keep its answer on the piece. Repeating the same request returns the
    same result; after an interrupted one the receiver is asked first."""
    model = services.models.get(args.id)
    if model is None:
        raise LookupError(f"Model {args.id} does not exist.")
    if model["status"] != "ok":
        raise ValueError("This model has no measured geometry to send.")
    app, tool = DESTINATIONS[args.to]
    project, scope = _project(services, args)
    options = args.model_dump(exclude={"id", "project"})
    request_id = "vulcan:" + _fingerprint([model_uri(args.id), model["sha256"], project["uri"], options])
    with services.db.lock:
        row = services.db.conn.execute("SELECT * FROM family_outbox WHERE request_id = ?", (request_id,)).fetchone()
    if row:
        answer = json.loads(row["response"])
        if answer.get("status") == "done":
            return {**answer, "app": app, "repeated": True}
        asked = family.call(app, "family_delivery_get", {"request_id": request_id}, timeout=20)
        previous = asked.get("result") if asked.get("ok") else None
        if isinstance(previous, dict) and previous.get("status") in ("done", "pending"):
            return _keep(services, request_id, previous, app)
        envelope = json.loads(row["arguments"])
    else:
        try:
            payload = _payload(services, args, model, project)
        except OSError:
            return _failed(request_id, "project_unavailable", True, app=app)
        envelope = {"v": 1, "request_id": request_id, "flow_id": f"piece-{next(iter(members(services, args.id)))}", "origin": _origin(model),
                    "scope": scope, "project": project, "payload": payload}
        now = time.time()
        with services.db.transaction() as conn:
            conn.execute("INSERT INTO family_outbox(request_id, model_id, operation, app, arguments, response, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                         (request_id, args.id, args.to, app, json.dumps(envelope), json.dumps({"status": "pending", "request_id": request_id}), now, now))
    reply = family.call(app, tool, envelope, timeout=90)
    answer = reply.get("result")
    if not reply.get("ok") or not isinstance(answer, dict) or answer.get("status") not in ("done", "pending", "failed"):
        detail = json.dumps(reply.get("error") or answer or "", ensure_ascii=False)[:300]
        missing = any(word in detail.lower() for word in ("unknown tool", "unknown_tool", "no such tool", "tool_not_found"))
        answer = _failed(request_id, "not_supported_yet" if missing else "destination_unavailable", True, message=detail)
    return _keep(services, request_id, answer, app)


def _keep(services, request_id: str, answer: dict, app: str) -> dict:
    with services.db.transaction() as conn:
        conn.execute("UPDATE family_outbox SET response = ?, updated_at = ? WHERE request_id = ?", (json.dumps(answer), time.time(), request_id))
    return {**answer, "app": app}
