import os
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock

from yt_music_telegram_sync.audio_cache import CachedAudioBackend
from yt_music_telegram_sync.models import Track


class AudioCacheTests(unittest.TestCase):
    def test_reuses_file_across_restarts_and_expires_it(self) -> None:
        track = Track("Title", "Artist", album="First", mbid="first")
        repeat = Track(" title  ", "ARTIST", album="Second", mbid="second")
        download = Mock()

        def write_audio(destination: Path, _track: Track) -> bool:
            destination.write_bytes(b"real audio")
            return True

        download.create.side_effect = write_audio
        with TemporaryDirectory() as directory:
            root = Path(directory)
            destination = root / "output.mp3"
            cache_path = root / "cache"
            self.assertTrue(CachedAudioBackend(download, cache_path).create(destination, track))
            cache = CachedAudioBackend(download, cache_path)
            self.assertTrue(cache.create(destination, repeat))
            self.assertEqual(destination.read_bytes(), b"real audio")
            download.create.assert_called_once_with(destination, track)

            stored = next(cache_path.glob("*.mp3"))
            expired = time.time() - 31 * 24 * 60 * 60
            os.utime(stored, (expired, expired))
            unrelated = cache_path / "unrelated.mp3"
            unrelated.write_bytes(b"unrelated")
            os.utime(unrelated, (expired, expired))
            self.assertFalse(cache.restore(destination, track))
            cache.prune()
            self.assertFalse(stored.exists())
            self.assertTrue(unrelated.exists())

    def test_simultaneous_requests_share_one_download(self) -> None:
        started = Event()
        release = Event()
        download = Mock()
        track = Track("Title", "Artist")

        def write_audio(destination: Path, _track: Track) -> bool:
            started.set()
            if not release.wait(5):
                raise TimeoutError("test did not release download")
            destination.write_bytes(b"real audio")
            return True

        download.create.side_effect = write_audio
        with TemporaryDirectory() as directory, ThreadPoolExecutor(2) as pool:
            root = Path(directory)
            cache = CachedAudioBackend(download, root / "cache")
            first = root / "first.mp3"
            second = root / "second.mp3"
            first_result = pool.submit(cache.create, first, track)
            self.assertTrue(started.wait(5))
            second_result = pool.submit(cache.create, second, track)
            release.set()
            self.assertTrue(first_result.result(timeout=5))
            self.assertTrue(second_result.result(timeout=5))
            self.assertEqual(first.read_bytes(), second.read_bytes())
            download.create.assert_called_once_with(first, track)

    def test_failed_download_is_not_cached(self) -> None:
        track = Track("Title", "Artist")
        download = Mock()

        def write_partial(destination: Path, _track: Track) -> bool:
            destination.write_bytes(b"incomplete audio")
            return False

        download.create.side_effect = write_partial
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cache = CachedAudioBackend(download, root / "cache")
            self.assertFalse(cache.create(root / "failed.mp3", track))
            self.assertFalse(cache.restore(root / "repeat.mp3", track))
            self.assertEqual(list((root / "cache").glob("*")), [])
