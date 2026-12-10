import io
import json
from pathlib import Path
from zipfile import ZipFile


def test_album_package_download_contains_originals_and_reports_missing(client, library):
    root = client.post("/api/roots", json={"path": str(library), "name": "Fixtures"})
    assert root.status_code == 201
    assert client.services.worker.wait_idle(120)
    models = client.get("/api/models").json()["models"]
    first, second = [model for model in models if model["format"] == "stl"][:2]
    original = Path(first["path"]).read_bytes()
    Path(second["path"]).unlink()
    album = client.post("/api/collections", json={
        "name": "Test album", "model_ids": [first["id"], second["id"]],
    }).json()

    response = client.get(f"/api/collections/{album['id']}/package")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    with ZipFile(io.BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        included, absent = manifest["models"]
        assert manifest["album"] == {"id": album["id"], "name": "Test album"}
        assert included["ref"] == f"hoard://vulcan/model/{first['id']}"
        assert included["dimensions_mm"] == first["bbox"]
        assert included["status"] == "included"
        assert archive.read(included["file"]) == original
        assert absent["id"] == second["id"]
        assert absent["file"] is None and absent["status"] == "missing"
        assert str(library) not in str(manifest)
