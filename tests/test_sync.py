import unittest
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from yt_music_telegram_sync.audio_cache import CachedAudioBackend
from yt_music_telegram_sync.models import Track
from yt_music_telegram_sync.sync import CachedTrack, TrackSyncService
from yt_music_telegram_sync.telegram import TelegramError


class FakeBackend:
    def create(self, destination: Path, _track: Track) -> bool:
        destination.write_bytes(b"fake-mp3")
        return True


@dataclass
class FakeMessage:
    id: int


class FakeTelegram:
    def __init__(self) -> None:
        self.next_id = 1
        self.saved: list[tuple[int, bool]] = []
        self.deleted: list[int] = []
        self.unsave_failures: set[int] = set()
        self.activated_emojis: list[int] = []
        self.emoji_active = False
        self.emoji_restore_count = 0
        self.sent_to_channels: list[int] = []
        self.deleted_from_channels: list[tuple[int, int]] = []
        self.activated_channels: list[int] = []
        self.channel_active = False
        self.channel_restore_count = 0
        self.uploads: list[bytes] = []
        self.reused_documents: list[tuple[int, int]] = []

    def send_track(
        self, path: Path, _track: Track, *, personal_channel_id: int = 0
    ):
        message = FakeMessage(self.next_id)
        self.next_id += 1
        self.uploads.append(path.read_bytes())
        if personal_channel_id:
            self.sent_to_channels.append(personal_channel_id)
        return message, message.id

    def send_document(self, document, *, personal_channel_id: int):
        message = FakeMessage(self.next_id)
        self.next_id += 1
        self.sent_to_channels.append(personal_channel_id)
        self.reused_documents.append((document, personal_channel_id))
        return message, document

    def save_music(self, document, *, unsave: bool, after=None) -> None:
        self.saved.append((document, unsave))
        if unsave and document in self.unsave_failures:
            raise TelegramError("temporary failure")

    def delete_message(
        self, message_id: int, *, personal_channel_id: int = 0
    ) -> None:
        self.deleted.append(message_id)
        if personal_channel_id:
            self.deleted_from_channels.append((message_id, personal_channel_id))

    def activate_playing_emoji(self, document_id: int) -> bool:
        if not self.emoji_active:
            self.activated_emojis.append(document_id)
            self.emoji_active = True
        return True

    def restore_emoji_status(self) -> None:
        if self.emoji_active:
            self.emoji_active = False
            self.emoji_restore_count += 1

    def activate_personal_channel(self, channel_id: int) -> bool:
        if not self.channel_active:
            self.activated_channels.append(channel_id)
            self.channel_active = True
        return True

    def restore_personal_channel(self) -> None:
        if self.channel_active:
            self.channel_active = False
            self.channel_restore_count += 1


