"""Tools that join two steps of a native module so that another app needs a single call: a picture in, a thing out."""

from __future__ import annotations

import io
import json
import math
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from fastapi import HTTPException

from .objects import headers, object_url, unwrap

ROUTE_BYTES = 8_000_000
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
TOOLS = [
    {"name": "vulcan_silhouette_from_image",
     "description": "Cut the outline of a picture (SVG, PNG, JPEG, WebP) and give it thickness to print (write). Keywords: silueta, extruir dibujo.\n"
                    "Creates a silhouette document at the asked size; its STL and SVG come out of the document. Turns the silhouette module on.\n"
                    "Sinónimos: silueta de una imagen, llavero de un dibujo, cortador, extruir un SVG.",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Absolute path of the picture."}, "title": {"type": "string", "maxLength": 200},
         "size_mm": {"type": "number", "exclusiveMinimum": 0, "maximum": 2000, "default": 80, "description": "Longest side of the drawing."},
         "thickness_mm": {"type": "number", "exclusiveMinimum": 0, "maximum": 200, "default": 3}}, "required": ["path"]},
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}},
    {"name": "vulcan_model_from_image",
     "description": "Generate a 3D mesh from a picture (PNG, JPEG, WebP): a queued GPU job (write). Keywords: imagen a 3D, figura desde una foto.\n"
                    "Imports the picture and queues the generation; follow it with daedalus_job_get(job_id). Turns the generation module on.\n"
                    "Sinónimos: foto a modelo 3D, generar figura, malla de una imagen.",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Absolute path of the picture."}, "title": {"type": "string", "maxLength": 200},
         "generator": {"type": "string", "enum": ["trellis", "triposr"], "default": "trellis", "description": "trellis: textured, several GPUs. triposr: a quick draft on one."}},
         "required": ["path"]},
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}},
    {"name": "vulcan_terrain_from_place",
     "description": "Make a printable map model of a place or a route (write): a build job. Keywords: maqueta de un lugar, ruta GPX en relieve.\n"
                    "Give place (GeoJSON or {name, lat, lon}) or path (a GPX, KML or GeoJSON file). A route frames the model and stands on it as a raised "
                    "ribbon; otherwise the coordinates count when they come and the name when they do not. Follow it with gulliver_job_get. Turns the "
                    "terrain module on. Needs internet.\n"
                    "Sinónimos: maqueta del sitio, relieve de la excursión, track del reloj, ciudad impresa.",
     "inputSchema": {"type": "object", "properties": {
         "place": {"description": "GeoJSON (feature, collection or geometry) or an object with name, lat and lon."}, "path": {"type": "string", "description": "Absolute path of a GPX, KML or GeoJSON file, instead of place."},
         "title": {"type": "string", "maxLength": 200},
         "width_m": {"type": "number", "minimum": 100, "maximum": 100000, "description": "Side of the area. Defaults to the size of the shape, at least 1000 m."}}},
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}},
    {"name": "vulcan_model_from_map",
     "description": "Make a printable model of an invented map from its relief file (write): a build job. Keywords: maqueta del mundo de una novela.\n"
                    "Relief, coasts, rivers, woods, walled towns, names, the journey so far and clouds over the unknown, cut to the bed and split by colour. "
                    "Follow it with gulliver_job_get; change it with gulliver_world_model_update. Turns the terrain module on. Works offline.\n"
                    "Sinónimos: imprimir un mapa de fantasía, isla en 3D, hexágonos de un mapa.",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Absolute path of the relief map (JSON, hoard-relief-map)."}, "title": {"type": "string", "maxLength": 120},
         "params": {"type": "object", "description": "Only what should differ from the defaults: size_mm, base, theme, names, trail, fog, tiles... (gulliver_world_model_options)."}},
         "required": ["path"]},
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}},
]


def _picture(args, extra=()) -> Path:
    path = Path(str(args.get("path") or "")).expanduser()
    if not path.is_absolute() or not path.is_file():
        raise HTTPException(400, f"The file does not exist: {path}")
    if path.suffix.lower() not in IMAGES | set(extra):
        raise HTTPException(400, f"{path.suffix or 'This file'} is not a picture this tool reads.")
    return path


def _number(args, key, default, high) -> float:
    try:
        value = float(args.get(key) or default)
    except (TypeError, ValueError):
        raise HTTPException(400, f"{key} must be a number.") from None
    if not 0 < value <= high:
        raise HTTPException(400, f"{key} must be between 0 and {high}.")
    return value


async def _ask(module, port, method, path, **kwargs):
    response = await module.request(method, path, headers=headers(module, port), **kwargs)
    data = response.json()
    if not response.is_success:
        error = data.get("error") if isinstance(data, dict) else data
        if isinstance(error, dict):
            causes = [str(e.get("message") or e) for e in (error.get("details") or {}).get("errors") or [] if isinstance(e, dict)]
            error = "; ".join(causes) or error.get("message")
        raise HTTPException(response.status_code, str(error or (data.get("detail") if isinstance(data, dict) else data))[:500])
    return unwrap(data)


