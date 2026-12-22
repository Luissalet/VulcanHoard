"""The library of solutions: what each recipe is called, what can be changed in it and which two or three things it asks."""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any, Callable

CATEGORIES = [("mounts", "Soportes", "Mounts"), ("hooks", "Ganchos", "Hooks"), ("lids", "Tapas", "Lids"), ("boxes", "Cajas", "Boxes"),
              ("hinges", "Bisagras y clips", "Hinges and clips"), ("fasteners", "Uniones", "Fasteners"), ("organizers", "Organizadores", "Organisers"),
              ("adapters", "Adaptadores", "Adapters"), ("feet", "Patas", "Feet"), ("cables", "Cables", "Cables"), ("house", "Para casa", "Around the house"), ("machine", "Mecánica", "Mechanical"),
              ("outline", "Por contorno", "From an outline")]
MODULES = ("mounts", "hooks", "lids", "boxes", "hinges", "fasteners", "organizers", "adapters", "feet", "cables", "house", "machine", "outline")


@dataclass
class Param:
    """One thing that can be changed. ``default`` may be a function of the values before it: it follows them until the person sets it."""
    name: str
    kind: str                              # mm, count, choice, bool, deg, number, kg, data
    default: Any
    low: float = 0.0
    high: float = 1000.0
    step: float = 0.5
    es: str = ""
    en: str = ""
    words: str = ""                        # how people call it, for reading a sentence
    options: tuple = ()                    # choice: (value, es, en, words)
    when: tuple = ()                       # (param, (values that show it))
    detail: bool = False                   # not among the first things shown

    def public(self) -> dict:
        out = {"name": self.name, "kind": self.kind, "es": self.es, "en": self.en, "detail": self.detail, "auto": callable(self.default)}
        if self.kind in ("mm", "count", "deg", "number", "kg"):
            out.update(low=self.low, high=self.high, step=self.step)
        if self.options:
            out["options"] = [{"value": o[0], "es": o[1], "en": o[2]} for o in self.options]
        if self.when:
            out["when"] = {"param": self.when[0], "values": list(self.when[1])}
        return out


def mm(name, default, low, high, es, en, words="", step=0.5, **kw):
    return Param(name, "mm", default, low, high, step, es, en, words, **kw)


def count(name, default, low, high, es, en, words="", **kw):
    return Param(name, "count", default, low, high, 1, es, en, words, **kw)


def choice(name, default, options, es, en, **kw):
    return Param(name, "choice", default, es=es, en=en, options=tuple(options), **kw)


def yes(name, default, es, en, words="", **kw):
    return Param(name, "bool", default, es=es, en=en, words=words, **kw)


def deg(name, default, low, high, es, en, words="", **kw):
    return Param(name, "deg", default, low, high, 1, es, en, words, **kw)


def number(name, default, low, high, es, en, words="", step=0.1, **kw):
    return Param(name, "number", default, low, high, step, es, en, words, **kw)


def kg(default, high=60, es="Peso que aguanta", en="Load it holds", **kw):
    return Param("load", "kg", default, 0.1, high, 0.5, es, en, "peso pese carga aguante soporte kilos weight load hold", **kw)


def screw_size(default=4.0, **kw):
    return choice("screw", default, [(3.0, "3 mm", "3 mm", "tornillo de 3"), (3.5, "3,5 mm", "3.5 mm", "tornillo de 3,5"), (4.0, "4 mm", "4 mm", "tornillo de 4"),
                                     (5.0, "5 mm", "5 mm", "tornillo de 5"), (6.0, "6 mm", "6 mm", "tornillo de 6")], "Tornillo", "Screw", detail=True, **kw)


def metric(name="size", default=3.0, es="Métrica", en="Thread", **kw):
    return choice(name, default, [(v, f"M{v:g}".replace(".", ","), f"M{v:g}", f"m{v:g}") for v in (2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0)], es, en, **kw)


def fixing(default="screws", hidden=True, **kw):
    options = [("screws", "Tornillos", "Screws", "tornillo tornillos atornillado atornillar taladro taladrar taco screw screws drill"),
               ("adhesive", "Adhesivo", "Adhesive", "adhesivo adhesiva pegar pegado pegada cinta doble cara sin taladrar sin tornillos sin agujeros adhesive tape glue stick no drill")]
    if hidden:
        options.append(("hidden", "Colgado, sin ver el tornillo", "Hung, screw hidden", "colgado oculto ocultos escondido escondidos sin que se vea sin que se vean no se vea no se vean sin ver hidden keyhole"))
    return choice("fix", default, options, "Fijación", "Fixing", **kw)


