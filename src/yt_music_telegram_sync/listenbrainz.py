from __future__ import annotations

import time
from urllib.parse import quote

import httpx

from . import __version__
from .localization import DEFAULT_LANGUAGE, LanguageSetting, translate
from .models import PlaybackError, Track

_USER_AGENT = (
    f"YTMusicTelegramSync/{__version__} ( https://github.com/darhanger/yt_music-telegram-sync )"
)


class ListenBrainzClient:
    provider = "ListenBrainz"

    def __init__(
        self,
        username: str,
        *,
        timeout_seconds: float = 4.0,
        transport: httpx.BaseTransport | None = None,
        language: LanguageSetting = DEFAULT_LANGUAGE,
    ) -> None:
        self.username = username.strip()
        self._language = language
        self._next_request = 0.0
        self._client = httpx.Client(
            base_url="https://api.listenbrainz.org/1/",
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout_seconds,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def get_now_playing(self) -> Track | None:
        if time.monotonic() < self._next_request:
            raise self._http_error(429)
        self._next_request = time.monotonic() + 1.0
        try:
            response = self._client.get(f"user/{quote(self.username, safe='')}/playing-now")
        except httpx.RequestError as exc:
            raise PlaybackError(
                translate("lastfm.network_error", self._language, error_type=type(exc).__name__)
            ) from None
        if response.status_code == 429 or response.headers.get("X-RateLimit-Remaining") == "0":
            reset = response.headers.get("X-RateLimit-Reset-In") or response.headers.get(
                "Retry-After"
            )
            seconds = (
                int(reset) if reset is not None and reset.isascii() and reset.isdecimal() else 10
            )
            self._next_request = max(self._next_request, time.monotonic() + max(1, seconds))
        if not response.is_success:
            raise self._http_error(response.status_code)
        try:
            data = response.json()
        except ValueError:
            raise PlaybackError(translate("lastfm.invalid_json", self._language)) from None
        payload = data.get("payload") if isinstance(data, dict) else None
        if not isinstance(payload, dict) or not isinstance(payload.get("listens"), list):
            raise PlaybackError(translate("lastfm.unexpected_response", self._language))
        listens = payload["listens"]
        if payload.get("playing_now") is not True or not listens:
            return None
        metadata = listens[0].get("track_metadata") if isinstance(listens[0], dict) else None
        if not isinstance(metadata, dict):
            raise PlaybackError(translate("lastfm.unexpected_response", self._language))
        title = _text(metadata.get("track_name"))
        artist = _text(metadata.get("artist_name"))
        if not title or not artist:
            raise PlaybackError(translate("lastfm.track_metadata_missing", self._language))
        return Track(title=title, artist=artist, album=_text(metadata.get("release_name")))

    def _http_error(self, status: int) -> PlaybackError:
        return PlaybackError(
            translate("lastfm.http_error", self._language, status=status), http_status=status
        )


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""
