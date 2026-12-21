"""Family addresses of the workshop: the manifest patterns checked by the Hub's own resolver (the host declares the ones
of the modules it hosts), the page routes that open a model or a module's work by id, and "Related across the family"
on the model page asking a minimal, scoped question. The memory is a fake (no hub)."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from fixtures import cube
from vulcan import family_related, family_tools
from vulcan.agent_tools import call_tool
from vulcan.hoard_link import fam_related

ROOT = Path(__file__).resolve().parent.parent
HUB = Path(os.environ.get("HOARD_HUB_DIR") or ROOT.parent / "Hoard Hub")
GUESTS = sorted((ROOT / "compatibility").glob("*/faustus-plugin.json"))
NATIVE = ROOT / "vulcan" / "studio_native"

# (uri, locator, path expected under the host's address)
CASES = [
    ("hoard://vulcan/model/41", None, "/library/#/modelo/41?family=1"),
    ("hoard://vulcan/model-listing/41", None, "/library/#/modelo/41?family=1&focus=listing"),
    ("hoard://vulcan/note/41", None, "/library/#/modelo/41?family=1&focus=notes"),
    ("hoard://vulcan/folder/18", None, "/library/#/fichas/18?family=1"),
    ("hoard://vulcan/project/p1", None, "/?family=1#project-p1"),
    ("hoard://daedalus/job/j-12ab", None, "/daedalus/?job=j-12ab"),
    ("hoard://gepetto/project/p_7", None, "/gepetto/?project=p_7"),
    ("hoard://platos/document/d%201", None, "/plato/?document=d%201"),
    ("hoard://heron/build/b9", None, "/heron/?build=b9"),
    ("hoard://gulliver/model/m3", None, "/gulliver/#/m/m3"),
]
# (uri, where it opens instead): the host's home, or the guest's module page on the host
NOT_LINKED = [("hoard://vulcan/model/1/2", "/"), ("hoard://gepetto/export/9", "/gepetto/"),
              ("hoard://platos/export/9", "/plato/")]
RESOLVER = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
from hoard_link.hub.open_uri import declared_patterns, resolve
data = json.loads(sys.stdin.read())
host, guests = data["host"], data["guests"]
patterns, errors = declared_patterns(host.get("x-family") or {})
apps = [{"id": host["id"], "name": host["name"], "url": "http://app.test", "state": "running", "launchable": True,
         "family": host.get("x-family") or {}},
        *({"id": g["id"], "name": g["name"], "url": "http://guest.test", "state": "down", "launchable": False,
           "family": g.get("x-family") or {}} for g in guests)]
print(json.dumps({"patterns": len(patterns), "errors": errors,
                  "results": [resolve(c[0], c[1], apps) for c in data["cases"]]}))
"""


def _manifest(path: Path = ROOT / "faustus-plugin.json") -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _hub_resolve(tmp_path: Path, cases: list) -> dict:
    python = next((HUB / rel for rel in (".venv/Scripts/python.exe", ".venv/bin/python", "venv/Scripts/python.exe",
                                         "venv/bin/python") if (HUB / rel).is_file()), None)
    if python is None or not (HUB / "hoard_link" / "hub" / "open_uri.py").is_file():
        pytest.skip("the Hub repository (with its venv) is not next to this one; set HOARD_HUB_DIR")
    script = tmp_path / "resolve_with_hub.py"
    script.write_text(RESOLVER, encoding="utf-8")
    payload = {"host": _manifest(), "guests": [_manifest(g) for g in GUESTS], "cases": cases}
    out = subprocess.run([str(python), str(script), str(HUB)], input=json.dumps(payload), capture_output=True, text=True,
                         timeout=120, cwd=str(tmp_path))
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def hit(uri, title, scope=None):
    return {"uri": uri, "title": title, "kind": uri.split("/")[3], "by_app": uri.split("/")[2], "snippet": "An invented passage",
            "scope": scope or {"sphere": "personal", "project": None, "world": None}, "score": 0.5, "source": {}}


@pytest.fixture
def memory(monkeypatch):
    """Replaces the central memory: records each recall and answers invented hits."""
    calls = []
    hits = [hit("hoard://links/link/l1", "Printing guide for an invented relief"),
            hit("hoard://vulcan/model/999", "Another model of this app"),
            hit("hoard://talos/minutes/m1", "Work meeting", scope={"sphere": "work"})]

    def recall(query, scope=None, **kw):
        calls.append({"query": query, "scope": scope, **kw})
        return {"ok": True, "result": {"hits": hits}}

    monkeypatch.setattr(fam_related._know, "recall", recall)
    monkeypatch.setattr(fam_related, "_apps", lambda timeout: {"links": {"name": "Links Hoard", "url": "http://127.0.0.1:9"}})
    monkeypatch.setattr(family_tools.family, "emit", lambda *a, **kw: True)
    monkeypatch.setattr(family_tools.fam_refs, "link", lambda *a, **kw: {"ok": True})
    fam_related.forget()
    yield calls
    fam_related.forget()


def _model(client, tmp_path, name="invented_relief.stl"):
    folder = tmp_path / "exports"
    folder.mkdir(exist_ok=True)
    cube((10, 20, 30)).export(folder / name, file_type="stl")
    return call_tool(client.services, "model_import_file", {"path": str(folder / name)})


def test_open_patterns_are_valid_for_the_hub(tmp_path):
    declared = _manifest()["x-family"]["open"]
    answer = _hub_resolve(tmp_path, [])
    assert answer["errors"] == [] and answer["patterns"] == len(declared) == len(CASES)
    assert declared[0] == {"uri": family_related.URI_PREFIX + "{id}", "path": family_related.OPEN_PATH}
    modules = {m["id"]: m["x-family"]["absorbed_by"]["module"] for m in map(_manifest, GUESTS)}
    for entry in declared:
        if entry["uri"].startswith("hoard://vulcan/"):
            continue                      # each hosted pattern lives under its guest's module on the host
        guest = entry["uri"].split("/")[2]
        assert entry["path"].startswith(f"/{modules[guest]}/"), entry


