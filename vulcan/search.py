"""Model listing/search: FTS5 over name, tags, notes, collection and listing text, plus SQL filters and sorting."""

from __future__ import annotations

import re
from collections import Counter, OrderedDict
from dataclasses import dataclass, field, replace

from .db import Database
from .hoard_link.docs import textsearch
from .shelf import Shelf
from .store import model_to_dict

SORTS = {
    "name": "m.name COLLATE NOCASE ASC, m.id ASC",
    "-name": "m.name COLLATE NOCASE DESC, m.id DESC",
    "date": "m.file_modified_at ASC, m.id ASC",
    "-date": "m.file_modified_at DESC, m.id DESC",
    "size": "m.size_bytes ASC, m.id ASC",
    "-size": "m.size_bytes DESC, m.id DESC",
    "triangles": "m.triangles ASC, m.id ASC",
    "-triangles": "m.triangles DESC, m.id DESC",
    # physical size: the largest extent in mm ("el más grande"), then volume
    "extent": "MAX(m.bbox_x, m.bbox_y, m.bbox_z) ASC, m.id ASC",
    "-extent": "MAX(m.bbox_x, m.bbox_y, m.bbox_z) DESC, m.id DESC",
    "volume": "m.volume_cm3 ASC, m.id ASC",
    "-volume": "m.volume_cm3 DESC, m.id DESC",
    "relevance": "rank ASC, m.id ASC",
}
SORT_NAMES = tuple(SORTS)
FILE_NAME = re.compile(r'([^\\/"]+)\.(?:stl|3mf|obj|glb|gltf|fbx)"?\s*$', re.IGNORECASE)


@dataclass
class Filters:
    q: str = ""
    root_id: int | None = None
    format: str | None = None
    tag: str | None = None
    collection: str | None = None
    album_id: int | None = None
    watertight: bool | None = None
    has_listing: bool | None = None
    dupes_only: bool = False
    status: str | None = None
    size_min: int | None = None  # bytes
    size_max: int | None = None
    bbox_min: float | None = None  # mm, applies to the largest extent
    bbox_max: float | None = None
    triangles_min: int | None = None
    triangles_max: int | None = None
    sort: str = "name"
    limit: int = 60
    offset: int = 0
    ids: list[int] = field(default_factory=list)
    group: str | None = None  # "copies": equal files once; "shelf": also what one job left behind, once
    job: str | None = None  # only what this job left (a key of `facets()["jobs"]`)
    same: int | None = None  # every file equal to this one, one by one


def fts_query(q: str) -> str:
    """Every content word must match (as a prefix of its stem, from 3 letters on); the shared Hoard Link builder
    quotes the words, so FTS syntax in the text cannot break the query. A file name, or its whole path, finds its part; the
    first digits of a number do too."""
    named = FILE_NAME.search(q)
    query = textsearch.fts_query(named.group(1) if named else q, mode="prefix")
    return re.sub(r'"(\d+)"(?!\*)', r'"\1"*', query)


def _where(filters: Filters, params: list) -> list[str]:
    where: list[str] = []
    if filters.root_id is not None:
        where.append("m.root_id = ?"); params.append(filters.root_id)
    if filters.format:
        formats = [f.strip().lower().lstrip(".") for f in filters.format.split(",") if f.strip()]
        where.append(f"m.format IN ({','.join('?' for _ in formats)})"); params.extend(formats)
    if filters.tag:
        for tag in [t.strip().lower() for t in filters.tag.split(",") if t.strip()]:
            where.append("EXISTS (SELECT 1 FROM json_each(m.tags) t WHERE t.value = ?)"); params.append(tag)
    if filters.collection is not None:
        where.append("m.collection = ?"); params.append(filters.collection)
    if filters.album_id is not None:
        where.append("EXISTS (SELECT 1 FROM album_models am WHERE am.album_id = ? AND am.model_id = m.id)"); params.append(filters.album_id)
    if filters.watertight is not None:
        where.append("m.watertight = ?"); params.append(int(filters.watertight))
    if filters.has_listing is True:
        where.append("l.model_id IS NOT NULL")
    elif filters.has_listing is False:
        where.append("l.model_id IS NULL")
    if filters.dupes_only:
        where.append("(m.dupe_of IS NOT NULL OR EXISTS (SELECT 1 FROM models o WHERE o.dupe_of = m.id))")
    if filters.status:
        where.append("m.status = ?"); params.append(filters.status)
    if filters.size_min is not None:
        where.append("m.size_bytes >= ?"); params.append(filters.size_min)
    if filters.size_max is not None:
        where.append("m.size_bytes <= ?"); params.append(filters.size_max)
    if filters.bbox_min is not None:
        where.append("MAX(m.bbox_x, m.bbox_y, m.bbox_z) >= ?"); params.append(filters.bbox_min)
    if filters.bbox_max is not None:
        where.append("MAX(m.bbox_x, m.bbox_y, m.bbox_z) <= ?"); params.append(filters.bbox_max)
    if filters.triangles_min is not None:
        where.append("m.triangles >= ?"); params.append(filters.triangles_min)
    if filters.triangles_max is not None:
        where.append("m.triangles <= ?"); params.append(filters.triangles_max)
    if filters.ids:
        where.append(f"m.id IN ({','.join('?' for _ in filters.ids)})"); params.extend(filters.ids)
    return where


