"""Refresh the library and terrain entries and the tools of the pieces, and publish the timeout extension in the cold schemas."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vulcan.agent_tools import tool_catalog  # noqa: E402
from vulcan.studio_native.gulliver.gulliver_hoard.agent_tools import tool_catalog as terrain_catalog  # noqa: E402
from vulcan.studio_native.heron.heron.pieces.service import TOOLS as PIECES  # noqa: E402


def refresh_terrain(rows):
    """The terrain module's own schemas, in its own order, where its entries already stand."""
    known = {row["native_name"]: row for row in rows if row["module"] == "gulliver"}
    first = min(index for index, row in enumerate(rows) if row["module"] == "gulliver")
    fresh = [{**known.get(tool["name"], {}), "module": "gulliver", "native_name": tool["name"], **tool, "name": f"gulliver_{tool['name']}"}
             for tool in terrain_catalog()]
    others = [row for row in rows if row["module"] != "gulliver"]
    return others[:first] + fresh + others[first:]


def refresh_pieces(rows):
    """The tools of the pieces, after the other tools of the CAD module."""
    rows = [row for row in rows if not (row["module"] == "heron" and row["native_name"].startswith("piece_"))]
    after = max(index for index, row in enumerate(rows) if row["module"] == "heron") + 1
    fresh = [{**tool, "name": f"heron_{tool['name']}", "module": "heron", "native_name": tool["name"]} for tool in PIECES]
    return rows[:after] + fresh + rows[after:]


def main():
    path = ROOT / "vulcan" / "studio" / "catalog.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    library = {row["native_name"]: row for row in rows if row["module"] == "library"}
    live = iter(tool_catalog())
    last = max(index for index, row in enumerate(rows) if row["module"] == "library")
    refreshed = []
    for index, row in enumerate(rows):
        if row["module"] != "library":
            refreshed.append(row)
            continue
        for tool in live:
            name = tool["name"]
            refreshed.append({**library.get(name, {}), "module": "library", "native_name": name, **tool})
            if name in library and index != last:
                break
    rows = refresh_pieces(refresh_terrain(refreshed))
    for row in rows:
        if "x-timeout-s" in row:
            row["inputSchema"]["x-timeout-s"] = row["x-timeout-s"]
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    refresh_print()


def refresh_print():
    """The print bench keeps its entries in a file of its own."""
    from vulcan.hoard_link.agentkit import tool_catalog as catalogue
    from vulcan.printing.tools import TOOLS

    rows = [{**tool, "module": "print", "native_name": tool["name"]} for tool in catalogue(TOOLS)]
    for row in rows:
        if "x-timeout-s" in row:
            row["inputSchema"]["x-timeout-s"] = row["x-timeout-s"]
    (ROOT / "vulcan" / "printing" / "catalog.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    refresh_print() if "--print" in sys.argv else main()