class TrackSyncTests(unittest.TestCase):
    def test_restored_track_is_reused(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        track = Track("One", "Artist")
        restored = CachedTrack(track=track, message_id=50, document=500)
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=2,
            initial_entries=[restored],
        )
        try:
            service.handle_track(track)
        finally:
            service.close()
        self.assertEqual(telegram.next_id, 1)
        self.assertEqual(telegram.saved, [(500, True), (500, False)])

    def test_duplicate_is_reused_and_oldest_is_evicted(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=2,
        )
        one = Track("One", "Artist")
        two = Track("Two", "Artist")
        three = Track("Three", "Artist")
        try:
            service.handle_track(one)
            service.handle_track(two)
            service.handle_track(one)
            self.assertEqual(telegram.next_id, 3)
            service.handle_track(three)
        finally:
            service.close()
        self.assertIn(2, telegram.deleted)
        self.assertNotIn(1, telegram.deleted)

    def test_idle_cleanup_removes_all_tracks_from_listening_session(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        changes: list[list[int]] = []
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=3,
            cache_changed=lambda entries: changes.append(
                [entry.message_id for entry in entries]
            ),
        )
        try:
            service.handle_track(Track("One", "Artist"))
            service.handle_track(Track("Two", "Artist"))
            service.handle_no_track(remove_when_idle=True)
        finally:
            service.close()

        self.assertIsNone(service.active_track)
        self.assertEqual(telegram.deleted, [1, 2])
        self.assertEqual(changes[-1], [])

    def test_failed_cleanup_keeps_track_for_retry(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        changes: list[list[int]] = []
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=1,
            cache_changed=lambda entries: changes.append(
                [entry.message_id for entry in entries]
            ),
        )
        try:
            service.handle_track(Track("One", "Artist"))
            telegram.unsave_failures.add(1)
            with self.assertLogs(
                "yt_music_telegram_sync.sync", level="ERROR"
            ) as captured_logs:
                with self.assertRaises(TelegramError):
                    service.clear()
            self.assertTrue(captured_logs.output)
            self.assertEqual(changes[-1], [1])
            self.assertEqual(telegram.deleted, [])

            telegram.unsave_failures.clear()
            service.clear()
        finally:
            service.close()

        self.assertEqual(telegram.deleted, [1])
        self.assertEqual(changes[-1], [])

    def test_emoji_status_follows_scrobbling_lifecycle(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=1,
            playing_emoji_id=777,
        )
        try:
            service.handle_scrobbling_active()
            service.handle_scrobbling_active()
            service.handle_no_track(remove_when_idle=False)
        finally:
            service.close()

        self.assertEqual(telegram.activated_emojis, [777])
        self.assertEqual(telegram.emoji_restore_count, 1)

    def test_personal_channel_keeps_history_and_restores_profile(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=20,
            playing_emoji_id=777,
            personal_channel_id=900,
            profile_music_enabled=False,
        )
        try:
            service.handle_scrobbling_active()
            service.handle_scrobbling_active()
            service.handle_track(Track("One", "Artist"))
            service.handle_track(Track("Two", "Artist"))
            self.assertEqual(telegram.deleted_from_channels, [])
            service.handle_no_track(remove_when_idle=False)
        finally:
            service.close()

        self.assertEqual(telegram.activated_channels, [900])
        self.assertEqual(telegram.channel_restore_count, 1)
        self.assertEqual(telegram.sent_to_channels, [900, 900])
        self.assertEqual(
            telegram.deleted_from_channels,
            [(1, 900), (2, 900)],
        )
        self.assertEqual(telegram.saved, [])
        self.assertEqual(telegram.activated_emojis, [777])
        self.assertEqual(telegram.emoji_restore_count, 1)

    def test_personal_channel_history_evicts_oldest_post_at_limit(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=2,
            personal_channel_id=900,
            profile_music_enabled=False,
        )
        try:
            service.handle_track(Track("One", "Artist"))
            service.handle_track(Track("Two", "Artist"))
            self.assertEqual(telegram.deleted_from_channels, [])

            service.handle_track(Track("Three", "Artist"))
            self.assertEqual(telegram.deleted_from_channels, [(1, 900)])
        finally:
            service.close()

        self.assertEqual(
            telegram.deleted_from_channels,
            [(1, 900), (2, 900), (3, 900)],
        )

    def test_repeated_channel_track_moves_to_end_without_redownload(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=2,
            personal_channel_id=900,
            profile_music_enabled=False,
        )
        try:
            one = Track("One", "Artist")
            service.handle_track(one)
            service.handle_track(Track("Two", "Artist"))
            service.handle_track(one)

            self.assertEqual(telegram.sent_to_channels, [900, 900, 900])
            self.assertEqual(telegram.deleted_from_channels, [(1, 900)])
            self.assertEqual(telegram.next_id, 4)
        finally:
            service.close()

        self.assertEqual(
            telegram.deleted_from_channels,
            [(1, 900), (2, 900), (3, 900)],
        )

    def test_personal_channel_post_is_removed_on_close(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=20,
            personal_channel_id=900,
            profile_music_enabled=False,
        )
        service.handle_scrobbling_active()
        service.handle_track(Track("One", "Artist"))

        service.close()

        self.assertEqual(telegram.deleted_from_channels, [(1, 900)])
        self.assertEqual(telegram.channel_restore_count, 1)

    def test_combined_mode_keeps_profile_music_and_clears_channel_post(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=3,
            playing_emoji_id=777,
            personal_channel_id=900,
            profile_music_enabled=True,
        )
        try:
            service.handle_scrobbling_active()
            one = Track("One", "Artist")
            service.handle_track(one)
            service.handle_track(Track("Two", "Artist"))
            self.assertEqual(telegram.deleted_from_channels, [])
            service.handle_track(one)
            service.handle_no_track(remove_when_idle=False)
        finally:
            service.close()

        self.assertEqual(telegram.sent_to_channels, [900, 900, 900])
        self.assertEqual(len(telegram.uploads), 2)
        self.assertEqual(telegram.reused_documents, [(1, 900), (3, 900), (1, 900)])
        self.assertEqual(
            telegram.deleted_from_channels,
            [(2, 900), (4, 900), (5, 900)],
        )
        self.assertEqual(
            telegram.saved,
            [(1, False), (3, False), (1, True), (1, False)],
        )
        self.assertEqual(telegram.activated_emojis, [777])
        self.assertEqual(telegram.emoji_restore_count, 1)
        self.assertEqual(telegram.channel_restore_count, 1)

    def test_combined_mode_replaces_profile_and_current_channel_post(self) -> None:
        telegram = FakeTelegram()
        telegram.next_id = 3
        backend = FakeBackend()
        track = Track("One", "Artist")
        entry = CachedTrack(
            track=track,
            message_id=1,
            document=1,
            channel_message_id=2,
        )
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=3,
            personal_channel_id=900,
            profile_music_enabled=True,
            initial_entries=[entry],
        )
        try:
            with TemporaryDirectory() as directory:
                replacement = Path(directory) / "replacement.mp3"
                replacement.write_bytes(b"replacement")
                entry.replacement_path = replacement
                service._apply_replacement(entry)

            self.assertEqual(entry.message_id, 3)
            self.assertEqual(entry.channel_message_id, 4)
            self.assertEqual(telegram.uploads, [b"replacement"])
            self.assertEqual(telegram.reused_documents, [(3, 900)])
            self.assertEqual(telegram.saved, [(3, False), (1, True)])
            self.assertEqual(telegram.deleted_from_channels, [(2, 900)])
            self.assertIn(1, telegram.deleted)
        finally:
            service.close()

    def test_mixed_cache_hit_skips_placeholder_and_download_after_restart(self) -> None:
        track = Track("One", "Artist")
        placeholder = Mock()

        def write_placeholder(destination: Path, _track: Track) -> bool:
            destination.write_bytes(b"placeholder")
            return True

        placeholder.create.side_effect = write_placeholder
        with TemporaryDirectory() as directory:
            cache_path = Path(directory) / "cache"
            first_telegram = FakeTelegram()
            first_audio = CachedAudioBackend(FakeBackend(), cache_path)
            first_service = TrackSyncService(
                first_telegram,  # type: ignore[arg-type]
                placeholder,
                placeholder,
                cache_size=2,
                replacement_backend=first_audio,
                cached_audio=first_audio,
            )
            try:
                first_service.handle_track(track)
                future = first_service._cache[track.identity].replacement_future
                assert future is not None
                future.result(timeout=5)
                first_service.process_ready_replacements()
            finally:
                first_service.close()

            self.assertEqual(first_telegram.uploads, [b"placeholder", b"fake-mp3"])
            telegram = FakeTelegram()
            no_download = Mock()
            audio = CachedAudioBackend(no_download, cache_path)
            service = TrackSyncService(
                telegram,  # type: ignore[arg-type]
                placeholder,
                placeholder,
                cache_size=2,
                replacement_backend=audio,
                cached_audio=audio,
                personal_channel_id=900,
            )
            try:
                service.handle_track(track)
                service.process_ready_replacements()
            finally:
                service.close()

        self.assertEqual(placeholder.create.call_count, 1)
        no_download.create.assert_not_called()
        self.assertEqual(telegram.uploads, [b"fake-mp3"])
        self.assertEqual(telegram.reused_documents, [(1, 900)])

    def test_restored_placeholder_is_replaced_from_local_cache(self) -> None:
        telegram = FakeTelegram()
        telegram.next_id = 2
        track = Track("One", "Artist")
        entry = CachedTrack(track, 1, 1, is_placeholder=True)
        backend = FakeBackend()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cache = CachedAudioBackend(backend, root / "cache")
            self.assertTrue(cache.create(root / "seed.mp3", track))
            service = TrackSyncService(
                telegram,  # type: ignore[arg-type]
                backend,
                backend,  # type: ignore[arg-type]
                cache_size=2,
                replacement_backend=cache,
                cached_audio=cache,
                personal_channel_id=900,
                initial_entries=[entry],
            )
            try:
                service.handle_track(track)
                self.assertEqual(entry.channel_message_id, 3)
            finally:
                service.close()

        self.assertFalse(entry.is_placeholder)
        self.assertEqual(telegram.uploads, [b"fake-mp3"])
        self.assertEqual(telegram.reused_documents, [(2, 900)])
        self.assertEqual(telegram.saved, [(2, False), (1, True)])

    def test_completed_replacement_is_not_blocked_by_an_earlier_download(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=3,
        )
        pending = CachedTrack(
            Track("Slow", "Artist"),
            message_id=1,
            document=1,
            replacement_sequence=0,
            replacement_state="pending",
        )
        failed = CachedTrack(
            Track("Finished", "Artist"),
            message_id=2,
            document=2,
            replacement_sequence=1,
            replacement_state="failed",
        )
        service._replacement_queue = {0: pending, 1: failed}

        try:
            service.process_ready_replacements()
        finally:
            service.close()

        self.assertEqual(failed.replacement_state, "applied")
        self.assertEqual(pending.replacement_state, "skipped")

    def test_removed_track_is_pruned_from_replacement_queue(self) -> None:
        telegram = FakeTelegram()
        backend = FakeBackend()
        service = TrackSyncService(
            telegram,  # type: ignore[arg-type]
            backend,
            backend,  # type: ignore[arg-type]
            cache_size=3,
        )
        entry = CachedTrack(
            Track("Removed", "Artist"),
            message_id=1,
            document=1,
            replacement_sequence=0,
            replacement_state="pending",
        )
        service._replacement_queue = {0: entry}

        try:
            service._remove_entry(entry)
            self.assertEqual(service._replacement_queue, {})
            self.assertEqual(entry.replacement_state, "skipped")
        finally:
            service.close()


if __name__ == "__main__":
    unittest.main()
