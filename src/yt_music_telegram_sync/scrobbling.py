from __future__ import annotations

import logging
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import partial
from queue import Empty, SimpleQueue
from time import monotonic
from typing import Self

from .config import AppConfig
from .lastfm import LastFmClient, LastFmError
from .listenbrainz import ListenBrainzClient
from .localization import translate
from .models import PlaybackError, Track

log = logging.getLogger(__name__)
_FORBIDDEN_RETRY_SECONDS = 60.0


@dataclass(slots=True)
class _Source:
    client: LastFmClient | ListenBrainzClient
    pending: bool = False
    error: PlaybackError | None = None
    retry_at: float | None = None
    superseded: deque[tuple[str, ...]] = field(default_factory=lambda: deque(maxlen=20))

    def can_poll(self, now: float) -> bool:
        if self.retry_at is not None:
            return now >= self.retry_at
        return self.error is None or self.error.is_transient


class ScrobbleClient:
    def __init__(self, config: AppConfig) -> None:
        self._language = lambda: config.ui_language
        self._resources = ExitStack()
        self._primary: LastFmClient | None = None
        self._alternatives: list[_Source] = []
        self._reported_source: LastFmClient | ListenBrainzClient | None = None
        self._active_track: Track | None = None
        self._completed: SimpleQueue[tuple[_Source, Future[Track | None]]] = SimpleQueue()
        if config.lastfm_username.strip() and config.lastfm_api_key.strip():
            self._primary = self._resources.enter_context(
                LastFmClient(config.lastfm_api_key, config.lastfm_username, language=self._language)
            )
        timeout = min(4.0, config.poll_interval_seconds)
        if config.librefm_username.strip():
            client = self._resources.enter_context(
                LastFmClient(
                    "",
                    "",
                    librefm_username=config.librefm_username,
                    timeout_seconds=timeout,
                    language=self._language,
                )
            )
            self._alternatives.append(_Source(client))
        if config.listenbrainz_username.strip():
            listenbrainz = ListenBrainzClient(
                config.listenbrainz_username, timeout_seconds=timeout, language=self._language
            )
            self._resources.callback(listenbrainz.close)
            self._alternatives.append(_Source(listenbrainz))
        self._executor = self._resources.enter_context(
            ThreadPoolExecutor(
                max_workers=max(1, len(self._alternatives)), thread_name_prefix="now-playing"
            )
        )

    @property
    def provider(self) -> str:
        if self._reported_source is not None:
            return self._reported_source.provider
        if self._primary is not None:
            return self._primary.provider
        return " / ".join(source.client.provider for source in self._alternatives)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._resources.close()

    def check_connection(self) -> tuple[str, Track | None]:
        primary_username = ""
        if self._primary is not None:
            self._reported_source = self._primary
            try:
                primary_username = self._primary.get_user().username
            except LastFmError as exc:
                if not self._switch_from_lastfm(exc):
                    raise
        track = self.get_now_playing()
        client = self._reported_source
        if isinstance(client, LastFmClient):
            username = primary_username if client is self._primary else client.get_user().username
        elif client is not None:
            username = client.username
        else:
            raise PlaybackError(translate("lastfm.credentials_required", self._language))
        return username, track

    def get_now_playing(self) -> Track | None:
        if self._primary is not None:
            self._reported_source = self._primary
            try:
                track = self._primary.get_now_playing()
                if track is not None:
                    self._active_track = track
                return track
            except LastFmError as exc:
                if not self._switch_from_lastfm(exc):
                    raise
        return self._poll_alternatives()

    def reset_playback(self) -> None:
        self._active_track = None

    def _switch_from_lastfm(self, error: LastFmError) -> bool:
        if error.http_status != 403 or not self._alternatives:
            return False
        self._primary = None
        self._reported_source = None
        log.warning(
            "%s", translate("lastfm.fallback_sources", self._language, sources=self.provider)
        )
        return True

    def _enqueue_result(self, source: _Source, future: Future[Track | None]) -> None:
        self._completed.put((source, future))

    def _consume_result(self, source: _Source, future: Future[Track | None]) -> Track | None:
        source.pending = False
        previous_error = source.error
        source.error = None
        source.retry_at = None
        try:
            return future.result()
        except PlaybackError as exc:
            source.error = exc
            if exc.http_status == 403:
                source.retry_at = monotonic() + _FORBIDDEN_RETRY_SECONDS
            if previous_error is None or str(previous_error) != str(exc):
                log.warning(
                    "%s",
                    translate(
                        "lastfm.error",
                        self._language,
                        provider=source.client.provider,
                        error=exc,
                    ),
                )
            return None

    def _poll_alternatives(self) -> Track | None:
        # A late response can sit here while Telegram uploads the selected track.
        # Ask again if that response has already completed before this poll.
        while True:
            try:
                source, future = self._completed.get_nowait()
            except Empty:
                break
            self._consume_result(source, future)

        now = monotonic()
        eligible = [source for source in self._alternatives if source.can_poll(now)]
        for source in eligible:
            if not source.pending:
                source.pending = True
                future = self._executor.submit(source.client.get_now_playing)
                future.add_done_callback(partial(self._enqueue_result, source))

        matching = False
        saw_superseded = False
        idle: _Source | None = None
        for _ in eligible:
            source, future = self._completed.get()
            track = self._consume_result(source, future)
            if source.error is not None:
                continue
            if track is None:
                if self._active_track is None:
                    source.superseded.clear()
                idle = source
            elif self._active_track is not None and track.identity == self._active_track.identity:
                source.superseded.clear()
                matching = True
            elif track.identity not in source.superseded:
                self._accept(source, track)
                return track
            else:
                saw_superseded = True

        if matching:
            return self._active_track
        if idle is not None:
            self._reported_source = idle.client
            return None
        if saw_superseded:
            return self._active_track
        errors = [
            (source, error) for source in self._alternatives if (error := source.error) is not None
        ]
        if errors:
            source, error = min(
                errors,
                key=lambda pair: (
                    pair[0].retry_at or (0.0 if pair[1].is_transient else float("inf"))
                ),
            )
            self._reported_source = source.client
            if source.retry_at is not None:
                raise PlaybackError(
                    str(error),
                    http_status=error.http_status,
                    retry_after_seconds=max(0.0, source.retry_at - monotonic()),
                )
            raise error
        raise PlaybackError(translate("lastfm.credentials_required", self._language))

    def _accept(self, source: _Source, track: Track) -> None:
        # Until another service catches up, ignore the tracks we already replaced.
        if self._active_track is not None:
            for other in self._alternatives:
                if other is not source:
                    other.superseded.append(self._active_track.identity)
        source.superseded.clear()
        self._active_track = track
        self._reported_source = source.client
        log.info(
            "%s",
            translate(
                "scrobbling.new_track",
                self._language,
                provider=source.client.provider,
                track=track.display_name,
            ),
        )
