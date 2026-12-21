"""The studio decorates the library without rewriting its compiled entry."""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from vulcan.hoard_link.copilot import inject_launcher
from vulcan.hoard_link.fam_gestures import inject_script
from vulcan.studio.native_response import NativeResponse
from vulcan.studio.specs import SPECS


ROOT = Path(__file__).resolve().parents[1]


def served_by_the_library(html):
    """What the library app puts in its page before the studio adds its own."""
    return inject_launcher(inject_script(html))


def test_library_shell_matches_the_declared_insertions():
    manifest = json.loads((ROOT / "faustus-plugin.json").read_text(encoding="utf-8"))
    build = next(b for b in manifest["x-family"]["compiled_ui"] if b["output"] == "vulcan/static")
    assert build["route"] == build["asset_base"] == "/library/"
    assert {"client", "vite.config.js", "package.json", "package-lock.json"} <= set(build["sources"])
    spec = next(row for row in SPECS if row["id"] == "library")
    response = NativeResponse(SimpleNamespace(spec=spec), "", name=manifest["name"], product="vulcan", on_quit=None)
    template = (ROOT / "client/index.html").read_bytes()
    entry = template.replace(b"%BASE_URL%", b"./").replace(b"/src/main.jsx", b"./assets/client.js")
    compiled = ROOT / build["output"] / "index.html"
    for local in [entry] + ([compiled.read_bytes()] if compiled.exists() else []):
        assert b"./assets/" in local
        served = response.decorate(served_by_the_library(local), {"content-type": "text/html"})
        assert served.count(b"/library/api/copilot/launcher.js") == 1
        assert b"fusion-bar" not in served and b"module-bar.js" not in served      # its own header has the tables
        assert served.count(b"/library/api/family/gestures.js") == 1
        for key, anchor in (("head_start", b"<head>"), ("body_end", b"</body>")):
            signature = build["html_inserts"][key]
            offset = local.index(anchor) + (0 if key == "body_end" else len(anchor))
            block = served[offset:offset + signature["bytes"]]
            assert sha256(block).hexdigest() == signature["sha256"]
            served = served[:offset] + served[offset + len(block):]
        assert served == local