class Search:
    def __init__(self, db: Database):
        self.db = db
        self._shelf: tuple[int, Shelf] | None = None
        self._things: OrderedDict[str, tuple[list[dict], int]] = OrderedDict()

    def shelf(self) -> Shelf:
        """How the library is grouped, kept until something is written (this connection is the only writer)."""
        with self.db.lock:
            stamp = self.db.conn.total_changes
            if self._shelf is None or self._shelf[0] != stamp:
                rows = self.db.conn.execute("SELECT m.id, m.root_id, m.name, m.rel_path, m.sha256, m.collection, m.file_modified_at, r.name AS root_name, r.path AS root_path, r.imported FROM models m JOIN roots r ON r.id = m.root_id").fetchall()
                self._shelf = (stamp, Shelf(rows))
                self._things.clear()
            return self._shelf[1]

    def _grouped(self, filters: Filters, select: str, params: list, sort: str, searching: bool) -> tuple[list[dict], int]:
        shelf = self.shelf()
        key = repr(replace(filters, limit=0, offset=0))
        kept = self._things.get(key)
        if kept is None:
            ids = [row[0] for row in self.db.conn.execute(select, params)]
            picked = filters.job or filters.collection is not None or filters.album_id is not None
            things = shelf.group(ids, filters.group == "shelf" and not picked, searching, {"name": 1, "-name": -1}.get(sort, 0))
            kept = self._things[key] = (things, len(ids))
            while len(self._things) > 12:
                self._things.popitem(last=False)
        return kept

    def query(self, filters: Filters) -> dict:
        params: list = []
        match = fts_query(filters.q)
        base = "FROM models m LEFT JOIN listings l ON l.model_id = m.id"
        if match:
            base += " JOIN models_fts f ON f.rowid = m.id"
            where = ["models_fts MATCH ?"]
            params.append(match)
        else:
            where = []
        where += _where(filters, params)
        for picked in ([self.shelf().members(filters.job)] if filters.job else []) + ([self.shelf().equal(filters.same)] if filters.same is not None else []):
            where.append(f"m.id IN ({','.join(map(str, picked)) or 'NULL'})")
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        sort = filters.sort if filters.sort in SORTS else "name"
        if sort == "relevance" and not match:
            sort = "name"
        order = SORTS[sort].replace("rank", "f.rank")
        if filters.group and filters.same is None:
            with self.db.lock:
                things, files = self._grouped(filters, f"SELECT m.id {base}{clause} ORDER BY {order}", params, sort, bool(match))
                page = things[filters.offset:filters.offset + filters.limit]
                found = {r["id"]: r for r in self.db.conn.execute(
                    f"SELECT m.*, (l.model_id IS NOT NULL) AS has_listing FROM models m LEFT JOIN listings l ON l.model_id = m.id WHERE m.id IN ({','.join(str(t['id']) for t in page)})")}
                models = [self._shown(model_to_dict(found[t["id"]]), t) for t in page if t["id"] in found]
            return {"models": models, "total": len(things), "files": files, "limit": filters.limit, "offset": filters.offset, "sort": sort, "about": self._about(filters)}
        with self.db.lock:
            total = self.db.conn.execute(f"SELECT COUNT(*) {base}{clause}", params).fetchone()[0]
            rows = self.db.conn.execute(
                f"SELECT m.*, (l.model_id IS NOT NULL) AS has_listing {base}{clause} ORDER BY {order} LIMIT ? OFFSET ?",
                (*params, filters.limit, filters.offset),
            ).fetchall()
        result = {"models": [model_to_dict(r) for r in rows], "total": total, "limit": filters.limit, "offset": filters.offset, "sort": sort}
        if filters.same is not None:
            result.update(models=[self._shown(m, None) for m in result["models"]], files=total, about=self._about(filters))
        return result

    def _shown(self, model: dict, thing: dict | None) -> dict:
        """A part as the shelf says it: its name without codes, how many equal files it stands for and the job behind it."""
        shelf = self.shelf()
        place = shelf.places[model["id"]]
        model["title"] = place.title
        model["copies"] = thing["copies"] if thing else 1
        job = shelf.jobs.get(place.job) if place.job else None
        model["job_title"] = job["title"] if job else None
        model["job"] = {**shelf.jobs[thing["job"]], "n": thing["n"]} if thing and thing["job"] else None
        return model

    def _about(self, filters: Filters) -> dict | None:
        """What a shelf opened from a group is about."""
        shelf = self.shelf()
        if filters.same is not None:
            place = shelf.places.get(filters.same)
            return {"kind": "same", "title": place.title} if place else None
        job = shelf.jobs.get(filters.job) if filters.job else None
        return {"kind": "job", **job} if job else None

    def facets(self) -> dict:
        """Values available for the filter sidebar."""
        with self.db.lock:
            c = self.db.conn
            formats = [dict(r) for r in c.execute("SELECT format, COUNT(*) AS n FROM models GROUP BY format ORDER BY n DESC")]
            tags = [dict(r) for r in c.execute("SELECT t.value AS tag, COUNT(*) AS n FROM models m, json_each(m.tags) t GROUP BY t.value ORDER BY n DESC, t.value LIMIT 200")]
        return {"formats": formats, "tags": tags, **self.folders()}

    def folders(self) -> dict:
        """The person's folders, and apart the jobs that left folders named with a code, newest first."""
        shelf = self.shelf()
        counted = Counter(place.folder for place in shelf.places.values() if place.folder)
        collections = [{"collection": name, "n": counted[name]} for name in sorted(counted, key=lambda name: (name.casefold(), name))]
        return {"collections": collections, "jobs": sorted(shelf.jobs.values(), key=lambda job: (-job["at"], job["title"].casefold()))[:1000]}
