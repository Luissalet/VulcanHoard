"""The tools of the print bench for the agents."""

from __future__ import annotations

import base64
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..hoard_link.agentkit import AppError, Tool, ann
from .lessons import FAULTS
from .plastics import PLASTICS

INSTRUCTIONS = (
    "The print bench: a queue of pieces, a plan that shares them out in beds between the declared printers, the spools of Home Hoard, and what came out of each print. Sizes in mm, weights in grams, times in seconds, dates in the "
    "person's local time. Add pieces with print_queue_add and read the result with print_queue; the plan is made by itself. Read print_estimate before promising a time or a price. print_start and print_control move a real printer: only "
    "when the person asks for that very bed, with confirm=true. When a print ends, ask how it came out and write it with print_result: what failed goes back to the queue with the change that worked before."
)
SETTINGS = ("layer_mm, walls, infill_pct, top_layers, bottom_layers, supports (true/false), support_type (tree/normal), support_gap_mm, brim_mm, raft_layers, nozzle_c, bed_c, speed_pct, first_layer_speed_pct, fan_pct, retract_mm. "
            "Leave out what the printer's own profile should decide.")
MATERIALS = ", ".join(PLASTICS)


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QueueArgs(Args):
    q: str = Field("", max_length=120, description="Only the pieces whose name has these words.")
    beds: bool = Field(True, description="Also the beds of the plan.")


class AddArgs(Args):
    path: str = Field("", max_length=1000, description="Absolute path of an STL, 3MF, OBJ, GLB or a sliced G-code.")
    uri: str = Field("", max_length=300, description="hoard:// address of the piece: a library model or a thing of another app that gives a mesh.")
    model: int | None = Field(None, ge=1, description="Library model id.")
    title: str = Field("", max_length=160)
    copies: int = Field(1, ge=1, le=500)
    due: str | None = Field(None, max_length=40, description="When it is needed: 2026-12-24T18:00, or a day.")
    priority: int = Field(0, ge=-1, le=2, description="-1 when there is room, 0 normal, 1 before the rest, 2 now.")
    material: str | None = Field(None, max_length=30, description=MATERIALS)
    colours: list[str] | None = Field(None, max_length=16, description="#rrggbb or a common name, one per filament of the piece in slot order. Empty: any colour, or the ones the 3MF carries.")
    settings: dict[str, Any] | None = Field(None, description=SETTINGS)
    printers: list[str] | None = Field(None, max_length=20, description="Only on these printers (name or id).")
    note: str = Field("", max_length=600)


class ChangeArgs(Args):
    item: str = Field(..., max_length=80, description="Id of the line of the queue.")
    title: str | None = Field(None, max_length=160)
    copies: int | None = Field(None, ge=1, le=500, description="Copies in all, counting those already printed.")
    due: str | None = Field(None, max_length=40, description="Empty text takes the date away.")
    priority: int | None = Field(None, ge=-1, le=2)
    material: str | None = Field(None, max_length=30)
    colours: list[str] | None = Field(None, max_length=16)
    settings: dict[str, Any] | None = Field(None, description=SETTINGS + " null clears one.")
    printers: list[str] | None = Field(None, max_length=20)
    note: str | None = Field(None, max_length=600)
    status: Literal["queued", "held", "removed"] | None = Field(None, description="held keeps it out of the plan; removed takes it off the queue (print_undo brings it back).")


class PlanArgs(Args):
    from_scratch: bool = Field(False, description="Also share out again the beds the person arranged or sliced. Only when asked.")


class BedArgs(Args):
    bed: str = Field(..., max_length=80)
    image: bool = Field(True, description="Return the bed drawn from above.")


class Spot(Args):
    piece: str = Field(..., max_length=40, description="Id of the piece on the bed.")
    x: float | None = Field(None, description="Left edge of its turned box, mm from the left of the bed.")
    y: float | None = Field(None, description="Front edge, mm from the front of the bed.")
    turn: float | None = Field(None, description="Degrees, anticlockwise from above.")


