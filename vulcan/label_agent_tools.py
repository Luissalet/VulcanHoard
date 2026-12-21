"""Agent tools for printed labels, what a model was made for and printing it again. Registered in agent_tools.TOOLS."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .hoard_link.agentkit import Tool, ann


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Label(Args):
    code: str = Field("", max_length=60, description="Short code, also written on the label. It is what a very small label carries.")
    link: str = Field("", max_length=200, description="Address the code opens; in capitals it needs a smaller symbol.")
    title: str = Field("", max_length=120, description="Name in large letters.")
    lines: list[str] = Field(default_factory=list, max_length=3, description="A second line, such as the place.")
    ref: str = Field("", max_length=300, description="hoard:// address of the thing.")


class LabelArgs(Args):
    labels: list[Label] = Field(..., min_length=1, max_length=300)
    style: Literal["relief", "inlay", "engraved"] = Field("relief", description="relief: raised code, one filament change by height. engraved: sunken code over a floor of its colour, also one change. "
                                                          "inlay: both colours flush, printed face down, needs several filaments at once.")
    mount: Literal["none", "hole", "tape"] = Field("none", description="hole for a screw or a tie; tape leaves a recess behind for adhesive.")
    width_mm: float | None = Field(None, ge=8, le=300, description="Empty: what the content needs.")
    height_mm: float | None = Field(None, ge=8, le=300, description="Empty: what the content needs.")
    thickness_mm: float | None = Field(None, ge=0.8, le=10, description="Plate thickness (1.6, or 2 with a recess).")
    raise_mm: float = Field(0.6, ge=0.4, le=3, description="How much the code stands out or sinks.")
    module_mm: float = Field(0.8, ge=0.8, le=4, description="Smallest square of the code. 0.8 is what a 0.4 mm nozzle can lay.")
    symbol: Literal["auto", "qr", "datamatrix", "short"] = Field("auto", description="auto: QR with the link, or only the code in a Data Matrix when it does not fit.")
    text: bool = Field(True, description="Write the name, the line and the code beside the symbol.")
    hole_mm: float = Field(4, ge=2, le=12)
    tape_width_mm: float = Field(12, ge=6, le=50, description="Width of the adhesive strip.")
    colour_base: str = Field("#ffffff", pattern="^#[0-9a-fA-F]{6}$", description="Filament of the plate.")
    colour_code: str = Field("#111111", pattern="^#[0-9a-fA-F]{6}$", description="Filament of the code; darker than the plate reads best.")
    copies: int = Field(1, ge=1, le=50)
    bed_x_mm: float = Field(256, ge=60, le=1000)
    bed_y_mm: float = Field(256, ge=60, le=1000)
    name: str = Field("", max_length=80, description="Name of the plate in the library.")


class MakeArgs(LabelArgs):
    slicer: Literal["prusaslicer", "bambustudio", "orcaslicer", "cura"] | None = Field(None, description="Slicer the 3MF is written for; the default one when empty.")


class ForLinkArgs(Args):
    id: int = Field(..., ge=1, description="Model id.")
    ref: str = Field(..., max_length=300, description="Thing of the home: hoard://homehoard/item/<id>.")
    name: str = Field("", max_length=160, description="Name of that thing.")
    label: str = Field("", max_length=120, description="What part of it the model is.")
    remove: bool = Field(False, description="Take the link away.")
    tell: bool = Field(True, description="Also tell HomeHoard.")


class ForListArgs(Args):
    ref: str = Field("", max_length=300, description="Thing of the home: hoard://homehoard/item/<id>.")
    models: list[int] = Field(default_factory=list, max_length=100, description="Also these models, linked or not.")
    thumbs: bool = Field(False, description="Include a small picture of each as a data address.")


class HomeSearchArgs(Args):
    query: str = Field(..., min_length=1, max_length=200)


class RecipeArgs(Args):
    id: int = Field(..., ge=1, description="Model id.")
    set: dict[str, Any] | None = Field(None, description="Settings to change; null clears one: slicer, material, colour, printer, nozzle_mm, layer_mm, walls, infill_pct, top_layers, bottom_layers, "
                                       "supports, brim, nozzle_c, bed_c, orientation, note, project_path (the .3mf project the slicer saved).")
    from_file: str | None = Field(None, max_length=1000, description="Read them from a project (.3mf) or a G-code saved by the slicer; absolute path.")


class AgainArgs(Args):
    id: int = Field(..., ge=1, description="Model id.")
    copies: int = Field(1, ge=1, le=100)
    slicer: Literal["prusaslicer", "bambustudio", "orcaslicer", "cura"] | None = Field(None, description="Empty: the one of the last time.")
    for_ref: str | None = Field(None, max_length=300, description="What it is printed for.")
    dry_run: bool = Field(False, description="Prepare the file and report the command without opening the slicer.")


def _split(args: LabelArgs) -> tuple[list[dict], dict]:
    data = args.model_dump()
    data.pop("slicer", None)
    return data.pop("labels"), data


def run_plan(services, args: LabelArgs) -> dict:
    from . import label3d

    return label3d.preview(*_split(args))


def run_make(services, args: MakeArgs) -> dict:
    from . import label3d

    return label3d.make(services, *_split(args), slicer=args.slicer)


def run_for_link(services, args: ForLinkArgs) -> dict:
    from . import print_recipes

    return print_recipes.link(services, args.id, args.ref, name=args.name, label=args.label, remove=args.remove, tell=args.tell)


def run_for_list(services, args: ForListArgs) -> dict:
    from . import print_recipes

    return print_recipes.made_for(services, args.ref, args.models, args.thumbs)


def run_recipe(services, args: RecipeArgs) -> dict:
    from . import print_recipes

    if args.set is None and not args.from_file:
        return print_recipes.get_recipe(services, args.id)
    return print_recipes.set_recipe(services, args.id, args.set, from_file=args.from_file)


def run_again(services, args: AgainArgs) -> dict:
    from . import print_recipes

    return print_recipes.print_again(services, args.id, copies=args.copies, slicer=args.slicer, for_ref=args.for_ref, dry_run=args.dry_run)


LABEL_TOOLS: list[Tool] = [
    Tool("label3d_plan", "Measure and draw printed labels with a code, without making them. Keywords: vista previa de etiquetas 3D.\n"
         "Returns the size of each label, the symbol it got (QR with the link, or only the code when it is too small), whether a phone camera opens it, and each plate as a drawing.\n"
         "Sinónimos: cómo queda la etiqueta, cabe el QR, medidas de la etiqueta.", LabelArgs, ann(True), run_plan, capped=False),
    Tool("label3d_make", "Make printable labels with QR or Data Matrix, many per plate (write). Keywords: etiqueta 3D.\n"
         "Two-colour labels for a 0.4 mm nozzle: closed bodies, squares of 0.8 mm or more, readable text, a hole or a recess for adhesive. Each plate is saved in the library as a 3MF with its "
         "filament change (or one filament per colour) and as STL. Only when the user asks.\n"
         "Sinónimos: imprimir etiquetas, placa con código QR, etiqueta en relieve, dos colores, identificar cajones.", MakeArgs, ann(False, False, False), run_make, timeout_s=300, capped=False),
    Tool("made_for_link", "Say which thing of the home a model is a part of, or take it back (write). Keywords: repuesto de, pieza para.\n"
         "Links a library model to hoard://homehoard/item/<id>; HomeHoard shows it on that thing, ready to print again.\n"
         "Sinónimos: esta pieza es de la lavadora, vincular a una cosa de casa, repuesto.", ForLinkArgs, ann(False, False, True, open_world=True), run_for_link),
    Tool("made_for_list", "Models made for a thing of the home, with print settings and last print. Keywords: piezas de este aparato.\n"
         "Sinónimos: qué repuestos tengo, modelos de la lavadora, qué piezas se hicieron para.", ForListArgs, ann(True), run_for_list, capped=False),
    Tool("print_recipe", "Read or save how a model was printed (write with set). Keywords: ajustes de impresión.\n"
         "Material, layer, walls, infill, supports, temperatures. Without set or from_file it only reads, with the prints made so far. from_file takes the settings out of a project or a G-code of PrusaSlicer, Bambu Studio or OrcaSlicer.\n"
         "Sinónimos: con qué ajustes la imprimí, guardar perfil de la pieza, material, relleno, altura de capa.", RecipeArgs, ann(False, False, True), run_recipe),
    Tool("print_again", "Open a model in the slicer with the settings of the last time (only when asked). Keywords: volver a imprimir.\n"
         "Opens the saved project if there is one; otherwise a 3MF whose object carries the layer, walls, infill, supports and brim, with the copies laid out. The user slices and sends it to the "
         "printer. dry_run prepares it without opening anything.\n"
         "Sinónimos: imprimir otra vez, repetir la impresión, otra copia, mandar a imprimir, mismos ajustes.", AgainArgs, ann(False, False, False), run_again, timeout_s=120),
]
