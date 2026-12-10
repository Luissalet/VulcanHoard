"""Export an album's indexed source files and a portable manifest."""

import json
from pathlib import Path
from shutil import copyfileobj
from zipfile import ZIP_DEFLATED, ZipFile

from .family_related import model_uri


def describe_album(services, album_id):
    album = services.albums.get(album_id)
    if album is None:
        raise LookupError("Album not found.")
    return {
        "version": 1,
        "album": {"id": album_id, "name": album["name"]},
        "models": [{"id": model_id, "ref": model_uri(model_id)} for model_id in album["model_ids"]],
    }


def write_package(services, album_id, destination):
    manifest = describe_album(services, album_id)
    with ZipFile(destination, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for entry in manifest["models"]:
            model = services.models.get(entry["id"])
            if model is None:
                entry.update(file=None, status="missing")
                continue
            source = Path(model["path"])
            entry.update(name=model["name"], format=model["format"], dimensions_mm=model["bbox"])
            try:
                stream = source.open("rb")
            except OSError as error:
                entry.update(file=None, status="missing" if isinstance(error, FileNotFoundError) else "unreadable")
                continue
            name = f"models/{entry['id']}/{source.name}"
            with stream, archive.open(name, "w", force_zip64=True) as member:
                copyfileobj(stream, member)
            entry.update(file=name, status="included")
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
