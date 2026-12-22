"""Agent tools to get pieces ready for sale: the check of a file, and the queue that makes photos, video and print files."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ..hoard_link.agentkit import Empty, Tool, ann
from ..services import Services


class LookArgs(BaseModel):
    style: str = Field("studio", pattern="^(studio|oak|walnut|stone|night)$", description="What the pieces stand on: studio paper, light table, walnut, stone or a dark set.")
    colors: list[str] = Field(default_factory=list, max_length=12, description="Filament of each part: names of product_looks or #rrggbb. One colour paints everything.")
    palette: list[str] = Field(default_factory=list, max_length=6, description="Filaments of the photo that shows other colours.")
    finish: str = Field("matte", pattern="^(matte|satin|silk)$")
    backdrop: str = Field("", max_length=12, description="Colour of the studio paper; empty = one that sets the piece off.")


class PrepareArgs(BaseModel):
    folder: str = Field("", max_length=2000, description="Absolute folder: each file in it is a product, and each folder inside is one product with its parts.")
    paths: list[str] = Field(default_factory=list, max_length=200, description="Absolute mesh files, each a product.")
    names: list[str] = Field(default_factory=list, max_length=200, description="What each of paths is called, when its file name does not say it.")
    ids: list[int] = Field(default_factory=list, max_length=200, description="Library models, each a product.")
    group: str = Field("auto", pattern="^(auto|files|folders)$", description="files = every file is its own product; folders = the folder itself is one product too.")
    look: LookArgs = Field(default_factory=LookArgs)
    photos: list[str] | None = Field(None, max_length=10, description="Any of hero, side, back, detail, use, scale, colors, measures, parts. Omit for all that say something; [] for none.")
    video_seconds: int = Field(5, ge=0, le=20, description="Length of the turning video; 0 = none.")
    material: str = Field("PLA", max_length=12)
    layer_mm: float = Field(0.2, ge=0.04, le=0.6)
    infill_pct: int = Field(15, ge=0, le=100)
    walls: int = Field(3, ge=1, le=12)
    nozzle_mm: float = Field(0.4, ge=0.1, le=1.2)
    kind: str = Field("", max_length=30, description="What the pieces are (a kind of product_looks) when their names do not say it.")
    device: str = Field("cpu", pattern="^(cpu|gpu)$", description="Render on the processor, or on the graphics card when nothing else needs it.")
    samples: int = Field(64, ge=8, le=512)
    size: list[int] | None = Field(None, min_length=2, max_length=2, description="Width and height of the photos in pixels. Default 1600 x 1200.")
    threads: int = Field(0, ge=0, le=256, description="Processor threads for the renders; 0 = all.")
    slice: bool = Field(True, description="Grams and hours from the slicer, when there is one; false = from the mesh, at once.")
    title: str = Field("", max_length=160)


class ScanArgs(BaseModel):
    folder: str = Field(..., min_length=1, max_length=2000, description="Absolute folder.")
    group: str = Field("auto", pattern="^(auto|files|folders)$", description="As in product_prepare.")


class JobArgs(BaseModel):
    id: str = Field(..., max_length=40, description="Job id of product_prepare.")


class CheckArgs(BaseModel):
    id: int | None = Field(None, ge=1, description="Library model id.")
    path: str = Field("", max_length=2000, description="Or an absolute STL, 3MF, OBJ or GLB file.")
    nozzle_mm: float = Field(0.4, ge=0.1, le=1.2)
    bed_mm: list[float] | None = Field(None, min_length=3, max_length=3, description="Width, depth and height of the printer. Default 256 x 256 x 256.")


def options_of(args: PrepareArgs) -> dict[str, Any]:
    if args.size and not all(120 <= n <= 4096 for n in args.size):
        raise ValueError("size: from 120 to 4096 pixels")
    out = args.model_dump(exclude={"folder", "paths", "names", "ids", "group", "title"}, exclude_none=True)
    out["look"] = {k: v for k, v in out["look"].items() if v not in ("", [])}
    return out


def run_prepare(services: Services, args: PrepareArgs) -> dict:
    items = services.products.items(args.folder, args.paths, args.ids, args.group, args.names)
    return {"ok": True, "job": services.products.start(items, options_of(args), args.title)}


def run_scan(services: Services, args: ScanArgs) -> dict:
    return {"ok": True, "folder": args.folder, "products": services.products.items(args.folder, group=args.group)}


def run_job(services: Services, args: JobArgs) -> dict:
    return {"ok": True, "job": services.products.view(args.id)}


def run_jobs(services: Services, _: Empty) -> dict:
    return {"ok": True, "jobs": services.products.list()}


def run_cancel(services: Services, args: JobArgs) -> dict:
    return {"ok": True, "job": services.products.cancel(args.id)}


def run_resume(services: Services, args: JobArgs) -> dict:
    return {"ok": True, "job": services.products.resume(args.id)}


def run_looks(services: Services, _: Empty) -> dict:
    from .studio import looks

    return {"ok": True, **looks()}


def run_check(services: Services, args: CheckArgs) -> dict:
    from . import check, shape

    item = services.products.items(files=[args.path] if args.path else (), ids=[args.id] if args.id and not args.path else ())[0]
    part = shape.load(item["files"][0])
    return {"ok": True, "name": item["name"], "path": item["files"][0], **check.check(part, args.nozzle_mm, tuple(args.bed_mm or (256, 256, 256)))}


PRODUCT_TOOLS: list[Tool] = [
    Tool("product_prepare", "Photos, video, print check and files of a piece or a folder, to sell it (write, minutes). Keywords: vender.\nQueues one product per file or per folder with parts and returns a job at once: each product gets rendered product photos (cover, in use, close-ups, next to something of a known size, other colours, measures, parts), a turning video, a printability check, grams and hours, and a 3MF laid out to print. The same look for all of them. Nothing is published.\nSinónimos: preparar para vender, fotos de producto, fotos para la tienda, vídeo girando, preparar una carpeta de piezas, ficha de venta, sacar fotos realistas del modelo.", PrepareArgs, ann(False, False, False), run_prepare),
    Tool("product_scan", "The products a folder would give, before preparing them. Keywords: qué hay en la carpeta.\nName and files of each one, with the same grouping as product_prepare.\nSinónimos: ver las piezas de la carpeta, cuántas piezas hay.", ScanArgs, ann(True), run_scan),
    Tool("product_job", "How a job of product_prepare goes, with what each finished product has. Keywords: cómo va.\nState, products done and left, time left, and for the finished ones the photos, the video, sizes, grams, hours, findings and files.\nSinónimos: estado de las fotos, progreso, resultados de la preparación.", JobArgs, ann(True), run_job, capped=False),
    Tool("product_jobs", "The latest jobs of product_prepare. Keywords: trabajos de fotos.\nTheir state and how many products are done.\nSinónimos: lista de preparaciones, trabajos en marcha.", Empty, ann(True), run_jobs),
    Tool("product_cancel", "Stop a job of product_prepare; what is finished stays. Keywords: parar.\nSinónimos: cancelar las fotos, detener la preparación.", JobArgs, ann(False, False, True), run_cancel),
    Tool("product_resume", "Go on with a job of product_prepare that stopped or had failures. Keywords: reanudar.\nOnly what is missing is done again.\nSinónimos: seguir, reintentar las que fallaron.", JobArgs, ann(False, False, True), run_resume),
    Tool("product_check", "Whether a file prints well and how to lay it on the bed. Keywords: se imprime.\nWalls thinner than the nozzle, overhangs and supports, the best side to lay it on and what that saves, grip on the bed, open mesh, loose bodies and whether it fits the printer; verdict ready, care or no, with findings in Spanish and English.\nSinónimos: comprobar impresión, imprimible, voladizos, orientación, paredes finas, necesita soportes.", CheckArgs, ann(True), run_check),
    Tool("product_looks", "The sets, filaments, photos and kinds product_prepare takes. Keywords: estilos de foto.\nSinónimos: fondos, colores de filamento, tipos de foto.", Empty, ann(True), run_looks),
]