class BedChangeArgs(Args):
    action: Literal["move", "put", "take_off", "new", "keep", "free", "printer", "before", "spools"] = Field(..., description=(
        "move: spots. put: item and copies (or piece, from another bed) onto bed. take_off: pieces back to the queue. new: a bed of its own for item on printer. keep or free: the plan leaves the bed as it is, or may change it. "
        "printer: send the bed to printer. before: print it before that bed ('' for last). spools: choose the spool of each filament."))
    bed: str = Field("", max_length=80)
    item: str | None = Field(None, max_length=80)
    copies: int = Field(1, ge=1, le=100)
    piece: str | None = Field(None, max_length=40)
    pieces: list[str] | None = Field(None, max_length=200)
    spots: list[Spot] | None = Field(None, max_length=200)
    printer: str | None = Field(None, max_length=80)
    before: str | None = Field(None, max_length=80)
    spools: dict[str, str] | None = Field(None, description="{position of the filament from 0: spool id}")


class SliceArgs(Args):
    bed: str = Field(..., max_length=80)


class StartArgs(Args):
    bed: str = Field(..., max_length=80)
    confirm: bool = Field(False, description="true only when the person has asked to print this bed now.")
    force: bool = Field(False, description="Start although the filament does not reach. Only when the person says so.")


class ControlArgs(Args):
    bed: str = Field(..., max_length=80)
    action: Literal["pause", "resume", "cancel", "finish"] = Field(..., description="finish: a bed started by hand is over.")
    confirm: bool = Field(False, description="Needed to cancel: what is printed is lost.")


class ResultArgs(Args):
    bed: str = Field(..., max_length=80)
    result: Literal["ok", "failed", "partly"] = "ok"
    faults: list[str] | None = Field(None, max_length=6, description=", ".join(f"{k} ({v[1].lower()})" for k, v in FAULTS.items()))
    pieces: dict[str, list[str] | Literal["ok"]] | None = Field(None, description="Piece by piece: {id of the piece: 'ok' or its faults}. The rest came out well with result=partly.")
    note: str = Field("", max_length=600)
    photo_path: str = Field("", max_length=1000, description="Absolute path of a picture of how it came out.")


class AdviceArgs(Args):
    item: str = Field(..., max_length=80)
    apply: dict[str, Any] | None = Field(None, description="A change of the advice to take: it goes to the settings of the piece.")
    refuse: dict[str, Any] | None = Field(None, description="A change not to offer again for this piece.")


class EstimateArgs(Args):
    path: str = Field("", max_length=1000, description="Absolute path of the file.")
    uri: str = Field("", max_length=300, description="hoard:// address of the piece.")
    model: int | None = Field(None, ge=1, description="Library model id.")
    copies: int = Field(1, ge=1, le=100)
    material: str | None = Field(None, max_length=30, description=MATERIALS)
    colours: list[str] | None = Field(None, max_length=16)
    printer: str | None = Field(None, max_length=80)
    settings: dict[str, Any] | None = Field(None, description=SETTINGS)
    slice: bool = Field(False, description="Slice it for real, when the slicer is installed and the printer has its presets: exact time, grams, supports and purge. It takes from seconds to a few minutes.")
    matrix: list[float] | None = Field(None, min_length=16, max_length=16, description="An orientation to slice it in, 4×4 by rows.")


class CostArgs(Args):
    uri: str = Field("", max_length=300, description="hoard:// address of the piece it came from.")
    item: str = Field("", max_length=80, description="Line of the queue.")
    model: int | None = Field(None, ge=1)


class PrintersArgs(Args):
    find: bool = Field(False, description="Also the printers set up in the slicer of this computer, ready for print_printer_save.")