async def silhouette_from_image(module, args, port) -> dict:
    path, size, thickness = _picture(args, {".svg"}), _number(args, "size_mm", 80, 2000), _number(args, "thickness_mm", 3, 200)
    title = (args.get("title") or path.stem.replace("_", " ")).strip()[:200]
    name, data = path.name, path.read_bytes()
    if path.suffix.lower() not in (".svg", ".png"):
        from PIL import Image

        buffer = io.BytesIO()
        Image.open(io.BytesIO(data)).save(buffer, "PNG")
        name, data = path.stem + ".png", buffer.getvalue()
    document = await _ask(module, port, "POST", "/api/v2/documents", json={"name": title, "canvas": {
        "width_mm": size, "height_mm": size, "padding_mm": {"top": 0, "right": 0, "bottom": 0, "left": 0}}})
    document = (await _ask(module, port, "POST", f"/api/v2/documents/{document['id']}/assets", files=[("files[]", (name, data))]))["document"]
    for index, layer in enumerate(document["layers"]):
        changed = await _ask(module, port, "POST", f"/api/v2/documents/{document['id']}/commands", json={
            "command_id": f"thickness-{index}", "base_revision": document["revision"], "type": "set_layer_properties", "payload": {"layer_id": layer, "extrusion_mm": thickness}})
        document = changed["document"]
    return {"ok": True, "id": document["id"], "title": title, "uri": f"hoard://vulcan/silhouette/{document['id']}", "layers": len(document["layers"]),
            "size_mm": size, "thickness_mm": thickness, "url": object_url("plato", document["id"])}


async def model_from_image(module, args, port) -> dict:
    path = _picture(args)
    title = (args.get("title") or path.stem.replace("_", " ")).strip()[:200]

    async def call(name, arguments):
        return await _ask(module, port, "POST", "/api/agent/call", json={"name": name, "arguments": arguments})

    image = await call("image_import", {"path": str(path)})
    job = await call("model_generate", {"image_id": image["id"], "title": title, "generator": args.get("generator") or "trellis"})
    return {"ok": True, "id": job["id"], "title": title, "status": job.get("status"), "uri": f"hoard://vulcan/generation/{job['id']}", "url": object_url("daedalus", job["id"])}


def _points(value) -> list[tuple[float, float]]:
    """Every ``(lon, lat)`` of a GeoJSON value."""
    if isinstance(value, dict):
        found = _points(value.get("coordinates"))
        for key in ("geometry", "features", "geometries"):
            found += _points(value.get(key))
        return found
    if isinstance(value, list):
        if len(value) >= 2 and all(isinstance(v, (int, float)) for v in value[:2]):
            return [(float(value[0]), float(value[1]))]
        return [point for item in value for point in _points(item)]
    return []


def read_place(place) -> dict:
    """``{name, lon, lat, span_m}`` of a place in any of the shapes the family hands over."""
    if isinstance(place, str):
        return {"name": place.strip(), "lon": None, "lat": None, "span_m": 0.0}
    if not isinstance(place, dict):
        raise HTTPException(400, "place must be GeoJSON or an object with name, lat and lon.")
    first = (place.get("features") or [{}])[0] if isinstance(place.get("features"), list) else place
    properties = first.get("properties") if isinstance(first, dict) and isinstance(first.get("properties"), dict) else {}
    name = str(place.get("name") or place.get("title") or place.get("label") or properties.get("name") or properties.get("title") or "").strip()
    lat, lon = place.get("lat", place.get("latitude")), place.get("lon", place.get("lng", place.get("longitude")))
    points = [(float(lon), float(lat))] if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) else _points(place)
    if not points:
        return {"name": name, "lon": None, "lat": None, "span_m": 0.0}
    west, east = min(p[0] for p in points), max(p[0] for p in points)
    south, north = min(p[1] for p in points), max(p[1] for p in points)
    middle = (south + north) / 2
    span = max((north - south) * 111_320, (east - west) * 111_320 * math.cos(math.radians(middle)))
    return {"name": name, "lon": (west + east) / 2, "lat": middle, "span_m": span}


def _has_line(value) -> bool:
    if isinstance(value, list):
        return any(_has_line(item) for item in value if isinstance(item, dict))
    if not isinstance(value, dict):
        return False
    return value.get("type") in ("LineString", "MultiLineString") or any(_has_line(value.get(key)) for key in ("geometry", "features", "geometries"))


