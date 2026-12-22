"""What the shelf shows of a big library: equal files once, and what a job left behind under the name of its job.

Nothing here moves, renames or deletes a file, and nothing is written: the grouping is worked out from the paths and the
content hashes, and it is worked out again when the library changes.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

CODE = re.compile(r"(?<![0-9a-z])(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{8,40}(?![0-9a-z])", re.IGNORECASE)
DATED = re.compile(r"(\d{2})(\d{2})(\d{2})[0-9a-f]{6}")                  # 26101504b522: the day it was made, then a code
EXPORT = re.compile(r"[a-z]+_export(?:_.+)?", re.IGNORECASE)             # silhouettes_export_job_1f2e…: one export, in layers
MADE = re.compile(r"-[0-9a-f]{8}$")                                      # odila-crown-076ebe64: a file the studio named
FAMILY = 5       # pieces of one subject made in the studio before they are shown as one job
SEARCHED = 3     # hits of one job that a search still shows one by one


@dataclass(slots=True)
class Place:
    same: str              # files with the same content share it
    job: str | None        # the job that left it, if any
    title: str             # its name without the codes
    folder: str            # the folder it is counted in; empty when its folder is only a job's


def plain(name: str, made: bool = False) -> str:
    """A name without the codes a program put in it. A name that is only a code stays as it is."""
    text = CODE.sub(" ", name)
    if made:
        text = re.sub(r"[ _-][0-9a-f]{8}$", "", text.rstrip())
    text = re.sub(r"\s{2,}", " ", text).strip(" ._-·")
    return text or name


def _job_folder(parts: list[str]) -> int | None:
    for at, part in enumerate(parts):
        if EXPORT.fullmatch(part) or CODE.search(part) or DATED.fullmatch(part):
            return at
    return None


class Shelf:
    def __init__(self, rows) -> None:
        """rows: id, root_id, name, rel_path, sha256, collection, file_modified_at, root_name, root_path, imported."""
        self.places: dict[int, Place] = {}
        self.jobs: dict[str, dict] = {}
        subjects: Counter[str] = Counter()
        waiting: list[tuple[int, str, float]] = []
        for row in rows:
            parts = row["rel_path"].replace("\\", "/").split("/")
            stem = parts.pop().rsplit(".", 1)[0]
            made = bool(row["imported"] and MADE.search(stem))
            title, job, folder, at = plain(row["name"], made), None, row["collection"], row["file_modified_at"] or 0
            where = _job_folder(parts)
            own = row["collection"] not in (parts[-1] if parts else "", row["root_name"])   # a folder the person chose is always theirs
            root = row["root_path"].replace("\\", "/").rstrip("/").split("/")
            if where is not None:
                job = f"{row['root_id']}:{'/'.join(parts[:where + 1])}"
                self._count(job, next((p for p in reversed(parts[:where]) if _job_folder([p]) is None), "") or plain(parts[where]), at)
                folder = folder if own else ""
            elif row["imported"] and DATED.fullmatch(root[-1]):
                project = root[root.index("projects") + 1] if "projects" in root[:-1] else root[-1]
                job = f"p:{project}"
                self._count(job, title, at)
                folder = folder if own else ""
            elif made:
                subject = title.split(" ")[0]
                if len(subject) > 3:
                    subjects[subject.casefold()] += 1
                    waiting.append((row["id"], subject, at))
            self.places[row["id"]] = Place(row["sha256"] or f"id:{row['id']}", job, title, folder)
        for model_id, subject, at in waiting:
            if subjects[subject.casefold()] >= FAMILY:
                self.places[model_id].job = f"n:{subject.casefold()}"
                self._count(f"n:{subject.casefold()}", subject, at)

    def _count(self, key: str, title: str, at: float) -> None:
        job = self.jobs.setdefault(key, {"key": key, "title": title, "n": 0, "at": 0})
        job["n"] += 1
        job["at"] = max(job["at"], at)

    def members(self, key: str) -> list[int]:
        return [model_id for model_id, place in self.places.items() if place.job == key]

    def equal(self, model_id: int) -> list[int]:
        """The files with the same content. What jobs left is not counted among the person's own."""
        place = self.places.get(model_id)
        if place is None:
            return []
        return [i for i, other in self.places.items() if other.same == place.same and (place.job or not other.job)]

    def group(self, ids: list[int], jobs: bool, searching: bool, by_name: int = 0) -> list[dict]:
        """The things to show, in the order of `ids`: {id, copies, job, n}. Of equal files the one that is not a job's stands
        for them all, and only the ones that are not a job's are counted with it. by_name: 1 or -1 to put them in order of the name that is shown."""
        same: dict[str, list] = {}
        for model_id in ids:
            place = self.places.get(model_id)
            key = place.same if place else f"id:{model_id}"
            held = same.get(key)
            if held is None:
                same[key] = [model_id, 1, place.job if place else None]
            elif held[2] and place and not place.job:
                held[:] = [model_id, 1, None]
            elif held[2] or not (place and place.job):
                held[1] += 1
        things, open_jobs = [], {}
        sizes = Counter(job for _, _, job in same.values() if job) if jobs else {}
        least = SEARCHED if searching else 1
        for model_id, copies, job in same.values():
            if job and jobs and sizes[job] > least:
                if job in open_jobs:
                    open_jobs[job]["n"] += 1
                    continue
                thing = open_jobs[job] = {"id": model_id, "copies": 1, "job": job, "n": 1}
            else:
                thing = {"id": model_id, "copies": copies, "job": None, "n": 1}
            things.append(thing)
        if by_name:
            def shown(thing):
                place = self.places.get(thing["id"])
                return ((self.jobs[thing["job"]]["title"] if thing["job"] else place.title if place else "").casefold(), thing["id"])
            things.sort(key=shown, reverse=by_name < 0)
        return things