class PrinterArgs(Args):
    id: str | None = Field(None, max_length=80, description="An existing one, by id or name; empty makes a new one.")
    name: str | None = Field(None, max_length=80)
    bed: list[float] | None = Field(None, min_length=3, max_length=3, description="[width, depth, height] in mm.")
    nozzle_mm: float | None = Field(None, ge=0.1, le=2)
    slots: int | None = Field(None, ge=1, le=32, description="Filaments it can hold at once.")
    materials: list[str] | None = Field(None, max_length=20, description=MATERIALS)
    speed: Literal["slow", "normal", "fast"] | None = None
    quiet: list[list[str]] | None = Field(None, max_length=4, description="Hours it must not run: [['23:30','23:59'],['00:00','08:00']].")
    round: bool | None = None
    enabled: bool | None = Field(None, description="false leaves it out of the plan.")
    watts: float | None = Field(None, ge=0, le=5000)
    price: float | None = Field(None, ge=0)
    life_h: float | None = Field(None, ge=100)
    change_s: float | None = Field(None, ge=0, le=1800, description="Seconds of a change of filament, without what it pours away.")
    purge_factor: float | None = Field(None, ge=0, le=3, description="1 is what the slicers pour away between colours; 0 for printers with a nozzle per colour.")
    link: dict[str, Any] | None = Field(None, description="{kind: by_hand|moonraker|octoprint|prusalink|simulated, url, camera?, folder? (by_hand)}. Keys and passwords are typed by the person on the page.")
    profile: dict[str, Any] | None = Field(None, description="Presets of the slicer: {slicer: orcaslicer, machine, process, filaments: {PLA: name}}.")
    loaded: list[dict[str, Any]] | None = Field(None, max_length=32, description="What is on it: [{slot, spool}] or [{slot, material, colour}].")
    remove: bool = Field(False, description="Take the printer away.")


class FilamentArgs(Args):
    action: Literal["list", "save", "remove", "buy"] = "list"
    spool: dict[str, Any] | None = Field(None, description="save: {id?, material, colour, name?, brand?, left_g? or weighed_g? (the spool on the scales), total_g?, tare_g?, price?, location?}. remove: {id}.")
    lines: list[dict[str, Any]] | None = Field(None, max_length=20, description="buy: [{material, colour, grams}] for the shopping list; empty: what the plan is short of.")


class FitArgs(Args):
    printer: str = Field(..., max_length=80)
    material: str = Field(..., max_length=30)
    clearance_mm: float | None = Field(None, ge=0, le=2, description="The gap that went in well; empty only reads it.")
    note: str = Field("", max_length=200)


class SettingsArgs(Args):
    presence: dict[str, Any] | None = Field(None, description="{week: {mon: [['07:30','09:00'],['18:00','23:30']], ...}, away: [{from, to}], home: [{from, to}]}: when somebody can take a bed off.")
    money: dict[str, Any] | None = Field(None, description="{currency, kwh (price), labour_h, minutes_bed, minutes_piece}")
    material: str | None = Field(None, max_length=30, description="The usual plastic.")
    automatic: bool | None = Field(None, description="Share out by itself when the queue changes.")


class HistoryArgs(Args):
    q: str = Field("", max_length=120)
    limit: int = Field(20, ge=1, le=100)
    days: int = Field(30, ge=1, le=3650, description="For the totals.")


class NoArgs(Args):
    pass