def read_route(path) -> tuple[dict, str]:
    """The place a GPX, KML or GeoJSON file speaks of and, when it draws a route, the text of that route."""
    path = Path(str(path)).expanduser()
    if not path.is_absolute() or not path.is_file():
        raise HTTPException(400, f"The file does not exist: {path}")
    if path.stat().st_size > ROUTE_BYTES:
        raise HTTPException(400, "The file is over 8 MB. Simplify the route first.")
    text = path.read_text(encoding="utf-8-sig", errors="replace").strip()
    if not text.startswith("<"):
        try:
            place = json.loads(text)
        except ValueError as error:
            raise HTTPException(400, f"{path.name} is not GPX, KML or GeoJSON.") from error
        found = read_place(place)
        return {**found, "name": found["name"] or path.stem}, text if _has_line(place) else ""
    try:
        root = ElementTree.fromstring(text.encode("utf-8"))
    except ElementTree.ParseError as error:
        raise HTTPException(400, f"{path.name} is not valid XML: {error}") from error
    names = (root.findtext(f"{{*}}{where}", "").strip() for where in ("metadata/{*}name", "trk/{*}name", "rte/{*}name", "Document/{*}name", "name"))
    points, route = [], False
    for item in root.iter():
        tag = str(item.tag).rsplit("}", 1)[-1].lower()
        route = route or tag in ("trkpt", "rtept", "linestring", "track")
        try:
            if tag in ("wpt", "trkpt", "rtept"):
                points.append([float(item.get("lon")), float(item.get("lat"))])
            elif tag == "coordinates":
                points += [[float(v) for v in one.split(",")[:2]] for one in (item.text or "").split() if "," in one]
        except (TypeError, ValueError):
            continue
    if not points and not route:
        raise HTTPException(400, f"{path.name} has neither a route nor a marked point.")
    return read_place({"name": next(filter(None, names), path.stem), "coordinates": points}), text if route else ""


async def terrain_from_place(module, args, port) -> dict:
    if args.get("path"):
        found, route = read_route(args["path"])
    else:
        found = read_place(args.get("place"))
        route = json.dumps(args["place"], ensure_ascii=False) if _has_line(args.get("place")) else ""
    title = str(args.get("title") or found["name"] or "").strip()[:200]
    if found["lon"] is None and not (found["name"] or title):
        raise HTTPException(400, "The place has neither coordinates nor a name.")
    arguments = {"name": title or f"{found['lat']:.3f}, {found['lon']:.3f}", "build": True}
    if found["lon"] is None:
        arguments["place"] = found["name"] or title
    else:
        side = _number(args, "width_m", max(1000.0, min(100000.0, found["span_m"] * 1.15)), 100000)
        arguments["params"] = {"lon": found["lon"], "lat": found["lat"], "width_m": side, "height_m": side}
        if route:
            arguments["params"]["track"] = route
    made = await _ask(module, port, "POST", "/api/agent/call", json={"name": "model_create", "arguments": arguments})
    model, job = made.get("model") or made, made.get("job") or {}
    return {"ok": True, "id": model["id"], "title": model.get("name") or title, "job": job.get("id") or model.get("job"), "uri": f"hoard://vulcan/terrain/{model['id']}",
            "url": object_url("gulliver", model["id"])}


async def model_from_map(module, args, port) -> dict:
    path = Path(str(args.get("path") or "")).expanduser()
    if not path.is_absolute() or not path.is_file():
        raise HTTPException(400, f"The file does not exist: {path}")
    params = args.get("params") or {}
    if not isinstance(params, dict):
        raise HTTPException(400, "params must be an object.")
    # what a map says of its own model (the recipe chosen beside it) counts, and what is asked here counts more
    try:
        own = json.loads(path.read_text(encoding="utf-8")).get("model") or {}
    except (OSError, ValueError, AttributeError):
        own = {}
    made = await _ask(module, port, "POST", "/api/agent/call", json={"name": "world_model_create", "arguments": {
        "path": str(path), "name": str(args.get("title") or "").strip()[:120], "params": {**(own if isinstance(own, dict) else {}), **params}, "build": True}})
    job = made.get("job") or {}
    return {"ok": True, "id": made["id"], "title": made.get("name"), "job": job.get("id") if isinstance(job, dict) else job, "uri": f"hoard://vulcan/terrain/{made['id']}",
            "url": object_url("gulliver", made["id"])}


WORK = {"vulcan_silhouette_from_image": ("plato", silhouette_from_image), "vulcan_model_from_image": ("daedalus", model_from_image),
        "vulcan_terrain_from_place": ("gulliver", terrain_from_place), "vulcan_model_from_map": ("gulliver", model_from_map)}
NAMES = {name: module for name, (module, _work) in WORK.items()}


async def run(name, modules, args, port) -> dict:
    module, work = WORK[name]
    return await work(modules[module], args, port)
