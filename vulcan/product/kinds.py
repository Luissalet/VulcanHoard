"""What a piece is, from its name and its shape: enough to stand it well, show it in use and say what it is for."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

# id: (Spanish, English, words that give it away, how it is shown in use, how it goes)
KINDS: dict[str, tuple[str, str, str, str, str]] = {
    "headphone_stand": ("soporte para auriculares", "headphone stand", "auricular auriculares cascos headphone headphones headset", "headphones", "tall"),
    "phone_stand": ("soporte para móvil", "phone stand", "movil telefono smartphone phone tablet", "phone", ""),
    "saucer": ("plato para maceta", "plant saucer", "platillo saucer", "", ""),
    "planter": ("maceta", "planter", "maceta macetero tiesto planter flowerpot plantpot suculenta succulent", "planter", ""),
    "vase": ("jarrón", "vase", "jarron florero vase", "decor", ""),
    "candle_holder": ("portavelas", "tealight holder", "portavelas portavela candelabro candelero vela tealight candle candleholder candlestick", "candle", ""),
    "lampshade": ("pantalla de lámpara", "lampshade", "lampara pantalla lampshade lamp tulipa", "lamp", ""),
    "coaster": ("posavasos", "coaster", "posavasos coaster coasters", "coaster", "flat"),
    "wall_hook": ("gancho de pared", "wall hook", "gancho percha colgador perchero hook hooks hanger", "hook", "wall"),
    "cable_clip": ("sujetacables", "cable clip", "cable cables sujetacables pasacables cord", "cable", ""),
    "pen_holder": ("organizador de escritorio", "desk organiser", "lapicero lapices portalapices boligrafos pencil pen pens penholder", "pens", ""),
    "bin": ("bandeja organizadora", "storage bin", "bandeja cajetin gaveta cajonera bin tray organizador organizer organiser separador divider", "fill", ""),
    "box": ("caja con tapa", "box with lid", "caja cofre estuche joyero box case chest container", "fill", ""),
    "keychain": ("llavero", "keychain", "llavero keychain keyring", "desk", ""),
    "bookend": ("sujetalibros", "bookend", "sujetalibros bookend bookends", "decor", "tall"),
    "gear": ("engranaje", "gear", "engranaje engranajes pinon gear gears sprocket", "bench", "flat"),
    "bracket": ("soporte", "bracket", "soporte escuadra abrazadera bracket mount holder clamp", "bench", ""),
    "adapter": ("adaptador", "adapter", "adaptador acople reductor adapter coupler", "bench", ""),
    "tool_holder": ("portaherramientas", "tool holder", "herramienta herramientas destornillador alicates tool tools screwdriver", "bench", ""),
    "cutter": ("cortador de galletas", "cookie cutter", "cortador galletas cutter cookie", "desk", "flat"),
    "game_piece": ("pieza de juego", "game piece", "dado dados ficha peon tablero dice token meeple pawn", "desk", ""),
    "terrain": ("escenario en miniatura", "miniature scenery", "terreno escenografia ruina ruinas diorama terrain scenery ruins", "decor", ""),
    "figure": ("figura", "figurine", "figura busto estatua escultura estatuilla buho lechuza zorro lobo dragon gato perro oso figurine statue bust sculpture owl fox wolf cat dog bear", "decor", ""),
    "wall_art": ("silueta de pared", "wall silhouette", "silueta contorno cuadro mural silhouette outline wallart", "wallart", "wall"),
    "sign": ("cartel", "sign", "cartel letrero placa rotulo sign plaque", "desk", ""),
    "piece": ("pieza", "piece", "", "desk", ""),
}
LID = {"tapa", "lid", "cover", "top"}
UNDER = {"plato", "platillo", "saucer", "bandeja", "base"}


def words(*texts: str) -> list[str]:
    """Plain lower-case words, without accents and with camelCase and numbers apart."""
    out: list[str] = []
    for text in texts:
        text = re.sub(r"(?<=[a-záéíóúñ])(?=[A-Z])", " ", text or "")
        plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
        out += re.findall(r"[a-z]+|\d+", plain)
    return out


def singular(word: str) -> str:
    return word[:-2] if word.endswith("es") and len(word) > 5 else word[:-1] if word.endswith("s") and len(word) > 4 else word


def guess(name: str, folder: str = "", parts: Iterable[str] = (), tags: Iterable[str] = ()) -> str:
    """The kind of a piece: its own name counts first, then its folder, its files and its tags."""
    best = ("piece", 0.0)
    given = [(words(name), 3.0), (words(folder), 1.4), (words(*parts), 1.0), (words(*tags), 1.2)]
    for kind, (_, _, known, _, _) in KINDS.items():
        known_ = {singular(w) for w in known.split()} | set(known.split())
        score = 0.0
        for found, weight in given:
            hits = [i for i, w in enumerate(found) if w in known_ or singular(w) in known_]
            if hits:
                score += weight * (1 + 0.15 * (len(hits) - 1)) * (0.8 if kind in ("bracket", "bin", "figure") else 1.0) * (1.0 - 0.04 * min(hits[0], 5))
        if score > best[1]:
            best = (kind, score)
    return best[0]


def by_shape(kind: str, size: Any, hollows: list[dict[str, float]]) -> str:
    """A better word than «piece» when the name says nothing, and pens rather than bolts in several deep hollows."""
    x, y, z = (float(v) for v in size)
    deep = [h for h in hollows if h["top"] - h["floor"] > max(28.0, h["r"] * 1.8)]
    if kind in ("piece", "bin") and len(deep) >= 3:
        return "pen_holder"
    if kind == "piece" and hollows and hollows[0]["r"] * 2 > 0.45 * min(x, y):
        return "bin"
    return kind


def label(kind: str) -> dict[str, str]:
    es, en = KINDS.get(kind, KINDS["piece"])[:2]
    return {"id": kind, "es": es, "en": en}


def scene(kind: str) -> str:
    return KINDS.get(kind, KINDS["piece"])[3]


def stance(kind: str) -> str:
    return KINDS.get(kind, KINDS["piece"])[4]
