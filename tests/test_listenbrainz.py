import unittest
from unittest.mock import patch

import httpx

from yt_music_telegram_sync.listenbrainz import ListenBrainzClient
from yt_music_telegram_sync.models import PlaybackError, Track


class ListenBrainzClientTests(unittest.TestCase):
    def test_reads_current_track_without_a_token(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.host, "api.listenbrainz.org")
            self.assertEqual(request.url.raw_path, b"/1/user/Two%20Words/playing-now")
            self.assertNotIn("Authorization", request.headers)
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "playing_now": True,
                        "listens": [
                            {
                                "track_metadata": {
                                    "artist_name": "Artist",
                                    "track_name": "Song",
                                    "release_name": "Album",
                                }
                            }
                        ],
                    }
                },
            )

        client = ListenBrainzClient("Two Words", transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        self.assertEqual(client.get_now_playing(), Track("Song", "Artist", album="Album"))

    def test_returns_none_for_an_idle_account(self) -> None:
        transport = httpx.MockTransport(
            lambda _: httpx.Response(200, json={"payload": {"playing_now": True, "listens": []}})
        )
        client = ListenBrainzClient("username", transport=transport)
        self.addCleanup(client.close)
        self.assertIsNone(client.get_now_playing())

    def test_honors_server_rate_limit_without_repeating_http_requests(self) -> None:
        calls = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(429, headers={"X-RateLimit-Reset-In": "6"})

        client = ListenBrainzClient("username", transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        with patch("yt_music_telegram_sync.listenbrainz.time.monotonic", return_value=100.0) as now:
            with self.assertRaises(PlaybackError) as context:
                client.get_now_playing()
            self.assertEqual(context.exception.http_status, 429)
            now.return_value = 105.0
            with self.assertRaises(PlaybackError):
                client.get_now_playing()
            self.assertEqual(calls, 1)
            now.return_value = 106.0
            with self.assertRaises(PlaybackError):
                client.get_now_playing()
            self.assertEqual(calls, 2)


if __name__ == "__main__":
    unittest.main()
