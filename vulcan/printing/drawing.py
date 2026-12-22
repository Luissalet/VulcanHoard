"""A bed drawn from above, for whoever cannot open the page: an agent, a preview in another app, a label on the table."""

from __future__ import annotations

import base64
import io
from typing import Any

from PIL import Image, ImageChops, ImageDraw

from .plastics import apart

EDGE, PLATE, LINES = "#8b9096", "#2b2e33", "#3a3e44"


def bed(printer: dict[str, Any], pieces: list[dict[str, Any]], side: int = 720, clashes: list[str] | None = None, tower: Any = None) -> bytes:
    """PNG of a bed. ``pieces``: ``{id, x, y, turn, box: [w, d], picture, colour}``."""
    wide, deep = printer["bed"][0], printer["bed"][1]
    scale = (side - 24) / max(wide, deep)
    size = (round(wide * scale) + 24, round(deep * scale) + 24)
    image = Image.new("RGB", size, "#1c1e21")
    draw = ImageDraw.Draw(image)
    left, bottom = 12, size[1] - 12
    draw.rectangle((left, 12, left + wide * scale, bottom), fill=PLATE, outline=EDGE)
    for step in range(20, int(max(wide, deep)), 20):
        if step < wide:
            draw.line((left + step * scale, 12, left + step * scale, bottom), fill=LINES)
        if step < deep:
            draw.line((left, bottom - step * scale, left + wide * scale, bottom - step * scale), fill=LINES)
    if tower:
        x, y, w, d = tower
        draw.rectangle((left + x * scale, bottom - (y + d) * scale, left + (x + w) * scale, bottom - y * scale), outline="#6f747b")
    for p in pieces:
        part = tinted(p["picture"], p.get("colour"))
        if part is None:
            continue
        w, d = p["size"][0] * scale, p["size"][1] * scale
        part = part.resize((max(1, round(w)), max(1, round(d))), Image.LANCZOS)
        if p["turn"] % 360:
            part = part.rotate(p["turn"], expand=True, resample=Image.BICUBIC)
            part = part.crop(part.getbbox() or (0, 0, 1, 1))
        spot = (round(left + p["x"] * scale), round(bottom - p["y"] * scale - part.height))
        image.paste(part, spot, part)
        if p["id"] in (clashes or []):
            draw.rectangle((spot[0], spot[1], spot[0] + part.width, spot[1] + part.height), outline="#e5574a", width=2)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def tinted(picture: str, colour: str | None) -> Image.Image | None:
    """The picture of a piece from above in the colour of its filament."""
    if not picture:
        return None
    part = Image.open(io.BytesIO(base64.b64decode(picture.split(",", 1)[1]))).convert("RGBA")
    if colour:
        dark = apart(colour, "#000000") < 0.35
        tone = Image.new("RGB", part.size, colour if not dark else "#4d5055")
        shade = part.convert("L").point(lambda v: min(255, int(v * 1.25)))
        flat = ImageChops.multiply(Image.merge("RGB", (shade,) * 3), tone)
        flat.putalpha(part.getchannel("A"))
        part = flat
    return part
