"""The shelf: equal files once, what a job left under its name, and nothing written or moved to do it."""

import pytest

from vulcan.db import Database
from vulcan.search import Filters, Search
from vulcan.shelf import plain


@pytest.fixture()
def search(tmp_path):
    db = Database(tmp_path / "shelf.db")
    with db.transaction() as conn:
        def root(name, path, imported=0):
            return conn.execute("INSERT INTO roots(name, path, created_at, imported) VALUES (?,?,0,?)", (name, path, imported)).lastrowid

        def model(root_id, rel, sha, at, name=None, collection=None):
            stem = rel.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            folder = rel.split("/")[-2] if "/" in rel else conn.execute("SELECT name FROM roots WHERE id = ?", (root_id,)).fetchone()[0]
            name = name or stem.replace("_", " ").replace("-", " ").capitalize()
            collection = folder if collection is None else collection
            key = conn.execute("INSERT INTO models(root_id, rel_path, path, name, format, sha256, file_modified_at, collection) VALUES (?,?,?,?,'stl',?,?,?)",
                               (root_id, rel, rel, name, sha, at, collection)).lastrowid
            conn.execute("INSERT INTO models_fts(rowid, name, tags, notes, collection, listing_title, listing_text, listing_tags) VALUES (?,?,'','',?,'','','')", (key, name, collection))
            return key

        mine = root("Contornos", "C:\\Modelos\\Contornos")
        for n in range(5):
            model(mine, f"{n}/silhouettes_export_job_b0c40199{n}ef2/marco/00_Marco_layer_marco_9efc55125{n}.stl", "frame", 100 + n)
        for n in range(3):
            model(mine, f"{n}/stl/marco.stl", "frame", 200 + n)
        model(mine, "1/stl/uno.stl", "one", 300)
        model(mine, "1/silhouettes_export_job_b0c401991ef2/normal/01_uno_layer_4e03d4e015b6_1.stl", "one", 101)
        for n in range(2):
            model(mine, f"4/silhouettes_export_job_b0c401994ef2/normal/0{n}_solo_layer_4e03d4e015b{n}_1.stl", f"alone{n}", 104)
        for n in range(3):
            model(root(f"Imported · 26101504b52{n}", f"D:\\data\\projects\\261015ed0bf6\\builds\\26101504b52{n}", 1), "toledo.3mf", f"t{n}", 400 + n)
        cad = root("Imported · cad", "D:\\data\\cad", 1)
        for n in range(6):
            model(cad, f"odila-hand-{n}-5c6757c{n}.stl", f"o{n}", 500 + n)
        model(cad, "caja-tapa-0e5935e5.stl", "box", 450)
    yield Search(db)
    db.close()


def shown(result):
    return [(m["job"]["title"], m["job"]["n"]) if m["job"] else (m["title"], m["copies"]) for m in result["models"]]


def test_equal_files_and_jobs_are_shown_once_newest_first(search):
    result = search.query(Filters(group="shelf", sort="-date"))
    assert shown(result) == [("Odila", 6), ("Caja tapa", 1), ("Toledo", 3), ("Uno", 1), ("Marco", 3), ("4", 2)]
    assert result["total"] == 6 and result["files"] == 22
    page = search.query(Filters(group="shelf", sort="-date", limit=2, offset=2))
    assert shown(page) == [("Toledo", 3), ("Uno", 1)] and page["total"] == 6
    assert [t for t, _ in shown(search.query(Filters(group="shelf", sort="name")))] == ["4", "Caja tapa", "Marco", "Odila", "Toledo", "Uno"]


def test_a_group_opens_to_what_is_in_it(search):
    marco = next(m for m in search.query(Filters(group="shelf"))["models"] if m["title"] == "Marco")
    equal = search.query(Filters(group="shelf", same=marco["id"], sort="-date"))
    assert equal["total"] == 3 and equal["about"]["title"] == "Marco" and {m["rel_path"] for m in equal["models"]} == {f"{n}/stl/marco.stl" for n in range(3)}
    odila = search.query(Filters(group="shelf"))["models"]
    job = next(m["job"] for m in odila if m["job"] and m["job"]["title"] == "Odila")
    inside = search.query(Filters(group="shelf", job=job["key"], sort="name"))
    assert inside["total"] == 6 and inside["about"]["title"] == "Odila" and inside["models"][0]["title"] == "Odila hand 0" and inside["models"][0]["job"] is None
    assert search.query(Filters(group="shelf", job="n:nothing"))["total"] == 0


def test_a_search_says_the_part_and_a_folder_shows_its_parts(search):
    assert shown(search.query(Filters(q="marco", group="shelf", sort="relevance"))) == [("Marco", 3)]
    assert len(search.query(Filters(q="solo", group="shelf", sort="relevance"))["models"]) == 2       # few hits of a job: one by one
    assert search.query(Filters(collection="Imported · cad", group="shelf"))["total"] == 7
    assert search.query(Filters(group="copies"))["total"] == 14
    assert search.query(Filters())["total"] == 22 and "copies" not in search.query(Filters())["models"][0]


def test_folders_named_with_a_code_are_jobs(search):
    facets = search.facets()
    assert facets["collections"] == [{"collection": "Imported · cad", "n": 7}, {"collection": "stl", "n": 4}]
    assert [j["title"] for j in facets["jobs"][:2]] == ["Odila", "Toledo"] and {j["title"] for j in facets["jobs"]} == {"Odila", "Toledo", "0", "1", "2", "3", "4"}


def test_what_is_written_is_seen_and_a_chosen_folder_stays(search):
    search.query(Filters(group="shelf"))
    with search.db.transaction() as conn:
        conn.execute("UPDATE models SET collection = 'Para regalar' WHERE rel_path LIKE '4/%/00_solo%'")
        conn.execute("DELETE FROM models WHERE rel_path = '0/stl/marco.stl'")
    assert ("Marco", 2) in shown(search.query(Filters(group="shelf")))
    assert {"collection": "Para regalar", "n": 1} in search.facets()["collections"]


def test_names_without_codes():
    assert plain("02 0012 Style layer 4e03d4e015b6 1") == "02 0012 Style layer 1"
    assert plain("Hand 12345678", made=True) == "Hand" and plain("Hand 12345678") == "Hand 12345678"
    assert plain("4e03d4e015b6") == "4e03d4e015b6" and plain("Maceta fachada") == "Maceta fachada"