def test_each_uri_opens_the_exact_page(tmp_path):
    answer = _hub_resolve(tmp_path, [[u, loc] for u, loc, _ in CASES] + [[u, None] for u, _ in NOT_LINKED])
    results = answer["results"]
    for (uri, locator, path), res in zip(CASES, results):
        assert res["ok"] and res["exact"] and res["app"] == "vulcan", (uri, res)
        assert res["url"] == "http://app.test" + path, (uri, locator, res["url"])
    for (uri, path), res in zip(NOT_LINKED, results[len(CASES):]):
        assert res["exact"] is False and res["url"] == "http://app.test" + path, uri


def test_the_routes_exist_in_the_interfaces():
    app = (ROOT / "client" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert 'const isPart = route.page === "modelo";' in app and "isPart ? Modelo : page.component" in app and "param={route.param}" in app
    page = (ROOT / "client" / "src" / "pages" / "Modelo.jsx").read_text(encoding="utf-8")
    assert "const id = Number(props.param);" in page
    assert "<FamilyRelated" in page
    assert "initialQuery.get('job')" in (NATIVE / "daedalus" / "client" / "app.js").read_text(encoding="utf-8")
    assert "new URLSearchParams(location.search).get('project')" in (NATIVE / "gepetto" / "src" / "App.tsx").read_text(encoding="utf-8")
    assert "new URLSearchParams(location.search).get('document')" in (
        NATIVE / "plato" / "static" / "editor" / "editor.js").read_text(encoding="utf-8")
    assert "new URLSearchParams(location.search).get('build')" in (NATIVE / "heron" / "ui" / "app.js").read_text(encoding="utf-8")
    gulliver = NATIVE / "gulliver" / "client" / "src"
    assert re.search(r'path: "m", .*component: Maqueta', (gulliver / "App.jsx").read_text(encoding="utf-8"))
    assert "export default function Maqueta({ param })" in (gulliver / "pages" / "Maqueta.jsx").read_text(encoding="utf-8")


def test_related_asks_only_the_name_in_the_personal_scope(client, tmp_path, memory):
    model = _model(client, tmp_path)
    stored = client.services.models.get(model["id"])
    script = client.get("/api/family/related.js")
    assert script.status_code == 200 and "customElements.define" in script.text
    r = client.get("/api/family/related", params={"uri": model["ref"], "title": "Page title ignored", "scope": "work",
                                                  "text": "secret words from the page " + str(tmp_path)})
    body = r.json()
    assert r.status_code == 200 and body["ok"] is True and r.headers["cache-control"] == "no-store"
    assert body["apps"][0]["url"] == ""
    assert client.get("/api/family/uri-links.js").status_code == 200
    [asked] = memory
    assert model["ref"] == family_related.model_uri(model["id"])
    assert asked["query"] == "Invented relief"
    for leaked in ("ignored", "secret", str(tmp_path).lower(), str(stored.get("path") or "?").lower()):
        assert leaked not in asked["query"].lower()
    assert asked["scope"] == {"sphere": "personal"}
    assert [item["uri"] for item in body["items"]] == ["hoard://links/link/l1"]     # no own items, no other sphere


def test_an_unknown_model_asks_nothing(client, memory):
    for uri in ("hoard://vulcan/model/987654", "hoard://vulcan/model/x", "hoard://vulcan/model/1%2F2", "hoard://links/link/l1", ""):
        body = client.get("/api/family/related", params={"uri": uri, "title": "A page title", "text": "page text"}).json()
        assert body["reason"] == "declined" and body["items"] == [], uri
    assert memory == []

def test_folder_listing_address_resolves_by_id_and_only_saved_title_is_used(client, tmp_path, memory):
    model = _model(client, tmp_path)
    listing = client.services.folder_listings.set(model["root_id"], "", {
        "title": "Invented brass stencil", "description": "Unshared draft content", "tags": ["unshared"],
    }, status="draft")
    detail = client.get(f"/api/folder-listings/by-id/{listing['id']}").json()
    uri = family_related.folder_uri(listing["id"])
    assert detail["ref"] == uri
    assert client.get("/api/family/related", params={"uri": uri}).json()["reason"] == "declined"
    assert not memory
    client.services.folder_listings.set(model["root_id"], "", {"title": "Invented brass stencil"}, status="approved")
    assert client.get("/api/family/related", params={"uri": uri}).json()["ok"]
    assert [call["query"] for call in memory] == ["Invented brass stencil"]
    assert client.get("/api/folder-listings/by-id/999999").status_code == 404


def test_related_distinguishes_lookup_failure(client, memory, monkeypatch):
    def unavailable(_):
        raise RuntimeError("store closed")

    monkeypatch.setattr(client.services.models, "get", unavailable)
    response = client.get("/api/family/related", params={"uri": "hoard://vulcan/model/41"})
    assert response.json() == {"ok": False, "reason": "error", "items": []}
    assert not memory


@pytest.mark.parametrize("url, allowed", [
    ("http://localhost:81/view", True), ("http://[::1]:81/view", True),
    ("https://app.test/view", True), ("https://outside.test/view", False),
    ("javascript:alert(1)", False), ("http://user@localhost/view", False),
])
def test_only_local_metadata_urls_can_be_links(url, allowed):
    assert family_related._local_link(url, "app.test") is allowed
