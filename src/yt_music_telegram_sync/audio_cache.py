from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
from concurrent.futures import Future
from pathlib import Path

from .audio import TrackBackend
from .models import Track

log = logging.getLogger(__name__)
_RETENTION_SECONDS = 30 * 24 * 60 * 60
_CACHE_FILE = re.compile(r"[a-f0-9]{64}\.mp3|download-[a-z0-9_]+\.part")


class CachedAudioBackend:
    def __init__(self, backend: TrackBackend, directory: Path) -> None:
        self._backend = backend
        self._directory = directory
        self._lock = threading.Lock()
        self._downloads: dict[Path, Future[bool]] = {}
        self._next_cleanup = float("-inf")

    def restore(self, destination: Path, track: Track) -> bool:
        path = self._path(track)
        try:
            stat = path.stat()
            if stat.st_size == 0 or stat.st_mtime <= time.time() - _RETENTION_SECONDS:
                return False
            shutil.copyfile(path, destination)
        except FileNotFoundError:
            return False
        except OSError as exc:
            log.warning("Не удалось прочитать локальный аудиокэш: %s", exc)
            return False
        log.info("MP3 взят из локального кэша: %s", track.display_name)
        return True

    def create(self, destination: Path, track: Track) -> bool:
        path = self._path(track)
        with self._lock:
            existing = self._downloads.get(path)
            if existing is None:
                current: Future[bool] = Future()
                self._downloads[path] = current
        if existing is not None:
            return existing.result() and self.restore(destination, track)

        cached = False
        try:
            if self.restore(destination, track):
                cached = True
                return True
            if not self._backend.create(destination, track):
                return False
            cached = self._store(destination, path)
            if cached:
                log.info("MP3 сохранён в локальный кэш: %s", track.display_name)
            return True
        finally:
            with self._lock:
                current.set_result(cached)
                del self._downloads[path]

    def prune(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next_cleanup:
                return
            self._next_cleanup = now + 3600

        cutoff = time.time() - _RETENTION_SECONDS
        try:
            for path in self._directory.iterdir():
                if not _CACHE_FILE.fullmatch(path.name):
                    continue
                try:
                    with self._lock:
                        if path not in self._downloads and path.stat().st_mtime <= cutoff:
                            path.unlink()
                except FileNotFoundError:
                    continue
                except OSError as exc:
                    log.warning("Не удалось удалить устаревший файл аудиокэша: %s", exc)
        except FileNotFoundError:
            pass
        except OSError as exc:
            log.warning("Не удалось проверить локальный аудиокэш: %s", exc)

    def _path(self, track: Track) -> Path:
        identity = json.dumps(track.identity).encode("ascii")
        return self._directory / f"{hashlib.sha256(identity).hexdigest()}.mp3"

    def _store(self, source: Path, path: Path) -> bool:
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            descriptor, name = tempfile.mkstemp(
                prefix="download-", suffix=".part", dir=self._directory
            )
            os.close(descriptor)
            temporary = Path(name)
            try:
                shutil.copyfile(source, temporary)
                if temporary.stat().st_size == 0:
                    return False
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)
        except OSError as exc:
            log.warning("Не удалось записать MP3 в локальный аудиокэш: %s", exc)
            return False
        return True