def _short(view: dict[str, Any], q: str = "", beds: bool = True) -> dict[str, Any]:
    from datetime import datetime

    def when(at):
        return datetime.fromtimestamp(at).strftime("%Y-%m-%dT%H:%M") if at else None

    names = {p["id"]: p["name"] for p in view["printers"]}
    words = q.casefold().split()
    items = [{"id": i["id"], "title": i["title"], "copies": i["copies"], "done": i["done"], "pending": i["pending"], "material": i["material"], "colours": i["colours_shown"], "due": when(i["due"]), "ready_at": when(i["ready_at"]), "late": i["late"],
              "priority": i["priority"], "grams_each": i["grams"], "seconds_each": i["seconds"], "from": i["source_uri"] or None, "watch": [w["en"] for w in i["warnings"]], "advice": [{"change": a["change"], "why": f"{a['fault_name']['en']}: {a['words']['en']}",
              "worked": f"{a['times']} of {a['of']}" if a["source"] == "worked" else "usual first step"} for a in i["advice"]["advice"]]} for i in view["items"] if all(w in i["title"].casefold() for w in words)]
    out = {"ok": True, "queue": items, "printers": [{"id": p["id"], "name": p["name"], "state": p["live"].get("state") or ("by hand" if not p["remote"] else "unknown"), "bed_now": p["bed_now"]} for p in view["printers"]],
           "left_out": [{"title": r["title"], "copies": r["copies"], "why": r["words"]["en"]} for r in view["left"]], "filament_missing": view["buy"], "planned_at": when(view["planned_at"])}
    if beds:
        out["beds"] = [{"id": b["id"], "printer": names.get(b["printer_id"]), "status": b["status"], "title": b["title"], "pieces": len(b["pieces"]), "start": when(b.get("start") or b.get("started_at")), "end": when(b.get("end") or (b.get("progress") or {}).get("ends")),
                        "progress": (b.get("progress") or {}).get("progress"), "grams": b["figures"].get("grams"), "purge_g": b["figures"].get("purge_g"), "seconds": b["figures"]["seconds"], "source": b["figures"].get("source"), "kept": b["fixed"], "cost": b["cost"]["total"],
                        "short_of_filament": [f for f in b.get("filament") or [] if not f["enough"]]} for b in view["beds"]]
    return out


def picture_of(bench, ident: str) -> bytes:
    from . import drawing, plan

    bed = bench._bed(ident)
    printer, pieces = bench.printer(bed["printer_id"]), []
    chosen = bench.filament_plan([b for b in bench.timeline() if b["id"] == bed["id"]])["beds"].get(bed["id"]) or []
    shown = {f.get("colour"): f.get("colour_shown") or f.get("colour") for f in chosen}
    for p, u in zip(bed["pieces"], bench._units(bed)):
        if u.item["kind"] != "mesh":
            continue
        first = max(u.bands, key=lambda b: b["share"])["colour"]
        pieces.append({"id": p["id"], "x": p["x"], "y": p["y"], "turn": p["turn"], "size": u.item["shape"]["size"], "picture": u.item["shape"]["picture"], "colour": shown.get(first) or first})
    many = len(bed["figures"]["filaments"]) > 1
    return drawing.bed(printer, pieces, clashes=bench.clashes(bed) if bed["status"] in ("planned", "ready") and not bed.get("whole") else [], tower=plan.tower(printer) if many else None)


def _need(value: Any, name: str) -> Any:
    if not value:
        raise ValueError(f"{name} is needed for that.")
    return value


def run_bed(bench, a: BedArgs) -> dict[str, Any]:
    bed = bench.bed(a.bed)
    names = {i["id"]: i["title"] for i in bench.items("all")}
    out = {"ok": True, "bed": {**bed, "pieces": [{**p, "title": names.get(p["item"])} for p in bed["pieces"]]}, "check": bench.check(bed["id"]) if bed["status"] in ("planned", "ready") else None}
    if a.image:
        out["image"] = {"mime": "image/png", "base64": base64.b64encode(picture_of(bench, bed["id"])).decode("ascii")}
    return out


def run_change(bench, a: BedChangeArgs) -> dict[str, Any]:
    if a.action == "move":
        return {"ok": True, "bed": bench.move(_need(a.bed, "bed"), [{"id": s.piece, **{k: v for k, v in (("x", s.x), ("y", s.y), ("turn", s.turn)) if v is not None}} for s in _need(a.spots, "spots")])}
    if a.action == "put":
        return {"ok": True, "bed": bench.put(_need(a.bed, "bed"), item=a.item, piece=a.piece, copies=a.copies)}
    if a.action == "take_off":
        return bench.take_off(_need(a.pieces or ([a.piece] if a.piece else None), "pieces"))
    if a.action == "new":
        return {"ok": True, "bed": bench.new_bed(_need(a.printer, "printer"), _need(a.item, "item"), a.copies)}
    options: dict[str, Any] = {"keep": {"fixed": True}, "free": {"fixed": False}, "printer": {"printer": a.printer}, "before": {"before": a.before or ""}, "spools": {"spools": a.spools}}[a.action]
    if a.action in ("printer", "spools"):
        _need(options[a.action], a.action)
    return {"ok": True, "bed": bench.keep(_need(a.bed, "bed"), **options)}


