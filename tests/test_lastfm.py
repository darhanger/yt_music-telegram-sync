import json
import unittest

import httpx

from yt_music_telegram_sync.lastfm import LastFmClient, LastFmError


class LastFmClientTests(unittest.TestCase):
    def test_parses_now_playing_track(self) -> None:
        payload = {
            "recenttracks": {
                "track": [
                    {
                        "name": "Track",
                        "artist": {"#text": "Artist"},
                        "album": {"#text": "Album"},
                        "mbid": "track-id",
                        "url": "https://last.fm/track",
                        "image": [
                            {"#text": "https://img/small.jpg", "size": "small"},
                            {"#text": "https://img/large.jpg", "size": "large"},
                        ],
                        "@attr": {"nowplaying": "true"},
                    }
                ]
            }
        }
        client = self._client(payload)
        try:
            track = client.get_now_playing()
        finally:
            client.close()
        self.assertIsNotNone(track)
        assert track is not None
        self.assertEqual(track.title, "Track")
        self.assertEqual(track.artist, "Artist")
        self.assertEqual(track.album, "Album")
        self.assertEqual(track.cover_url, "https://img/large.jpg")

    def test_returns_none_for_completed_scrobble(self) -> None:
        payload = {
            "recenttracks": {
                "track": [
                    {
                        "name": "Track",
                        "artist": {"#text": "Artist"},
                        "album": {"#text": "Album"},
                        "@attr": {},
                    }
                ]
            }
        }
        client = self._client(payload)
        try:
            self.assertIsNone(client.get_now_playing())
        finally:
            client.close()

    def test_raises_typed_api_error(self) -> None:
        client = self._client({"error": 29, "message": "Rate limit exceeded"})
        try:
            with self.assertRaises(LastFmError) as context:
                client.get_now_playing()
        finally:
            client.close()
        self.assertEqual(context.exception.code, 29)
        self.assertTrue(context.exception.is_transient)

    def test_lastfm_remains_primary_when_it_has_no_active_track(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.host, "ws.audioscrobbler.com")
            return httpx.Response(200, json={"recenttracks": {"track": []}})

        with LastFmClient(
            "key", "last-user", librefm_username="libre-user", transport=httpx.MockTransport(handler)
        ) as client:
            self.assertIsNone(client.get_now_playing())
            self.assertEqual(client.provider, "Last.fm")

    def test_403_switches_to_librefm_for_the_rest_of_the_session(self) -> None:
        requests: list[tuple[str, str]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            params = request.url.params
            requests.append((request.url.host, params["method"]))
            if request.url.host == "ws.audioscrobbler.com":
                self.assertEqual(params["api_key"], "key")
                self.assertEqual(params["user"], "last-user")
                return httpx.Response(403, json={"error": 33, "message": "Pro required"})
            self.assertEqual(request.url.host, "libre.fm")
            self.assertNotIn("api_key", params)
            self.assertEqual(params["user"], "libre-user")
            if params["method"] == "user.getInfo":
                return httpx.Response(200, json={"user": {"name": "libre-user"}})
            track = {"name": "Track", "artist": {"#text": "Artist"}, "@attr": {"nowplaying": "true"}}
            return httpx.Response(200, json={"recenttracks": {"track": [track]}})

        with LastFmClient(
            "key", "last-user", librefm_username="libre-user", transport=httpx.MockTransport(handler)
        ) as client:
            self.assertEqual(client.get_user().username, "libre-user")
            track = client.get_now_playing()
            self.assertIsNotNone(track)
            assert track is not None
            self.assertEqual(track.display_name, "Artist — Track")
            self.assertEqual(client.provider, "Libre.fm")
        self.assertEqual(
            requests,
            [
                ("ws.audioscrobbler.com", "user.getInfo"),
                ("libre.fm", "user.getInfo"),
                ("libre.fm", "user.getRecentTracks"),
            ],
        )

    def test_other_http_errors_keep_using_lastfm(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.host, "ws.audioscrobbler.com")
            return httpx.Response(503)

        with LastFmClient(
            "key", "last-user", librefm_username="libre-user", transport=httpx.MockTransport(handler)
        ) as client, self.assertRaises(LastFmError) as context:
            client.get_now_playing()
        self.assertEqual(context.exception.http_status, 503)
        self.assertTrue(context.exception.is_transient)

    def test_403_without_librefm_username_explains_how_to_enable_fallback(self) -> None:
        client = LastFmClient(
            "key", "last-user",
            transport=httpx.MockTransport(lambda _: httpx.Response(403)), language="en",
        )
        with client, self.assertRaisesRegex(LastFmError, "Libre.fm or ListenBrainz username") as context:
            client.get_now_playing()
        self.assertFalse(context.exception.is_transient)

    def test_librefm_only_distinguishes_empty_history_from_unknown_user(self) -> None:
        error = {"error": {"#text": "Invalid resource specified", "code": "7"}}

        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.host, "libre.fm")
            self.assertNotIn("api_key", request.url.params)
            if request.url.params["method"] == "user.getInfo" and request.url.params["user"] == "new":
                return httpx.Response(200, json={"user": {"name": "new", "playcount": "0"}})
            return httpx.Response(200, json=error)

        transport = httpx.MockTransport(handler)
        with LastFmClient("", "", librefm_username="new", transport=transport) as client:
            self.assertIsNone(client.get_now_playing())
        with LastFmClient("", "", librefm_username="missing", transport=transport) as client:
            with self.assertRaisesRegex(LastFmError, "Invalid resource specified") as context:
                client.get_now_playing()
            self.assertEqual(context.exception.code, 7)
            self.assertFalse(context.exception.is_transient)

    def test_network_error_does_not_expose_api_key(self) -> None:
        secret = "private-api-key"

        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection failed", request=request)

        client = LastFmClient(secret, "user", transport=httpx.MockTransport(handler))
        try:
            with self.assertRaises(LastFmError) as context:
                client.get_now_playing()
        finally:
            client.close()
        self.assertNotIn(secret, str(context.exception))

    def test_client_generated_errors_use_selected_language(self) -> None:
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"user": {"name": ""}})

        client = LastFmClient(
            "api-key",
            "user",
            transport=httpx.MockTransport(handler),
            language="en",
        )
        try:
            with self.assertRaisesRegex(LastFmError, "empty username"):
                client.get_user()
        finally:
            client.close()

    @staticmethod
    def _client(payload: dict) -> LastFmClient:
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=json.dumps(payload).encode("utf-8"))

        return LastFmClient("api-key", "user", transport=httpx.MockTransport(handler))


if __name__ == "__main__":
    unittest.main()
