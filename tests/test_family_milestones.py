"""What was printed between two dates, as the Hub's yearbook asks it."""

from datetime import datetime

from fastapi.testclient import TestClient

from vulcan import print_recipes
from vulcan.main import create_app
from conftest import make_config


def _at(text):
    return datetime.fromisoformat(text).timestamp()


def test_prints_once_a_month_and_the_first_shape_beside_the_last(tmp_path, library):
    config = make_config(tmp_path)
    with TestClient(create_app(config), base_url=f"http://127.0.0.1:{config.port}") as client:
        svc = client.app.state.services
        client.headers["Authorization"] = "Bearer " + config.token_path.read_text(encoding="utf-8").strip()
        db = print_recipes._db(svc)
        with db.lock:
            root = db.conn.execute("INSERT INTO roots(name, path, created_at) VALUES ('r', ?, 1)", (str(library),)).lastrowid
            ids = [db.conn.execute("INSERT INTO models(root_id, rel_path, path, name, format, file_created_at) VALUES (?,?,?,?,?,?)", (root, n, n, n, "stl", _at("2026-07-02T10:00"))).lastrowid
                   for n in ("funda_tijeras.stl", "carcasa-sensor.stl", "carcasa-v2.stl", "carcasa-v3.stl")]
            for i, (model, at, copies) in enumerate(((ids[0], "2026-06-06T10:00", 1), (ids[0], "2026-06-20T10:00", 2), (ids[1], "2026-07-04T10:00", 1))):
                db.conn.execute("INSERT INTO print_jobs(id, model_id, at, copies, for_ref, recipe, file, slicer) VALUES (?,?,?,?,?,?,?,?)", (str(i), model, _at(at), copies, None, "{}", "f", "s"))
            for model, at in ((ids[2], "2026-07-10T10:00"), (ids[3], "2026-08-02T10:00")):
                db.conn.execute("INSERT INTO piece_variants(model_id, parent_model_id, updated_at) VALUES (?,?,?)", (model, ids[1], _at(at)))
            db.conn.commit()
        body = client.get("/api/family/milestones", params={"from": "2026-01-01", "to": "2026-12-31"}).json()
    assert [(m["title"], m["at"][:7], m["first"], (m["note"] or {}).get("es")) for m in body["milestones"]] == [("Funda tijeras", "2026-06", True, "3 copias"), ("Carcasa sensor", "2026-07", False, None)]
    thread = body["threads"][0] if body["threads"] else None
    assert thread["title"] == "Carcasa sensor" and thread["months"] == {"2026-07": 2, "2026-08": 1} and thread["unit"]["es"][1] == "versiones"