def run_start(bench, a: StartArgs) -> dict[str, Any]:
    if not a.confirm:
        raise AppError("confirm_required", "Starting a printer needs confirm=true.", hint="Ask the person first, naming the bed and the printer.", details={"check": bench.check(a.bed)})
    return bench.start(a.bed, force=a.force)


def run_control(bench, a: ControlArgs) -> dict[str, Any]:
    if a.action == "cancel" and not a.confirm:
        raise AppError("confirm_required", "Cancelling loses what is printed: it needs confirm=true.")
    return {"ok": True, "bed": bench.control(a.bed, a.action)}


def run_result(bench, a: ResultArgs) -> dict[str, Any]:
    photo = None
    if a.photo_path:
        from pathlib import Path

        path = Path(a.photo_path).expanduser()
        if not path.is_absolute() or not path.is_file() or path.stat().st_size > 40_000_000:
            raise ValueError(f"There is no picture at {a.photo_path}.")
        photo = path.read_bytes()
    return bench.result(a.bed, result=a.result, faults=a.faults, pieces=a.pieces, note=a.note, photo=photo)


def run_advice(bench, a: AdviceArgs) -> dict[str, Any]:
    if a.apply:
        return {"ok": True, "item": bench.take_advice(a.item, a.apply)}
    if a.refuse:
        return {"ok": True, "item": bench.take_advice(a.item, a.refuse, accept=False)}
    item = bench.item(a.item)
    return {"ok": True, "id": item["id"], "title": item["title"], "settings": item["settings"], "watch": item["warnings"], **item["advice"]}


def run_printers(bench, a: PrintersArgs) -> dict[str, Any]:
    keep = ("id", "name", "model", "nozzle_mm", "slots", "materials", "loaded", "speed", "quiet", "enabled", "link", "profile", "live", "bed_now", "watts", "price")
    out = {"ok": True, "printers": [{**{k: p.get(k) for k in keep}, "bed_mm": p["bed"]} for p in bench.view()["printers"]]}
    if a.find:
        out["in_the_slicer"] = bench.known_printers()[:20]
    return out


def run_printer(bench, a: PrinterArgs) -> dict[str, Any]:
    values = a.model_dump(exclude_none=True)
    if values.pop("remove", False):
        return bench.remove_printer(_need(a.id, "id"))
    if any(k in (values.get("link") or {}) for k in ("key", "password")):
        raise ValueError("Keys and passwords are typed by the person on the page of the printer.")
    saved = bench.save_printer(values)
    return {"ok": True, "printer": {k: v for k, v in saved.items() if k != "link"}, "link": saved["link"].get("kind")}


def run_filament(bench, a: FilamentArgs) -> dict[str, Any]:
    if a.action == "save":
        return {"ok": True, "spool": bench.stock.save(dict(_need(a.spool, "spool")))}
    if a.action == "remove":
        return bench.stock.remove(_need((a.spool or {}).get("id"), "spool.id"))
    if a.action == "buy":
        lines = a.lines or bench.filament_plan()["buy"]
        return bench.stock.buy(_need(lines, "lines"))
    bench.stock.refresh(force=True)
    found = bench.filament_plan()
    return {"ok": True, "spools": bench.stock.list(False), "after_the_plan_g": found["left"], "missing": found["buy"], "home": bench.stock.home}


def run_settings(bench, a: SettingsArgs) -> dict[str, Any]:
    return {"ok": True, **bench.set_preferences(a.model_dump(exclude_none=True))}


