import unittest
from threading import Event
from unittest.mock import MagicMock, Mock, patch

from yt_music_telegram_sync.config import AppConfig
from yt_music_telegram_sync.lastfm import LastFmError
from yt_music_telegram_sync.models import PlaybackError, Track
from yt_music_telegram_sync.scrobbling import ScrobbleClient


class ScrobbleClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = AppConfig(librefm_username="libre", listenbrainz_username="brainz")
        self.libre = MagicMock(provider="Libre.fm")
        self.libre.__enter__.return_value = self.libre
        self.brainz = Mock(provider="ListenBrainz")
        fm_factory = self.enterContext(patch("yt_music_telegram_sync.scrobbling.LastFmClient"))
        self.primary = MagicMock(provider="Last.fm")
        self.primary.__enter__.return_value = self.primary
        fm_factory.side_effect = lambda api_key, *_args, **_kwargs: (
            self.primary if api_key else self.libre
        )
        self.enterContext(
            patch("yt_music_telegram_sync.scrobbling.ListenBrainzClient", return_value=self.brainz)
        )

    def test_uses_first_new_track_and_waits_for_slower_source_to_catch_up(self) -> None:
        old_track = Track("Previous", "Artist")
        new_track = Track("Next", "Artist", album="ListenBrainz album")
        release_brainz = Event()
        release_libre = Event()
        next_brainz_track: Track | None = old_track
        wait_for_libre = False

        def fetch_brainz() -> Track | None:
            track = next_brainz_track
            self.assertTrue(release_brainz.wait(3), "Libre.fm should publish without waiting")
            return track

        def fetch_libre() -> Track:
            if wait_for_libre:
                self.assertTrue(
                    release_libre.wait(3), "ListenBrainz should publish without waiting"
                )
            return old_track

        self.brainz.get_now_playing.side_effect = fetch_brainz
        self.libre.get_now_playing.side_effect = fetch_libre
        with ScrobbleClient(self.config) as client:
            try:
                self.assertEqual(client.get_now_playing(), old_track)
                self.assertEqual(client.provider, "Libre.fm")
                release_brainz.set()
                self.assertEqual(client.get_now_playing(), old_track)
                wait_for_libre = True
                next_brainz_track = new_track
                self.assertEqual(client.get_now_playing(), new_track)
                self.assertEqual(client.provider, "ListenBrainz")
                release_libre.set()
                self.assertEqual(client.get_now_playing(), new_track)
                next_brainz_track = None
                self.assertIsNone(client.get_now_playing())
                client.reset_playback()
                self.assertIsNone(client.get_now_playing())
            finally:
                release_brainz.set()
                release_libre.set()

    def test_lastfm_stays_primary_until_forbidden_then_races_both_sources(self) -> None:
        self.config.lastfm_username = "last"
        self.config.lastfm_api_key = "key"
        self.primary.get_now_playing.side_effect = [
            None,
            LastFmError("Pro required", http_status=403),
        ]
        self.libre.get_now_playing.return_value = None
        track = Track("New", "Artist")
        self.brainz.get_now_playing.return_value = track

        with ScrobbleClient(self.config) as client:
            self.assertIsNone(client.get_now_playing())
            self.libre.get_now_playing.assert_not_called()
            self.brainz.get_now_playing.assert_not_called()
            self.assertEqual(client.get_now_playing(), track)
            self.assertEqual(client.provider, "ListenBrainz")
            self.assertEqual(client.get_now_playing(), track)
        self.assertEqual(self.primary.get_now_playing.call_count, 2)

    def test_one_permanent_error_does_not_prevent_the_other_source_from_retrying(self) -> None:
        self.libre.get_now_playing.side_effect = LastFmError("Invalid resource", code=7)
        track = Track("New", "Artist")
        self.brainz.get_now_playing.side_effect = [
            PlaybackError("Rate limited", http_status=429),
            track,
        ]
        with ScrobbleClient(self.config) as client:
            with self.assertRaises(PlaybackError) as context:
                client.get_now_playing()
            self.assertTrue(context.exception.is_transient)
            self.assertEqual(client.get_now_playing(), track)
        self.libre.get_now_playing.assert_called_once()

    def test_each_alternative_can_keep_playing_while_the_other_returns_403(self) -> None:
        forbidden_errors = (
            (self.libre, self.brainz, LastFmError("Forbidden", http_status=403)),
            (self.brainz, self.libre, PlaybackError("Forbidden", http_status=403)),
        )
        first = Track("First", "Artist")
        second = Track("Second", "Artist")
        third = Track("Third", "Artist")

        for blocked, healthy, error in forbidden_errors:
            with self.subTest(blocked=blocked.provider):
                self.libre.get_now_playing.reset_mock()
                self.brainz.get_now_playing.reset_mock()
                blocked.get_now_playing.side_effect = error
                healthy.get_now_playing.side_effect = None
                healthy.get_now_playing.return_value = first
                with (
                    ScrobbleClient(self.config) as client,
                    patch("yt_music_telegram_sync.scrobbling.monotonic", return_value=100.0) as now,
                ):
                    self.assertEqual(client.get_now_playing(), first)
                    self.assertEqual(client.get_now_playing(), first)
                    now.return_value = 130.0
                    healthy.get_now_playing.return_value = second
                    self.assertEqual(client.get_now_playing(), second)
                    self.assertEqual(client.provider, healthy.provider)
                    blocked.get_now_playing.assert_called_once()

                    now.return_value = 160.0
                    blocked.get_now_playing.side_effect = None
                    blocked.get_now_playing.return_value = third
                    self.assertEqual(client.get_now_playing(), third)
                    self.assertEqual(client.provider, blocked.provider)

    def test_two_403_responses_are_retried_without_reporting_idle(self) -> None:
        self.libre.get_now_playing.side_effect = LastFmError("Forbidden", http_status=403)
        self.brainz.get_now_playing.side_effect = PlaybackError("Forbidden", http_status=403)
        with (
            ScrobbleClient(self.config) as client,
            patch("yt_music_telegram_sync.scrobbling.monotonic", return_value=100.0) as now,
        ):
            with self.assertRaises(PlaybackError) as context:
                client.get_now_playing()
            self.assertTrue(context.exception.is_transient)
            self.assertEqual(context.exception.http_status, 403)
            self.assertEqual(context.exception.retry_after_seconds, 60.0)

            now.return_value = 140.0
            with self.assertRaises(PlaybackError) as context:
                client.get_now_playing()
            self.assertEqual(context.exception.retry_after_seconds, 20.0)
            self.libre.get_now_playing.assert_called_once()
            self.brainz.get_now_playing.assert_called_once()

            now.return_value = 160.0
            self.brainz.get_now_playing.side_effect = None
            self.brainz.get_now_playing.return_value = Track("Recovered", "Artist")
            self.assertEqual(client.get_now_playing(), self.brainz.get_now_playing.return_value)

    def test_stale_response_from_healthy_source_can_be_followed_by_a_new_track(self) -> None:
        previous = Track("Previous", "Artist")
        current = Track("Current", "Artist")
        upcoming = Track("Upcoming", "Artist")
        self.libre.get_now_playing.return_value = previous
        self.brainz.get_now_playing.return_value = None
        with ScrobbleClient(self.config) as client:
            self.assertEqual(client.get_now_playing(), previous)
            self.assertEqual(client.get_now_playing(), previous)
            self.brainz.get_now_playing.return_value = current
            self.assertEqual(client.get_now_playing(), current)
            self.brainz.get_now_playing.side_effect = PlaybackError("Forbidden", http_status=403)
            self.assertEqual(client.get_now_playing(), current)
            self.libre.get_now_playing.return_value = upcoming
            self.assertEqual(client.get_now_playing(), upcoming)


if __name__ == "__main__":
    unittest.main()
