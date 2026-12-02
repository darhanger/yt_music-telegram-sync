from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_WHITESPACE_RE = re.compile(r"\s+")


class PlaybackError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        http_status: int | None = None,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(message)
        self.http_status = http_status
        self.retry_after_seconds = retry_after_seconds

    @property
    def is_transient(self) -> bool:
        status = self.http_status
        return (
            self.retry_after_seconds is not None
            or status is None
            or status >= 500
            or status in {408, 429}
        )


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold().strip()
    return _WHITESPACE_RE.sub(" ", normalized)


@dataclass(frozen=True, slots=True)
class Track:
    title: str
    artist: str
    album: str = ""
    cover_url: str = ""
    lastfm_url: str = ""
    mbid: str = ""

    @property
    def identity(self) -> tuple[str, ...]:
        # Providers may report different albums or MBIDs for the same song.
        return (
            "metadata",
            _normalize(self.artist),
            _normalize(self.title),
        )

    @property
    def display_name(self) -> str:
        return f"{self.artist} — {self.title}"
