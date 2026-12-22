"""Slice a bed with the slicer of this computer, without opening a window, and read what it says it will take.

The settings are the person's own presets of OrcaSlicer (or Bambu Studio), by name: each one inherits from another down to
the maker's, so they are resolved here into the full list the command line needs. The changes a piece or a bed asks for go
on top. The program runs with a folder of its own and never sees the person's."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..hoard_link import fam_gcode
from ..hoard_link._process import run_hidden
from . import bedfile
from .plastics import about, flush_mm3, plastic

ENGINES = ("orcaslicer", "bambustudio")
KINDS = ("machine", "process", "filament")
#: our setting -> (preset it lives in, key, how it is written). Those of ``process`` can also be set for one piece.
WORDS = {
    "layer_mm": ("process", "layer_height", "{:g}"), "walls": ("process", "wall_loops", "{:g}"), "infill_pct": ("process", "sparse_infill_density", "{:g}%"),
    "top_layers": ("process", "top_shell_layers", "{:g}"), "bottom_layers": ("process", "bottom_shell_layers", "{:g}"), "supports": ("process", "enable_support", "{:d}"),
    "support_gap_mm": ("process", "support_top_z_distance", "{:g}"), "support_angle": ("process", "support_threshold_angle", "{:g}"), "brim_mm": ("process", "brim_width", "{:g}"),
    "raft_layers": ("process", "raft_layers", "{:g}"),
    "nozzle_c": ("filament", "nozzle_temperature", "{:g}"), "bed_c": ("filament", "hot_plate_temp", "{:g}"), "fan_pct": ("filament", "fan_max_speed", "{:g}"),
    "retract_mm": ("filament", "filament_retraction_length", "{:g}"),
}
WHOLE_BED = ("layer_mm",)                       # a piece may differ, but then the layers of the bed do not match
SPEEDS = ("outer_wall_speed", "inner_wall_speed", "sparse_infill_speed", "internal_solid_infill_speed", "top_surface_speed", "gap_infill_speed", "bridge_speed", "support_speed")
FIRST = ("initial_layer_speed", "initial_layer_infill_speed")


# ---------------------------------------------------------------- presets
def config_dir(engine: str = "orcaslicer") -> Path:
    name = "BambuStudio" if engine == "bambustudio" else "OrcaSlicer"
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / name
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support" / name
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / name


class Presets:
    """The presets on this computer: those of the person first, then the ones of each maker. Only names are indexed; a file
    is read when it is used."""

    def __init__(self, folders: list[Path] | None = None, engine: str = "orcaslicer", executable: str | None = None):
        if folders is None:
            home = config_dir(engine)
            folders = [home / "user", home / "system"]
            if executable:
                root = Path(executable).resolve().parent
                folders += [root / "resources/profiles", root.parent / "resources/profiles"]
        self.folders = [Path(f) for f in folders]
        self.engine, self._index, self._lock = engine, None, threading.Lock()

    def index(self) -> dict[tuple[str, str], Path]:
        with self._lock:
            if self._index is None or time.time() - self._index[0] > 600:
                found: dict[tuple[str, str], Path] = {}
                for folder in self.folders:
                    for base, _, names in os.walk(folder) if folder.is_dir() else ():
                        kind = next((k for k in KINDS if k in Path(base).relative_to(folder).parts), None)
                        for name in names if kind else ():
                            if name.lower().endswith(".json"):
                                found.setdefault((kind, name[:-5]), Path(base) / name)
                self._index = (time.time(), found)
            return self._index[1]

    def path(self, name: str, kind: str) -> Path | None:
        given = Path(str(name)).expanduser()
        if given.is_absolute() and given.is_file():
            return given
        return self.index().get((kind, str(name)))

    def raw(self, name: str, kind: str) -> dict[str, Any]:
        path = self.path(name, kind)
        if path is None:
            raise ValueError(f"The {kind} preset '{name}' is not in the slicer on this computer.")
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            raise ValueError(f"The {kind} preset '{name}' cannot be read: {error}") from error
        if not isinstance(data, dict):
            raise ValueError(f"The {kind} preset '{name}' is not a preset.")
        return data

    def resolve(self, name: str, kind: str) -> dict[str, Any]:
        """The preset with everything it inherits. A parent that is no longer installed is left out."""
        chain, seen, current = [], set(), name
        while current and current not in seen and len(chain) < 12:
            seen.add(current)
            try:
                data = self.raw(current, kind)
            except ValueError:
                if not chain:
                    raise
                break
            chain.append(data)
            parent = data.get("inherits")
            current = parent[0] if isinstance(parent, list) and parent else parent
        out: dict[str, Any] = {}
        for data in reversed(chain):
            out.update({k: v for k, v in data.items() if k not in ("inherits", "instantiation", "setting_id", "include")})
        return {**out, "type": kind, "name": chain[0].get("name") or Path(str(name)).stem, "from": "User", "lost_parent": bool(current and current not in seen)}

    def users(self, kind: str) -> list[str]:
        return sorted({name for (k, name), path in self.index().items() if k == kind and self.folders and self.folders[0] in path.parents})

    def last_used(self) -> str | None:
        """The printer chosen the last time the slicer was open."""
        try:
            text = (config_dir(self.engine) / ("BambuStudio.conf" if self.engine == "bambustudio" else "OrcaSlicer.conf")).read_text(encoding="utf-8")
            return (json.loads(text[:text.rindex("}") + 1]).get("presets") or {}).get("machine")
        except (OSError, ValueError, AttributeError):
            return None


def _first(value: Any) -> str:
    return str(value[0] if isinstance(value, list) and value else value if value is not None else "")


def _number(value: Any, default: float | None = None) -> float | None:
    try:
        return float(_first(value).rstrip("%"))
    except ValueError:
        return default


def known_printers(presets: Presets) -> list[dict[str, Any]]:
    """The printers the person has in the slicer, with the bed and the presets each one would use: a start to declare them."""
    names, last, out = presets.users("machine"), presets.last_used(), []
    if last and last not in names:
        names.append(last)
    for name in names:
        try:
            machine = presets.resolve(name, "machine")
        except ValueError:
            continue
        points = [tuple(float(v) for v in str(p).split("x")) for p in machine.get("printable_area") or [] if str(p).count("x") == 1]
        if not points:
            continue
        wide, deep = max(p[0] for p in points) - min(p[0] for p in points), max(p[1] for p in points) - min(p[1] for p in points)
        out.append({"name": name, "model": _first(machine.get("printer_model")) or name, "bed": [wide, deep, _number(machine.get("printable_height"), 200)], "round": len(points) > 16,
                    "nozzle_mm": _number(machine.get("nozzle_diameter"), 0.4), "last": name == last,
                    "profile": {"slicer": presets.engine, "machine": name, "process": _process_for(presets, name, machine), "filaments": _filaments_for(presets, name)}})
    return sorted(out, key=lambda p: (not p["last"], p["name"]))


def _matches(data: dict[str, Any], machine: str, parents: set[str]) -> bool:
    allowed = data.get("compatible_printers")
    return not allowed or machine in allowed or bool(parents & set(allowed))


def _parents(presets: Presets, name: str, kind: str) -> set[str]:
    out, current = set(), name
    while current and current not in out and len(out) < 12:
        out.add(current)
        try:
            parent = presets.raw(current, kind).get("inherits")
        except ValueError:
            break
        current = parent[0] if isinstance(parent, list) and parent else parent
    return out


def _process_for(presets: Presets, name: str, machine: dict[str, Any]) -> str | None:
    family = _parents(presets, name, "machine")
    mine = []
    for candidate in presets.users("process"):
        try:
            data = presets.resolve(candidate, "process")
        except ValueError:
            continue
        if _matches(data, name, family):
            mine.append((abs((_number(data.get("layer_height"), 0.2) or 0.2) - 0.2), -presets.path(candidate, "process").stat().st_mtime, candidate))
    if mine:
        return min(mine)[2]
    default = _first(machine.get("default_print_profile"))
    return default if default and presets.path(default, "process") else None


def _filaments_for(presets: Presets, name: str) -> dict[str, str]:
    family, out = _parents(presets, name, "machine"), {}
    for candidate in presets.users("filament"):
        try:
            data = presets.resolve(candidate, "filament")
            kind = plastic(_first(data.get("filament_type")) or candidate)
        except ValueError:
            continue
        if _matches(data, name, family) and (kind not in out or len(candidate) < len(out[kind])):
            out[kind] = candidate
    return out


# ---------------------------------------------------------------- one run
@dataclass
class Piece:
    """What to slice: a file, how many, where (or let the slicer arrange them) and its own settings."""

    path: str | Path
    copies: int = 1
    settings: dict[str, Any] = field(default_factory=dict)
    x: float | None = None
    y: float | None = None
    turn: float = 0.0
    matrix: Any = None
    slots: dict[int, int] = field(default_factory=dict)
    name: str = ""


def own_words(settings: dict[str, Any]) -> dict[str, str]:
    """The settings of one piece as the slicer writes them; those of the whole bed are left out."""
    out = {}
    for key, value in settings.items():
        if key in WORDS and WORDS[key][0] == "process" and value is not None and key not in WHOLE_BED:
            out[WORDS[key][1]] = WORDS[key][2].format(int(value) if key == "supports" else value)
    if settings.get("supports") and settings.get("support_type"):
        out["support_type"] = {"tree": "tree(auto)", "normal": "normal(auto)"}.get(settings["support_type"], "tree(auto)")
    if settings.get("brim_mm") or settings.get("brim"):
        out["brim_type"] = "outer_only"
        out.setdefault("brim_width", f"{settings.get('brim_mm') or 5:g}")
    elif settings.get("brim") is False or settings.get("brim_mm") == 0:
        out["brim_type"] = "no_brim"
        out.pop("brim_width", None)
    return out


def _scaled(value: Any, factor: float) -> Any:
    if isinstance(value, list):
        return [_scaled(v, factor) for v in value]
    number = _number(value)
    return value if number is None or str(value).endswith("%") else f"{number * factor:g}"


def profiles(presets: Presets, profile: dict[str, Any], filaments: list[dict[str, Any]], settings: dict[str, Any]) -> tuple[dict, dict, list[dict]]:
    """The machine, the process and one filament per colour, resolved, with the settings of the bed on top."""
    if not profile.get("machine") or not profile.get("process"):
        raise ValueError("This printer has no slicer presets: choose its machine and process presets.")
    machine, process = presets.resolve(profile["machine"], "machine"), presets.resolve(profile["process"], "process")
    process.update({"compatible_printers": [machine["name"]], "compatible_printers_condition": ""})
    out = []
    for row in filaments:
        material = row["material"]
        name = row.get("preset") or (profile.get("filaments") or {}).get(material)
        if name:
            data = presets.resolve(name, "filament")
        else:                                            # no preset for this plastic: the generic of the maker, or the numbers of the plastic
            generic = next((n for (k, n) in presets.index() if k == "filament" and n.lower() in (f"generic {material.lower()}", f"generic {material.lower()} @system")), None)
            data = presets.resolve(generic, "filament") if generic else {"type": "filament", "name": f"Generic {material}", "from": "User"}
            info = about(material)
            for key, value in (("filament_type", material), ("filament_density", info["density"]), ("nozzle_temperature", info["nozzle_c"]), ("filament_diameter", 1.75),
                               ("nozzle_temperature_initial_layer", info["nozzle_c"]), ("hot_plate_temp", info["bed_c"]), ("hot_plate_temp_initial_layer", info["bed_c"])):
                data.setdefault(key, [f"{value}"])
        data.update({"compatible_printers": [machine["name"]], "compatible_printers_condition": "", "compatible_prints": [], "compatible_prints_condition": "", "type": "filament"})
        if row.get("colour"):
            data["filament_colour"] = data["default_filament_colour"] = [row["colour"].upper()]
        out.append(dict(data, name=f"{data['name']}"))
    for key, value in settings.items():
        if key not in WORDS or value is None:
            continue
        where, word, how = WORDS[key]
        text = how.format(int(value) if key == "supports" else value)
        for data in ([process] if where == "process" else out):
            data[word] = [text] if where == "filament" else text
            if key == "nozzle_c":
                data["nozzle_temperature_initial_layer"] = [text]
            if key == "bed_c":
                data.update({k: [text] for k in ("hot_plate_temp_initial_layer", "textured_plate_temp", "textured_plate_temp_initial_layer", "cool_plate_temp", "cool_plate_temp_initial_layer",
                                                 "eng_plate_temp", "eng_plate_temp_initial_layer")})
            if key == "fan_pct":
                data["fan_min_speed"] = [text]
    if settings.get("speed_pct") and settings["speed_pct"] != 100:
        process.update({k: _scaled(process[k], settings["speed_pct"] / 100) for k in SPEEDS if k in process})
    if settings.get("first_layer_speed_pct"):
        process.update({k: _scaled(process[k], settings["first_layer_speed_pct"] / 100) for k in FIRST if k in process})
    return machine, process, out


PLATES = {"Textured PEI Plate": "textured_plate_temp", "High Temp Plate": "hot_plate_temp", "Cool Plate": "cool_plate_temp", "Engineering Plate": "eng_plate_temp"}


def _plate(filaments: list[dict]) -> str:
    """The first plate every filament of the bed has a temperature for."""
    return next((plate for plate, key in PLATES.items() if all((_number(f.get(key), 0) or 0) > 0 for f in filaments)), "High Temp Plate")


def project_of(machine: dict, process: dict, filaments: list[dict]) -> dict[str, Any]:
    """The settings of a saved project: everything in one list, each filament setting with one value per filament."""
    out: dict[str, Any] = {}
    for data in (machine, process):
        out.update({k: v for k, v in data.items() if k not in ("type", "name", "from", "lost_parent", "compatible_printers", "compatible_printers_condition", "version", "purge_factor")})
    for key in {k for f in filaments for k in f} - {"type", "name", "from", "lost_parent", "compatible_printers", "compatible_printers_condition", "compatible_prints",
                                                    "compatible_prints_condition", "version", "filament_id"}:
        values = [f.get(key) for f in filaments]
        filled = next((v for v in values if v not in (None, [])), None)
        if isinstance(filled, list):
            out[key] = [(v[0] if isinstance(v, list) and v else filled[0]) for v in values]
        else:
            out[key] = filled
    out.update({"printer_settings_id": machine["name"], "print_settings_id": process["name"], "filament_settings_id": [f["name"] for f in filaments], "from": "project", "name": "project_settings",
                "version": "02.03.01.00", "filament_colour": [_first(f.get("filament_colour")) or "#C8C8C8" for f in filaments]})
    if len(filaments) > 1:                               # what to pour away between each pair, which the slicer keeps in the project
        shown = [c.lower() for c in out["filament_colour"]]
        out["flush_volumes_matrix"] = [f"{0 if i == j else flush_mm3(a, b):g}" for i, a in enumerate(shown) for j, b in enumerate(shown)]
        out["flush_volumes_vector"] = ["140"] * (2 * len(shown))
        out["flush_multiplier"] = [f"{float(process.get('purge_factor', 1)):g}"] if isinstance(out.get("flush_multiplier"), list) else f"{float(process.get('purge_factor', 1)):g}"
    return out


def measure(path: Path) -> dict[str, Any]:
    """What a G-code says it takes: ``{seconds, layers, height, changes, grams, support_g, purge_g, filaments: [...]}``."""
    found = fam_gcode.measure(Path(path))
    rows = []
    for f in found["filaments"]:
        grams, length = f["material_g"], f["material_mm"]
        if grams is None and f["material_cm3"]:
            grams = f["material_cm3"] * about(plastic(f["material"] or "PLA", "PLA") if f["material"] else "PLA")["density"]
        share = (grams or 0) / length if length else 0.0
        rows.append({"slot": f["slot"], "colour": (f["colour"] or "").lower() or None, "material": f["material"], "grams": round(grams or 0, 2), "mm": round(length or 0, 1),
                     "support_g": round(f["support_mm"] * share, 2), "purge_g": round((f["purge_mm"] + f["tower_mm"]) * share, 2), "brim_g": round(f["brim_mm"] * share, 2)})
    return {"source": "slicer", "engine": " ".join(x for x in (found["engine"], found["version"]) if x), "seconds": found["estimated_seconds"], "layers": found["layers"], "height": found["height_mm"],
            "changes": found["filament_changes"] or 0, "filaments": rows, "grams": round(sum(r["grams"] for r in rows), 2), "support_g": round(sum(r["support_g"] for r in rows), 2),
            "purge_g": round(sum(r["purge_g"] for r in rows), 2)}


def slice_files(executable: str, pieces: list[Piece], profile: dict[str, Any], out_dir: str | Path, *, filaments: list[dict[str, Any]] | None = None, settings: dict[str, Any] | None = None,
                presets: Presets | None = None, title: str = "", timeout: float = 600, write_only: bool = False) -> dict[str, Any]:
    """Slice some pieces on one bed. With ``x`` and ``y`` they stay where they are; without, the slicer arranges them.

    ``filaments``: ``[{material, colour?, preset?}]`` in slot order (one PLA when left out). Returns the figures of
    :func:`measure` with ``ok``, ``gcode``, ``project`` (the bed as a file to open in the slicer) and ``warnings``."""
    engine = profile.get("slicer") or "orcaslicer"
    if engine not in ENGINES:
        raise ValueError("Beds are sliced with OrcaSlicer or Bambu Studio. With another slicer, open the bed and save its G-code.")
    presets = presets or Presets(engine=engine, executable=executable)
    filaments = filaments or [{"material": "PLA"}]
    settings = dict(settings or {})
    machine, process, loaded = profiles(presets, profile, filaments, settings)
    process["curr_bed_type"] = profile.get("plate") or _plate(loaded)
    process["purge_factor"] = profile.get("purge_factor", 1)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    placed, arrange = [], False
    for n, piece in enumerate(pieces, 1):
        for copy in range(max(1, piece.copies)):
            free = piece.x is None or piece.y is None
            arrange |= free
            placed.append(bedfile.Placed(piece.name or Path(piece.path).stem, Path(piece.path), 10 + 5 * n if free else piece.x, 10 + 5 * copy if free else piece.y, piece.turn, dict(piece.slots),
                                         own_words(piece.settings), piece.matrix))
    project = bedfile.write(out / "bed.3mf", bedfile.orca(placed, title or placed[0].name, project_of(machine, process, loaded)))
    if write_only:
        return {"ok": True, "project": str(project)}
    if not executable or not Path(executable).exists():
        raise ValueError("The slicer is not installed on this computer: set its path in the library's settings.")
    work = out / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    for old in [*out.glob("*.gcode"), out / "result.json"]:
        old.unlink(missing_ok=True)

    def keep(name: str, data: dict[str, Any]) -> str:
        path = work / f"{name}.json"
        path.write_text(json.dumps({k: v for k, v in data.items() if k not in ("lost_parent", "purge_factor")}, ensure_ascii=False), encoding="utf-8")
        return str(path)

    command = [str(executable), "--debug", "2", "--datadir", str(work / "data"), "--load-settings", f"{keep('machine', machine)};{keep('process', process)}",
               "--load-filaments", ";".join(keep(f"filament-{n}", f) for n, f in enumerate(loaded, 1)), "--orient", "0", "--arrange", "1" if arrange else "0",
               "--outputdir", str(out), "--slice", "0", str(project)]
    options: dict[str, Any] = {}
    if os.name == "nt":
        options = {"creationflags": subprocess.CREATE_NO_WINDOW, "env": {**os.environ, **dict.fromkeys(("APPDATA", "LOCALAPPDATA", "TEMP", "TMP"), str(work))}}
    log, code = out / "slicer.log", None
    try:
        for extra in ([], ["--allow-newer-file"]):                  # only an older slicer needs it, and not all of them know it
            with log.open("wb") as stream:
                try:
                    code = run_hidden([*command[:1], *extra, *command[1:]], cwd=work, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout, **options).returncode
                except subprocess.TimeoutExpired:
                    return {"ok": False, "code": "slicer_timeout", "error": f"The slicer did not finish in {timeout:.0f} s.", "project": str(project), "log": str(log)}
            if code == 0 or "newer" not in " ".join(_said(out / "result.json")).lower() + _last_error(log).lower():
                break
    finally:
        shutil.rmtree(work, ignore_errors=True)
    said, warnings = _said(out / "result.json"), []
    made = sorted((p for p in out.glob("*.gcode") if p.stat().st_size), key=lambda p: p.name)
    for text in said:
        warnings.append({"code": "slicer", "es": text, "en": text})
    if code != 0 or not made:
        reason = said[0] if said else _last_error(log) or f"the slicer ended with code {code}"
        return {"ok": False, "code": "slicer_failed", "error": reason, "project": str(project), "log": str(log), "warnings": warnings}
    if len(made) > 1:
        warnings.append({"code": "several_beds", "es": f"No cabe en una cama: han salido {len(made)}", "en": f"It does not fit on one bed: {len(made)} came out"})
    return {"ok": True, "gcode": str(made[0]), "gcodes": [str(p) for p in made], "sha256": hashlib.sha256(made[0].read_bytes()).hexdigest(), "project": str(project), "log": str(log), "warnings": warnings,
            **measure(made[0])}


def _said(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = [str(p.get("warning_message") or "") for p in data.get("sliced_plates") or [] if isinstance(p, dict)]
    if data.get("return_code"):
        rows.insert(0, str(data.get("error_string") or ""))
    return [r.strip() for r in rows if r.strip()]


def _last_error(log: Path) -> str:
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return next((line.split("]", 3)[-1].strip()[:300] for line in reversed(lines) if "[error]" in line or "[fatal]" in line), "")
