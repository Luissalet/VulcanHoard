"""Agent tools for the variants of a piece: read, relate, compare, receive from another app and send to one."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import variants
from .hoard_link.agentkit import Tool, ann


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PieceArgs(Args):
    id: int | None = Field(None, ge=1, description="Any model of the piece.")
    uri: str | None = Field(None, max_length=500, description="Or its address, hoard://vulcan/model/<id>.")


class LinkArgs(Args):
    id: int = Field(ge=1, description="The model that is the variant.")
    variant_of: int | None = Field(None, ge=1, description="The model it comes from. Omit it to take the model out of its piece.")
    kind: Literal["", "geometry", "colour"] = Field("", description="What changed. Empty works it out from the meshes.")
    label: str = Field("", max_length=120, description="Short name of the variant, such as 'walnut' or '2 mm wall'.")


class CompareVariantsArgs(Args):
    a: int = Field(ge=1)
    b: int = Field(ge=1)
    surface: bool = Field(False, description="Also measure the distance between both surfaces as they are placed.")
    tolerance_mm: float = Field(0.1, gt=0, le=1000, allow_inf_nan=False)


class RequestArgs(BaseModel):
    request_id: str = Field(min_length=1, max_length=300)


class ProjectsArgs(Args):
    query: str = Field("", max_length=200)


def run_piece(services, args: PieceArgs):
    identity = args.id or variants.model_id_of(args.uri)
    if not identity:
        raise ValueError("Give id or a hoard://vulcan/model/<id> address.")
    return variants.piece(services, identity)


def run_link(services, args: LinkArgs):
    if args.variant_of is None:
        return variants.unlink(services, args.id)
    return variants.link(services, args.id, args.variant_of, args.kind, args.label)


def run_compare(services, args: CompareVariantsArgs):
    return variants.compare(services, args.a, args.b, args.surface, args.tolerance_mm)


VARIANT_TOOLS = [
    Tool("piece_get", "One piece with its geometric and colour variants. Keywords: variantes, ficha de la pieza.\n"
         "Every model made from the same original, with size, volume, triangles, whether it is closed, colours, where it came from, "
         "the change against the base and what has been made with it in other apps (studies, plans, colour projects).\n"
         "Sinónimos: versiones de esta pieza, variantes de color, variantes de forma, qué estudios tiene.",
         PieceArgs, ann(True), run_piece),
    Tool("piece_link", "Relate two library models as variants of one piece, or separate one (write). Keywords: relacionar variantes.\n"
         "With variant_of the model joins that piece. Without it the model leaves the piece it was in. Files and notes do not change.\n"
         "Sinónimos: es una variante de, agrupar versiones, separar una variante, misma pieza.",
         LinkArgs, ann(False, False, True), run_link),
    Tool("piece_compare", "Compare two variants: measures, differences and colours. Keywords: comparar variantes.\n"
         "Returns each size, volume, area and triangle count with the difference in value and percent, and the colours they share or not. "
         "surface=true adds the measured distance between both surfaces.\n"
         "Sinónimos: qué cambia entre estas dos, lado a lado, diferencia de medidas, diferencia de color.",
         CompareVariantsArgs, ann(True), run_compare, timeout_s=120),
    Tool("variant_send", "Send one exact variant to another app and keep its answer (write). Keywords: enviar variante.\n"
         "remodel opens it as an editable sculpting project, colour as a colouring project with its separate bodies as regions, thermal "
         "as a thermal study, batch as a workshop plan and enclosure attaches it to a sensor record. Repeating a request returns the same result.\n"
         "Sinónimos: colorear esta pieza, estudio térmico, planificar la fabricación, carcasa del sensor, remodelar.",
         variants.SendArgs, ann(False, False, True, open_world=True), variants.send, timeout_s=180),
    Tool("variant_projects", "Shared projects that can keep the files of a delivery. Keywords: proyecto compartido.\n"
         "Sinónimos: a qué proyecto envío, proyectos activos.", ProjectsArgs, ann(True), lambda services, args: variants.projects(args.query)),
    Tool("catalogue_variant", "Receive a geometry from another app as a library variant (write). Keywords: catalogar variante.\n"
         "Downloads the exact revision, checks its size and digest, converts it to millimetres, measures it and relates it to the variant it "
         "comes from. The same request returns the same result.\n"
         "Sinónimos: recibir una variante, catalogar un 3MF coloreado, añadir la pieza remodelada.",
         variants.VariantDelivery, ann(False, False, True), variants.receive, timeout_s=180),
    Tool("family_delivery_get", "Recover the result of a received delivery by its request ID. Keywords: entrega recibida.\n"
         "Sinónimos: recibo, qué pasó con la entrega.", RequestArgs, ann(True), lambda services, args: variants.delivery_get(services, args.request_id)),
]
