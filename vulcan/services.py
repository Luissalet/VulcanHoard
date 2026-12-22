"""Wiring of database, stores, scanner, worker and watcher."""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

from . import __version__
from .config import Config
from .db import Database
from .dupes import Dupes
from .folder_listings import DraftWorker, FolderListingStore
from .hoard_link import paths
from .studio.global_link import GlobalLink as Link
from .hoard_link.tokens import read_or_create_token
from .knowledge_shadow import KnowledgeShadow
from .listings import AlbumStore, ListingStore
from .mesh_index import mesh_index_status
from .model_backend import load_link_config
from .organize import Organizer
from .product.studio import ProductStudio
from .scanner import Scanner
from .search import Search
from .stats import Stats
from .store import ModelStore, RootStore
from .watcher import Watcher
from .worker import ScanWorker

log = logging.getLogger("vulcan")


class Services:
    def __init__(self, config: Config):
        self.config = config
        self.started_at = time.time()
        config.data_dir.mkdir(parents=True, exist_ok=True)
        config.thumbs_dir.mkdir(parents=True, exist_ok=True)
        os.environ["VULCAN_FBX_CACHE"] = str(config.data_dir / "fbx_cache")  # FBX library files converted once, shared by scan workers
        self.token = read_or_create_token(config.token_path)  # stable across restarts: a second instance must not rotate it
        self.db = Database(config.db_path)
        self.receive_lock = threading.Lock()  # one family delivery at a time
        self.roots = RootStore(self.db)
        self.models = ModelStore(self.db)
        self.listings = ListingStore(self.db, self.models)
        self.albums = AlbumStore(self.db)
        self.search = Search(self.db)
        self.knowledge = KnowledgeShadow()
        self.dupes = Dupes(self.db)
        self.folder_listings = FolderListingStore(self.db, self.roots, config.data_dir / "exports")
        self.organizer = Organizer(config.data_dir / "organize")
        self.link = Link(load_link_config(config.data_dir))
        self.draft_worker = DraftWorker(self.folder_listings, link_factory=lambda: self.link)
        self.scanner = Scanner(self.roots, self.models, config.thumbs_dir, thumbnails=config.thumbnails, thumb_size=config.thumb_size,
                               max_file_mb=config.max_file_mb, workers=config.scan_workers, on_done=self.folder_listings.sync_from_scan)
        self.worker = ScanWorker(self.scanner, self.roots)
        self.stats = Stats(self.db, busy=lambda: self.worker.status()["busy"])
        self.watcher = Watcher(self.worker.enqueue)
        self.products = ProductStudio(self)

    # ---------- lifecycle ----------
    def start(self) -> None:
        self.worker.start()
        if self.config.autostart:
            self.worker.enqueue_all()
        if self.config.watch:
            self.watcher.sync(self.roots.list())

    def stop(self) -> None:
        if not hasattr(self, '_shutdown_steps'):
            self._shutdown_steps = [self.products.stop, self.watcher.stop, self.worker.stop,
                                    self.draft_worker.stop, self.link.sync.close, self.db.close]
        while self._shutdown_steps:
            self._shutdown_steps[0]()
            self._shutdown_steps.pop(0)

    # ---------- roots ----------
    def add_root(self, name: str, path: str, include: list[str] | None, exclude: list[str] | None, watch: bool,
                 thumbnails: str = "all", skip_small_bytes: int | None = None):
        skip = self.config.skip_small_bytes if skip_small_bytes is None else skip_small_bytes
        path = paths.clean_user_path(path)  # Explorer's "Copy as path" arrives quoted
        if Path(path).is_dir():  # a missing folder keeps the store's own message
            problem = paths.unsafe_folder(path, data_dir=self.config.data_dir, lang="en")
            if problem:
                raise ValueError(f"This folder cannot be indexed: {problem}.")
        root, created = self.roots.add(name, path, include, exclude, watch, thumbnails, skip)
        if created:
            self.worker.enqueue(root.id)
        if self.config.watch:
            self.watcher.sync(self.roots.list())
        return root

    def update_root(self, root_id: int, patch: dict):
        root = self.roots.update(root_id, patch)
        if root is None:
            return None
        if self.config.watch:
            self.watcher.sync(self.roots.list())
        if root.enabled and any(patch.get(k) is not None for k in ("include", "exclude", "thumbnails", "skip_small_bytes")):
            self.worker.enqueue(root.id)
        return root

    def remove_root(self, root_id: int) -> bool:
        self.worker.cancel(root_id)
        removed = self.roots.remove(root_id)
        if removed:
            self.models.refresh_dupes()
            if self.config.watch:
                self.watcher.sync(self.roots.list())
        return removed

    def rescan(self, root_id: int) -> bool:
        if self.roots.get(root_id) is None:
            raise LookupError("Root not found.")
        return self.worker.enqueue(root_id)

    def rescan_covering(self, folder: str) -> list[int]:
        """Queue a rescan of every enabled root that contains `folder` or sits inside it (after files were moved there)."""
        from pathlib import Path

        target = os.path.normcase(str(Path(folder).resolve()))
        queued: list[int] = []
        for root in self.roots.list():
            current = os.path.normcase(str(Path(root.path).resolve()))
            related = current == target or target.startswith(current + os.sep) or current.startswith(target + os.sep)
            if related and root.enabled and self.worker.enqueue(root.id):
                queued.append(root.id)
        return queued

    # ---------- status ----------
    def status(self) -> dict:
        counts = self.stats.counts()
        return {
            "service": "vulcan-hoard",
            "version": __version__,
            "mesh_index": mesh_index_status(),
            "knowledge": self.knowledge.summary(),
            "data_dir": str(self.config.data_dir),
            "thumbs_dir": str(self.config.thumbs_dir),
            "thumbnails": self.config.thumbnails,
            "max_file_mb": self.config.max_file_mb,
            "scan_workers": self.config.scan_workers,
            "skip_small_bytes": self.config.skip_small_bytes,
            **self.stats.disk(self.config.data_dir, self.config.db_path, self.config.thumbs_dir),
            "worker": self.worker.status(),
            "watching": self.watcher.watching(),
            "watch_error": self.watcher.error,
            "counts": {k: counts[k] for k in ("models", "bytes", "triangles", "errors", "skipped", "duplicates", "listings", "thumbs", "odd_units")},
            "roots": counts["by_root"],
            "started_at": self.started_at,
        }