def run_cost(bench, a: CostArgs) -> dict[str, Any]:
    uri = f"hoard://vulcan/model/{a.model}" if a.model else a.uri
    if not uri and not a.item:
        raise ValueError("Say which piece: uri, model or item.")
    return bench.spent_on(uri=uri, item=a.item)


def _changed(bench, a: ChangeArgs) -> dict[str, Any]:
    values = a.model_dump(exclude_unset=True)
    return {"ok": True, "item": bench.change(values.pop("item"), {k: v for k, v in values.items() if v is not None or k == "due"})}


TOOLS: list[Tool] = [
    Tool("print_queue", "The print queue, the beds planned and how the printers are. Keywords: cola de impresión, qué se está imprimiendo.\nEach piece with how many are left, when it will be ready and what to watch for; each bed with its printer, hours, "
         "grams and cost; what does not fit anywhere and the filament that is missing.\nSinónimos: qué queda por imprimir, cuándo estará, cómo va la impresora, camas, plan de impresión.", QueueArgs, ann(True), lambda b, a: _short(b.view(), a.q, a.beds), capped=False),
    Tool("print_queue_add", "Put a piece in the print queue: how many and for when (write). Keywords: imprimir, a la cola, para el viernes.\nTakes a file, a library model or a thing of another app. The plan shares it out by itself; nothing starts printing. "
         "Returns grams and time of each, what to watch for and the change that worked before on pieces like it.\nSinónimos: quiero imprimir esto, ponlo a imprimir, cuatro copias, añadir a la cola.", AddArgs, ann(False, False, False), lambda b, a: {"ok": True, "item": b.add(**a.model_dump())}, timeout_s=180),
    Tool("print_queue_change", "Change a piece of the queue: copies, date, colour, plastic, settings; hold or remove it (write). Keywords: cambiar la cola.\nSinónimos: quítalo de la cola, para antes, en negro, más copias, con soportes.", ChangeArgs, ann(False, False, True), _changed),
    Tool("print_plan", "Share the queue out in beds again (write). Keywords: repartir, planificar las camas.\nIt is done by itself when the queue changes; use it to force it. The beds the person arranged stay unless from_scratch.\nSinónimos: replanifica, reorganiza las camas, qué va junto.",
         PlanArgs, ann(False, False, True), lambda b, a: _short(b.make_plan(keep=not a.from_scratch)), timeout_s=180, capped=False),
    Tool("print_bed_get", "One bed: its pieces in their place, hours, filament, cost and what stands in the way of printing it. Keywords: ver la cama.\nWith image, the bed from above.\nSinónimos: enséñame la cama, cabe todo, qué falta para imprimir.", BedArgs, ann(True), run_bed, capped=False),
    Tool("print_bed_change", "Arrange a bed: move or turn pieces, add, take off, new bed, other printer, order, spools (write). Keywords: mover en la cama.\nThe bed is worked out again and the plan respects it from then on.\n"
         "Sinónimos: gira esta pieza, pásala a la otra impresora, junta estas dos, deja esta cama como está.", BedChangeArgs, ann(False, False, False), run_change),
    Tool("print_bed_slice", "Slice a bed as it is, for its real time and grams and to have its G-code (write). Keywords: laminar la cama.\nUses the slicer of this computer with the presets of the printer, without opening it.\nSinónimos: lamina, genera el gcode, tiempo exacto.",
         SliceArgs, ann(False, False, True), lambda b, a: b.slice(a.bed), timeout_s=900),
    Tool("print_start", "Send a bed to its printer and start it (only when the person asks for it; confirm=true). Keywords: empezar a imprimir, lanzar.\nChecks first that the printer is free, the pieces do not touch and the filament reaches; says which spool would do when it does not. "
         "For a printer without connection it notes that it has started.\nSinónimos: imprime esta cama, dale, manda a la impresora.", StartArgs, ann(False, True, False, open_world=True), run_start, timeout_s=300),
    Tool("print_control", "Pause, resume or cancel what is printing (only when asked). Keywords: pausar, parar la impresora.\nSinónimos: detén la impresión, sigue, cancela, ya ha terminado.", ControlArgs, ann(False, True, False, open_world=True), run_control, timeout_s=90),
    Tool("print_result", "Write down how a print came out: well, or what failed, whole or piece by piece, with a picture (write). Keywords: ha salido bien, se despegó.\nWhat failed goes back to the queue, and the answer brings the change that worked before. It frees the printer.\n"
         "Sinónimos: hilos, capa corrida, soporte pegado, se levantó, resultado de la impresión.", ResultArgs, ann(False, False, False), run_result),
    Tool("print_advice", "What was learnt about a piece: the odds of failing and the setting that worked on it or on others like it. Keywords: qué ajuste usar.\napply takes a change, refuse stops offering it.\nSinónimos: por qué falla, cómo la imprimo mejor, qué funcionó la otra vez.",
         AdviceArgs, ann(False, False, True), run_advice),
    Tool("print_estimate", "Time, grams and cost of printing a piece, without queuing it. Keywords: cuánto tarda, cuánto cuesta imprimir.\nCost split in filament, supports, colour changes, electricity, machine, labour and failures. slice=true gives the exact figures with the slicer.\n"
         "Sinónimos: presupuesto de una pieza, gramos, horas, precio de coste, necesita soportes.", EstimateArgs, ann(True), lambda b, a: b.quote(**a.model_dump()), timeout_s=900, capped=False),
    Tool("print_cost", "What the prints of a piece have really cost, failures included. Keywords: coste real de una pieza.\nSinónimos: cuánto me ha costado, gasto de filamento, coste por unidad.", CostArgs, ann(True), run_cost),
    Tool("print_printers", "The printers declared: bed, filaments on them, connection and state. Keywords: impresoras.\nfind=true adds the ones set up in the slicer.\nSinónimos: qué impresoras tengo, qué filamento lleva puesto, tamaño de la cama.", PrintersArgs, ann(True), run_printers, capped=False),
    Tool("print_printer_save", "Declare or change a printer (write). Keywords: añadir impresora.\nIt speaks to nothing until a bed is started or a connection is given.\nSinónimos: nueva impresora, cambiar de filamento, conectar la impresora, horas de silencio.", PrinterArgs, ann(False, False, True), run_printer),
    Tool("print_filament", "The spools: what is left, what the plan will use and what is missing; write one down or buy more (write). Keywords: rollos, filamento.\nThe spools are kept in Home Hoard. buy sends to the shopping list what the plan is short of.\n"
         "Sinónimos: cuánto filamento queda, me llega, he abierto un rollo, apunta filamento en la compra.", FilamentArgs, ann(False, False, False), run_filament, capped=False),
    Tool("print_fit", "The gap that makes two parts fit on a printer with a plastic: read it or keep the one that went in well (write). Keywords: holgura, encaje.\nSinónimos: tolerancia de la impresora, entra justo, prueba de encaje.", FitArgs, ann(False, False, True),
         lambda b, a: b.fit(a.printer, a.material, a.clearance_mm, a.note)),
    Tool("print_settings", "When there is somebody to take the beds off, the price of electricity and the usual plastic; read or change (write). Keywords: horario de casa.\nSinónimos: estoy fuera hasta el lunes, no imprimas de noche, precio de la luz.", SettingsArgs, ann(False, False, True), run_settings),
    Tool("print_history", "What has been printed: result, picture, time and cost of each bed, and totals. Keywords: historial de impresiones.\nSinónimos: qué imprimí, cuántas han fallado, gramos del mes, horas de impresora.", HistoryArgs, ann(True),
         lambda b, a: {"ok": True, "prints": b.history(a.limit, a.q), "totals": b.totals(a.days)}, capped=False),
    Tool("print_undo", "Take back the last change of the queue or the beds (write). Keywords: deshacer.\nSinónimos: vuelve atrás, no quería mover eso.", NoArgs, ann(False, False, False), lambda b, a: b.undo()),
]
