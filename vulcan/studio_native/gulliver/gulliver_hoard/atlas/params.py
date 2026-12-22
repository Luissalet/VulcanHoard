"""How the model of an invented map comes out. The piece of map itself is in the file (``package.py``)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from ..printing import PrintProfile

Theme = Literal["natural", "antique", "winter", "desert", "stone"]


class WorldParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    size_mm: float = Field(180, ge=40, le=1200, description="Longest side of the map itself, without its base.")
    relief_mm: float = Field(0, ge=0, le=80, description="Height of the highest ground above the sea; 0 chooses it from the size and the mountains.")
    detail_mm: float = Field(0.36, ge=0.2, le=2.0, description="Size of a terrain cell.")
    base_mm: float = Field(3.0, ge=1.6, le=20, description="Solid ground under the sea.")

    forests: bool = Field(True, description="Woods as small trees.")
    tree_mm: float = Field(2.1, ge=1.2, le=8, description="Width of a tree.")
    rivers: bool = True
    river_detail: float = Field(0.5, ge=0, le=1, description="0 only the great rivers, 1 every stream that fits.")
    roads: bool = True
    borders: bool = False
    places: Literal["auto", "all", "towns", "cities", "none"] = Field("auto", description="Which settlements stand on the model; auto lets villages in where there is room.")
    names: Literal["raised", "engraved", "none"] = "raised"
    name_size_mm: float = Field(0, ge=0, le=12, description="Height of the capitals of the names; 0 the smallest that prints well.")
    sea_lines: bool = Field(True, description="Lines that follow the coast on the water.")
    compass: bool = True

    base: Literal["plinth", "frame", "none"] = Field("plinth", description="plinth: a stepped base with the title on a slope in front; frame: a border; none: the bare piece.")
    title: str = Field("", max_length=80, description="Empty: the title of the map.")
    subtitle: Optional[str] = Field(None, max_length=120, description="Null: the subtitle of the map or its scale.")
    scale_bar: bool = True

    trail: Literal["cord", "pins", "both", "none"] = Field("cord", description="The way travelled so far: a raised cord, holes with flags to stick in, or both.")
    fog: bool = Field(True, description="Clouds over what the story has not shown yet.")

    color: Literal["color", "mono"] = Field("color", description="color: one part per filament; mono: a single solid.")
    theme: Theme = "natural"
    max_colors: int = Field(5, ge=2, le=16, description="At most this many filaments; parts share the nearest colour.")

    nozzle_mm: float = Field(0.4, ge=0.15, le=1.0)
    layer_mm: float = Field(0.2, ge=0.05, le=0.6)
    tiles: Literal["auto", "one"] = Field("auto", description="auto: cut into pieces that fit the bed; one: a single piece.")
    joint: Literal["keys", "pins", "none"] = Field("keys", description="How pieces hold together: printed keys pressed in from below, holes for filament pins, or nothing.")
    expand: bool = Field(False, description="Hexagons: key pockets on the free sides too, to add more hexagons later.")
    fit_mm: float = Field(0.15, ge=0, le=0.6, description="Clearance of keys, pins and flags, per side.")
    print_profile: Optional[PrintProfile] = None


PARTS = ("land", "water", "woods", "rock", "snow", "sand", "towns", "roofs", "roads", "borders", "names", "numbers", "trail", "fog", "base", "title")
THEMES: dict[str, dict[str, str]] = {
    "natural": {"land": "#C4AE7C", "water": "#2C6A86", "woods": "#4C6B3C", "rock": "#8C8577", "snow": "#F4F2EC", "sand": "#D9C68F", "towns": "#F4F2EC",
                "roofs": "#A8452F", "roads": "#E6D9B4", "borders": "#A8452F", "names": "#F4F2EC", "numbers": "#F4F2EC", "trail": "#A8452F", "fog": "#F4F2EC", "base": "#2B2724", "title": "#F4F2EC"},
    "antique": {"land": "#D8C39A", "water": "#8FA9A3", "woods": "#7D7A4A", "rock": "#A88F66", "snow": "#F3EBDA", "sand": "#E7D5AC", "towns": "#6B3F2A",
                "roofs": "#6B3F2A", "roads": "#8A5A3A", "borders": "#8A2F2A", "names": "#4A2E20", "numbers": "#F4F2EC", "trail": "#8A2F2A", "fog": "#F3EBDA", "base": "#4A2E20", "title": "#D8C39A"},
    "winter": {"land": "#C9CFCB", "water": "#3B5D78", "woods": "#35564C", "rock": "#7F8686", "snow": "#FAFAF8", "sand": "#C9CFCB", "towns": "#3A3532",
               "roofs": "#8C2F2B", "roads": "#8F8B80", "borders": "#8C2F2B", "names": "#FAFAF8", "numbers": "#F4F2EC", "trail": "#8C2F2B", "fog": "#FAFAF8", "base": "#23272B", "title": "#FAFAF8"},
    "desert": {"land": "#D3A368", "water": "#2D7F86", "woods": "#6E7F42", "rock": "#A4613C", "snow": "#F5EDDD", "sand": "#E8C88E", "towns": "#F5EDDD",
               "roofs": "#A4613C", "roads": "#F5EDDD", "borders": "#7A2E22", "names": "#F5EDDD", "numbers": "#F4F2EC", "trail": "#7A2E22", "fog": "#F5EDDD", "base": "#3A2A20", "title": "#E8C88E"},
    "stone": {**{k: "#CFCBC2" for k in PARTS}, "water": "#8E8C86", "base": "#8E8C86", "trail": "#A8452F"},
}


def _rgb(c: str) -> tuple[int, int, int]:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))          # type: ignore[return-value]


# when there are more colours than filaments, whose colour each part takes first
SHARE = {"roofs": ("trail", "base", "rock", "land"), "roads": ("roofs", "trail", "base", "land"), "borders": ("trail", "roofs", "base"), "rock": ("land",), "sand": ("land",),
         "towns": ("names", "snow", "base"), "title": ("names", "towns", "land"), "names": ("towns", "title", "base"),
         "base": ("water", "roofs"), "woods": ("land",), "trail": ("roofs", "base"), "numbers": ("names", "towns", "land")}


def filaments(theme: str, parts: dict[str, float], limit: int) -> dict[str, str]:
    """The colour of every part using at most ``limit`` filaments. ``parts`` holds what each part weighs in the picture (its volume);
    land, water, the journey, the letters and the woods keep theirs longest."""
    colours = {n: THEMES.get(theme, THEMES["natural"])[n] for n in parts}
    keep = {"land": 1e9, "water": 9e8, "trail": 8e8, "names": 7e8, "title": 7e8, "fog": 7e8, "woods": 6e8, "base": 5e8, "roofs": 1e6}
    while len(set(colours.values())) > limit:
        weight: dict[str, float] = {}
        for n, c in colours.items():
            weight[c] = max(weight.get(c, 0.0), keep.get(n, 0.0) + min(9e5, parts[n]))
        gone = min(weight, key=lambda c: weight[c])
        left = [c for c in weight if c != gone]
        for n in [n for n, c in colours.items() if c == gone]:
            friend = next((colours[f] for f in SHARE.get(n, ()) if f in colours and colours[f] != gone), None)
            colours[n] = friend or min(left, key=lambda c: sum((a - b) ** 2 for a, b in zip(_rgb(c), _rgb(gone))))
    return colours
