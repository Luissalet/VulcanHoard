"""The print bench as a module of the studio: its page, its routes and its tools."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .. import slicers
from ..hoard_link.agentkit import AppError, call_tool, make_agent_router, tool_catalog
from ..hoard_link.copilot import install_copilot
from ..hoard_link.guard import install_guard
from ..hoard_link.tokens import read_or_create_token
from .bench import Bench
from .links import Away
from .said import for_page
from .tools import INSTRUCTIONS, TOOLS, picture_of

WEB = Path(__file__).resolve().parent / "web"
MAX_UPLOAD = 400_000_000


def executable_of(library: Path) -> str | None:
    """The slicer that can work without a window, among those the library knows."""
    found = {r["id"]: r["path"] for r in slicers.list_slicers(library)["slicers"] if r["available"]}
    return found.get("orcaslicer") or found.get("bambustudio")


def create_app(data_dir: str | Path, port: int = 5186, *, library: Path | None = None, bench: Bench | None = None, automatic: bool = True) -> FastAPI:
    data_dir = Path(data_dir).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    token = read_or_create_token(data_dir / "mcp-token")
    library = Path(library) if library else data_dir

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.bench = bench or await asyncio.to_thread(Bench, data_dir, library=lambda: library, executable=lambda: executable_of(library), url=f"http://127.0.0.1:{port}", background=automatic)
        try:
            yield
        finally:
            await retry_shutdown()

    async def retry_shutdown():
        found = getattr(app.state, "bench", None)
        if found is not None:
            await asyncio.to_thread(found.close)
            app.state.bench = None

    app = FastAPI(title="Vulcan's Hoard", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.retry_shutdown = retry_shutdown
    install_guard(app, port_getter=lambda: port, allowed_env="VULCAN_ALLOWED_HOSTS")
    install_copilot(app, "vulcan", str(data_dir), app_name="Vulcan's Hoard")

    def of(request: Request) -> Bench:
        return request.app.state.bench

    @app.exception_handler(ValueError)
    @app.exception_handler(LookupError)
    @app.exception_handler(Away)
    async def said(request: Request, error: Exception):
        status, code = (404, "not_found") if isinstance(error, LookupError) and not isinstance(error, (KeyError, IndexError)) else (502, "printer_away") if isinstance(error, Away) else (400, "invalid")
        return JSONResponse({"ok": False, "error": for_page(str(error), request.headers.get("accept-language")), "code": code}, status_code=status)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "vulcan-print"}

    def run(name: str, arguments: dict[str, Any], request: Request):
        try:
            return call_tool(TOOLS, of(request), name, arguments)
        except Away as error:
            raise AppError("printer_away", str(error), status=502) from error
        except KeyError:
            raise
        except LookupError as error:
            raise AppError("not_found", str(error), status=404) from error

    app.include_router(make_agent_router(tools_fn=lambda: tool_catalog(TOOLS), call_fn=run, token_fn=lambda: token, instructions=INSTRUCTIONS, app_name="vulcan", tools=TOOLS, skills=False, ctx_fn=of))

    # ---------------------------------------------------------------- the page
    @app.get("/api/print/view")
    async def view(request: Request, since: int = -1, wait: float = 0):
        """The bench. With ``since`` and ``wait`` it answers when something changes (or when the time is up)."""
        found = of(request)
        for _ in range(int(min(wait, 25) * 4)):
            if found.version != since or await request.is_disconnected():
                break
            await asyncio.sleep(0.25)
        if found.version == since:
            return {"ok": True, "version": since, "same": True, "now": found.clock(), "beds": await run_in_threadpool(lambda: [{"id": b["id"], "progress": found.progress(b)} for b in found._beds("printing", "paused")])}
        return await run_in_threadpool(found.view)

    @app.get("/api/print/shapes/{sha}")
    def shape(request: Request, sha: str):
        return JSONResponse(of(request).shape_of(sha), headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @app.get("/api/print/pieces/{ident}/file")
    def piece_file(request: Request, ident: str):
        """The file of a piece, for the viewer."""
        bench_ = of(request)
        item = bench_.item(ident)
        path = Path(bench_.db.one("SELECT path FROM items WHERE id = ?", (item["id"],))["path"])
        if not path.is_file():
            raise HTTPException(404, "The file is gone.")
        return FileResponse(path, filename=item["title"] + path.suffix)

    @app.post("/api/print/items")
    async def add(request: Request):
        if "multipart/form-data" not in request.headers.get("content-type", ""):
            body = await request.json()
            return {"ok": True, "item": await run_in_threadpool(lambda: of(request).add(**body))}
        form = await request.form(max_part_size=MAX_UPLOAD)
        wishes = json.loads(str(form.get("wishes") or "{}"))
        out = []
        for file in form.getlist("files"):
            name = Path(getattr(file, "filename", "") or "piece.stl").name
            folder = data_dir / "arrived"
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / name
            with target.open("wb") as stream:
                while chunk := await file.read(1 << 20):
                    stream.write(chunk)
            try:
                item = await run_in_threadpool(lambda: of(request).add(path=str(target), **wishes))
                out.append({"ok": True, "name": name, "item": item})
            except (ValueError, LookupError) as error:
                out.append({"ok": False, "name": name, "error": for_page(str(error), request.headers.get("accept-language"))})
            finally:
                target.unlink(missing_ok=True)
        return {"ok": any(r["ok"] for r in out), "files": out}

    @app.get("/api/print/items/{ident}")
    def item(request: Request, ident: str):
        found = of(request)
        return {"ok": True, "item": found.item(ident), "spent": found.spent_on(item=ident)}

    @app.patch("/api/print/items/{ident}")
    def change(request: Request, ident: str, body: dict):
        return {"ok": True, "item": of(request).change(ident, body)}

    @app.post("/api/print/order")
    def order(request: Request, body: dict):
        return of(request).order(body["items"])

    @app.post("/api/print/items/{ident}/advice")
    def advice(request: Request, ident: str, body: dict):
        return {"ok": True, "item": of(request).take_advice(ident, body["change"], bool(body.get("accept", True)))}

    @app.post("/api/print/plan")
    def make_plan(request: Request, body: dict | None = None):
        return of(request).make_plan(keep=not (body or {}).get("from_scratch"))

    @app.get("/api/print/beds/{ident}")
    def bed(request: Request, ident: str):
        return {"ok": True, "bed": of(request).bed(ident)}

    @app.get("/api/print/beds/{ident}/picture.png")
    def bed_picture(request: Request, ident: str):
        return Response(picture_of(of(request), ident), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/print/beds/{ident}/check")
    def check(request: Request, ident: str):
        return of(request).check(ident)

    @app.post("/api/print/beds")
    def new_bed(request: Request, body: dict):
        return {"ok": True, "bed": of(request).new_bed(body["printer"], body["item"], int(body.get("copies") or 1))}

    @app.post("/api/print/beds/{ident}/{action}")
    def act(request: Request, ident: str, action: str, body: dict | None = None):
        found, body = of(request), body or {}
        if action == "move":
            return {"ok": True, "bed": found.move(ident, body["pieces"])}
        if action == "put":
            return {"ok": True, "bed": found.put(ident, **{k: v for k, v in body.items() if k in ("item", "piece", "copies", "x", "y", "turn")})}
        if action == "keep":
            return {"ok": True, "bed": found.keep(ident, **{k: v for k, v in body.items() if k in ("fixed", "printer", "before", "spools")})}
        if action == "slice":
            out = found.slice(ident)
            return out if out["ok"] else {**out, "error": for_page(out["error"], request.headers.get("accept-language"))}
        if action == "start":
            return found.start(ident, force=bool(body.get("force")))
        if action in ("pause", "resume", "cancel", "finish"):
            return {"ok": True, "bed": found.control(ident, action)}
        if action == "result":
            return found.result(ident, **{k: v for k, v in body.items() if k in ("result", "faults", "pieces", "note")})
        if action == "open":
            rows = {r["id"]: r for r in slicers.list_slicers(library)["slicers"] if r["available"]}
            chosen = rows.get("orcaslicer") or rows.get("bambustudio") or next(iter(rows.values()), None)
            if chosen is None:
                raise ValueError("No slicer is installed or configured: set its path in the library's settings.")
            file = found.project(ident)
            slicers.launch(slicers.command_for(chosen["path"], [str(file)]))
            return {"ok": True, "slicer": chosen["name"], "file": str(file)}
        raise HTTPException(404, "Unknown action.")

    @app.get("/api/print/beds/{ident}/file/{kind}")
    def bed_file(request: Request, ident: str, kind: str):
        found = of(request)
        row = found._bed(ident)
        path = Path(row["gcode"]) if kind == "gcode" and row.get("gcode") else found.project(ident) if kind == "project" else None
        if path is None or not path.is_file():
            raise HTTPException(404, "It has not been sliced yet.")
        from .bench import _slug

        return FileResponse(path, filename=_slug(found.title(row)) + path.suffix)

    @app.post("/api/print/beds/{ident}/result/form")
    async def result(request: Request, ident: str):
        form = await request.form()
        body, photo = json.loads(str(form.get("result") or "{}")), form.get("photo")
        data = await photo.read() if photo is not None and hasattr(photo, "read") else None
        return await run_in_threadpool(lambda: of(request).result(ident, photo=data or None, **{k: v for k, v in body.items() if k in ("result", "faults", "pieces", "note")}))

    @app.post("/api/print/take-off")
    def take_off(request: Request, body: dict):
        return of(request).take_off(body["pieces"])

    @app.post("/api/print/undo")
    def undo(request: Request):
        return of(request).undo()

    # ---------------------------------------------------------------- printers, spools and preferences
    @app.get("/api/print/printers/known")
    def known(request: Request):
        return {"ok": True, "printers": of(request).known_printers()}

    @app.post("/api/print/printers")
    def save_printer(request: Request, body: dict):
        saved = of(request).save_printer(body)
        return {"ok": True, "id": saved["id"], "name": saved["name"]}

    @app.delete("/api/print/printers/{ident}")
    def remove_printer(request: Request, ident: str):
        return of(request).remove_printer(ident)

    @app.get("/api/print/printers/{ident}/camera")
    def camera(request: Request, ident: str):
        data = of(request).camera(ident)
        if not data:
            raise HTTPException(404, "This printer has no camera.")
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/print/printers/{ident}/ask")
    def ask(request: Request, ident: str):
        """Try the connection now."""
        found = of(request)
        printer = found.printer(ident)
        state = found.link(printer).status()
        found.poll(force=True)
        return {"ok": state.state != "away", "state": state.json()}

    @app.get("/api/print/presets/{kind}")
    def presets(request: Request, kind: str):
        found = of(request).presets()
        mine = found.users(kind)
        return {"ok": True, "mine": mine, "makers": sorted({n for (k, n) in found.index() if k == kind} - set(mine))[:4000]}

    @app.post("/api/print/spools")
    def save_spool(request: Request, body: dict):
        found = of(request)
        spool = found.stock.save(body)
        found.touch(replan=True)
        return {"ok": True, "spool": spool}

    @app.delete("/api/print/spools/{ident}")
    def remove_spool(request: Request, ident: str):
        found = of(request)
        out = found.stock.remove(ident)
        found.touch(replan=True)
        return out

    @app.post("/api/print/buy")
    def buy(request: Request, body: dict | None = None):
        found = of(request)
        lines = (body or {}).get("lines") or found.filament_plan()["buy"]
        if not lines:
            raise ValueError("Nothing is missing.")
        return found.stock.buy(lines)

    @app.put("/api/print/preferences")
    def preferences(request: Request, body: dict):
        return {"ok": True, **of(request).set_preferences(body)}

    @app.get("/api/print/history")
    def history(request: Request, q: str = "", limit: int = 100, days: int = 30):
        found = of(request)
        return {"ok": True, "prints": found.history(limit, q), "totals": found.totals(days)}

    @app.get("/api/print/live/{ident}")
    def live(ident: str):
        path = data_dir / "live" / f"{Path(ident).name}.jpg"
        if not path.is_file():
            raise HTTPException(404, "There is no picture of that bed now.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/print/pictures/{name}")
    def picture(name: str):
        path = data_dir / "pictures" / Path(name).name
        if not path.is_file():
            raise HTTPException(404, "That picture is gone.")
        return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})

    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})

    return app