@dataclass
class Question:
    """What is asked when the sentence did not say it. ``params``: the values one answer gives, in the order people say them."""
    id: str
    es: str
    en: str
    params: tuple


@dataclass
class Recipe:
    id: str
    category: str
    es: str
    en: str
    words: str                             # how it is asked for: phrases separated by commas
    params: list
    build: Callable
    ask: list = field(default_factory=list)
    order: tuple = ()                      # which params take the numbers that came with no name
    stronger: tuple = ()                   # what a workshop would touch when it is weak: param names, the best first
    material: str = ""                     # the material it asks for when the person did not choose
    sample: dict = field(default_factory=dict)   # the values of its picture

    def param(self, name) -> Param | None:
        return next((p for p in self.params if p.name == name), None)

    def public(self) -> dict:
        return {"id": self.id, "category": self.category, "es": self.es, "en": self.en, "params": [p.public() for p in self.params],
                "ask": [{"id": q.id, "es": q.es, "en": q.en, "params": list(q.params)} for q in self.ask], "material": self.material}


RECIPES: dict[str, Recipe] = {}


def recipe(id, category, es, en, words, params, ask=(), order=(), stronger=(), material="", sample=None):
    def keep(build):
        RECIPES[id] = Recipe(id, category, es, en, words, list(params), build, [Question(*q) for q in ask], tuple(order), tuple(stronger), material, sample or {})
        return build
    return keep


def load() -> dict[str, Recipe]:
    if not RECIPES:
        for name in MODULES:
            importlib.import_module(f"{__package__}.recipes.{name}")
        rank = {c[0]: i for i, c in enumerate(CATEGORIES)}
        for key, value in sorted(RECIPES.items(), key=lambda kv: rank[kv[1].category]):
            RECIPES.pop(key)
            RECIPES[key] = value
    return RECIPES


def get(ident: str) -> Recipe:
    found = load().get(ident)
    if found is None:
        raise LookupError(f"Unknown recipe {ident!r}")
    return found


class Values(dict):
    """The values of a recipe, read as attributes."""
    __getattr__ = dict.__getitem__


def coerce(param: Param, value):
    """A value as the recipe uses it, or a ValueError that says the limits."""
    if param.kind == "bool":
        return value if isinstance(value, bool) else str(value).strip().lower() in ("1", "true", "si", "sí", "yes", "on")
    if param.kind == "choice":
        for option in param.options:
            if option[0] == value or str(option[0]) == str(value):
                return option[0]
            try:
                if isinstance(option[0], float) and abs(float(str(value).lower().lstrip("m").replace(",", ".")) - option[0]) < 1e-6:
                    return option[0]
            except ValueError:
                pass
        raise ValueError(f"{param.name}: one of {', '.join(str(o[0]) for o in param.options)}")
    if param.kind == "data":
        return value
    try:
        number_ = float(str(value).replace(",", "."))
    except ValueError as exc:
        raise ValueError(f"{param.name}: a number is needed") from exc
    if number_ != number_ or abs(number_) == float("inf"):
        raise ValueError(f"{param.name}: a number is needed")
    return int(round(number_)) if param.kind == "count" else round(number_, 3)


def resolve(found: Recipe, given: dict) -> Values:
    """Every value of the recipe: the ones given, and the defaults that follow them. Raises PieceError when one is out of its limits."""
    from .kit import PieceError

    values = Values()
    unknown = set(given) - {p.name for p in found.params}
    if unknown:
        raise ValueError(f"{found.id} has no {', '.join(sorted(unknown))}. It has: {', '.join(p.name for p in found.params)}.")
    for param in found.params:
        own = param.name in given and given[param.name] is not None
        value = given[param.name] if own else param.default(values) if callable(param.default) else param.default
        value = coerce(param, value)
        if param.kind in ("mm", "count", "deg", "number", "kg"):
            if not own:
                value = min(max(value, param.low), param.high)
                value = int(value) if param.kind == "count" else round(value, 2)
            elif not param.low <= value <= param.high:
                unit = {"mm": " mm", "deg": "°", "kg": " kg"}.get(param.kind, "")
                raise PieceError(f"{param.es}: entre {param.low:g} y {param.high:g}{unit}".replace(".", ","), f"{param.en}: between {param.low:g} and {param.high:g}{unit}", param.name)
        values[param.name] = value
    return values


def shown(found: Recipe, values: dict) -> list[str]:
    """The params that mean something with these values."""
    return [p.name for p in found.params if not p.when or values.get(p.when[0]) in p.when[1]]
