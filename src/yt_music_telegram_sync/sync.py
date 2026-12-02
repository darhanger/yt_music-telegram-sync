from __future__ import annotations

import logging
import os
import tempfile
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .audio import PlaceholderBackend, TrackBackend
from .audio_cache import CachedAudioBackend
from .config import app_temp_dir
from .localization import DEFAULT_LANGUAGE, LanguageSetting, translate
from .models import Track
from .telegram import TelegramError, TelegramManager

log = logging.getLogger(__name__)


@dataclass(slots=True)
class CachedTrack:
    track: Track
    message_id: int
    document: Any
    channel_message_id: int | None = None
    replacement_sequence: int | None = None
    replacement_state: str = "none"
    replacement_path: Path | None = None
    replacement_future: Future[None] | None = None
    is_placeholder: bool = False


class TrackSyncService:
    def __init__(
        self,
        telegram: TelegramManager,
        immediate_backend: TrackBackend,
        fallback_backend: PlaceholderBackend,
        *,
        cache_size: int,
        replacement_backend: TrackBackend | None = None,
        cached_audio: CachedAudioBackend | None = None,
        download_workers: int = 2,
        initial_entries: list[CachedTrack] | None = None,
        cache_changed: Callable[[list[CachedTrack]], None] | None = None,
        playing_emoji_id: int = 0,
        personal_channel_id: int = 0,
        profile_music_enabled: bool = True,
        language: LanguageSetting = DEFAULT_LANGUAGE,
    ) -> None:
        self._telegram = telegram
        self._immediate_backend = immediate_backend
        self._fallback_backend = fallback_backend
        self._replacement_backend = replacement_backend
        self._cached_audio = cached_audio
        self._personal_channel_id = personal_channel_id
        self._profile_music_enabled = profile_music_enabled
        self._channel_enabled = personal_channel_id > 0
        self._cache_size = cache_size
        self._cache: OrderedDict[tuple[str, ...], CachedTrack] = OrderedDict()
        self._active_identity: tuple[str, ...] | None = None
        self._replacement_queue: dict[int, CachedTrack] = {}
        self._replacement_sequence = 0
        self._lock = threading.RLock()
        self._cache_changed = cache_changed
        self._playing_emoji_id = playing_emoji_id
        self._language = language
        self._playing_emoji_active = bool(
            getattr(telegram, "playing_emoji_active", False)
        )
        self._next_emoji_attempt = 0.0
        self._personal_channel_active = bool(
            getattr(telegram, "playing_personal_channel_active", False)
        )
        self._next_personal_channel_attempt = 0.0
        if initial_entries:
            for entry in initial_entries[-self._cache_size:]:
                self._cache[entry.track.identity] = entry
        self._executor = ThreadPoolExecutor(
            max_workers=download_workers, thread_name_prefix="audio-download"
        )

    @property
    def active_track(self) -> Track | None:
        if self._active_identity is None:
            return None
        entry = self._cache.get(self._active_identity)
        return entry.track if entry else None

    def handle_track(self, track: Track) -> None:
        identity = track.identity
        entry = self._cache.get(identity)
        if entry is not None:
            self._cache.move_to_end(identity)
            self._active_identity = identity
            if entry.is_placeholder and entry.replacement_state in {"none", "applied"}:
                if self._replace_from_cache(entry):
                    return
                if entry.replacement_state == "none":
                    self._schedule_replacement(entry)
            if self._profile_music_enabled:
                self._telegram.save_music(entry.document, unsave=True)
                self._telegram.save_music(entry.document, unsave=False)
            if self._channel_enabled:
                self._repost_cached_to_channel(entry)
            self._notify_cache_changed()
            if self._profile_music_enabled:
                log.info("Трек возвращён в начало профиля: %s", track.display_name)
            return

        entry = self._create_entry(track)
        if len(self._cache) >= self._cache_size:
            try:
                self._evict_oldest()
            except Exception:
                try:
                    self._remove_entry(entry)
                except Exception:
                    log.exception(
                        "Не удалось откатить добавление трека: %s",
                        track.display_name,
                    )
                raise
        self._cache[identity] = entry
        self._active_identity = identity
        if entry.is_placeholder:
            self._schedule_replacement(entry)
        self._notify_cache_changed()
        log.info("Трек добавлен в Telegram: %s", track.display_name)

    def handle_no_track(self, remove_when_idle: bool) -> None:
        self._active_identity = None
        try:
            if not self._profile_music_enabled or remove_when_idle:
                self.clear()
            elif self._channel_enabled:
                self._clear_channel_posts()
        finally:
            self.handle_scrobbling_inactive()

    def handle_pause(self) -> None:
        try:
            if self._channel_enabled:
                self._active_identity = None
                if self._profile_music_enabled:
                    self._clear_channel_posts()
                else:
                    self.clear()
        finally:
            self.handle_scrobbling_inactive()

    def handle_scrobbling_active(self) -> None:
        now = time.monotonic()
        if (
            self._personal_channel_id > 0
            and not self._personal_channel_active
            and now >= self._next_personal_channel_attempt
        ):
            try:
                activated = self._telegram.activate_personal_channel(
                    self._personal_channel_id
                )
            except Exception:
                self._next_personal_channel_attempt = now + 60.0
                log.exception("Не удалось установить личный канал Telegram")
            else:
                if activated:
                    self._personal_channel_active = True
                    self._next_personal_channel_attempt = 0.0
                else:
                    self._next_personal_channel_attempt = now + 300.0
        if (
            self._playing_emoji_id <= 0
            or self._playing_emoji_active
            or now < self._next_emoji_attempt
        ):
            return
        try:
            activated = self._telegram.activate_playing_emoji(self._playing_emoji_id)
        except Exception:
            self._next_emoji_attempt = now + 60.0
            log.exception("Не удалось установить Telegram emoji status")
            return
        if activated:
            self._playing_emoji_active = True
            self._next_emoji_attempt = 0.0
        else:
            self._next_emoji_attempt = now + 300.0

    def handle_scrobbling_inactive(self) -> None:
        self._restore_personal_channel()
        if not self._playing_emoji_active:
            self._next_emoji_attempt = 0.0
            return
        now = time.monotonic()
        if now < self._next_emoji_attempt:
            return
        try:
            self._telegram.restore_emoji_status()
        except Exception:
            self._next_emoji_attempt = now + 60.0
            log.exception("Не удалось восстановить Telegram emoji status")
            return
        self._playing_emoji_active = False
        self._next_emoji_attempt = 0.0

    def _restore_personal_channel(self) -> None:
        if not self._personal_channel_active:
            self._next_personal_channel_attempt = 0.0
            return
        now = time.monotonic()
        if now < self._next_personal_channel_attempt:
            return
        try:
            self._telegram.restore_personal_channel()
        except Exception:
            self._next_personal_channel_attempt = now + 60.0
            log.exception("Не удалось восстановить личный канал Telegram")
            return
        self._personal_channel_active = False
        self._next_personal_channel_attempt = 0.0

    def clear(self) -> None:
        failed: list[CachedTrack] = []
        for identity, entry in list(self._cache.items()):
            try:
                self._remove_entry(entry)
            except Exception:
                failed.append(entry)
                log.exception(
                    "Не удалось удалить трек из музыки профиля: %s",
                    entry.track.display_name,
                )
            else:
                self._cache.pop(identity, None)
                if self._active_identity == identity:
                    self._active_identity = None
        self._notify_cache_changed()
        if failed:
            raise TelegramError(
                translate(
                    "sync.cleanup_failed",
                    self._language,
                    count=len(failed),
                )
            )
        log.info("Музыкальный кэш Telegram очищен")

    def process_ready_replacements(self, limit: int = 1) -> None:
        processed = 0
        while processed < limit:
            with self._lock:
                if not self._replacement_queue:
                    return
                completed = [
                    sequence
                    for sequence, queued in self._replacement_queue.items()
                    if queued.replacement_state != "pending"
                ]
                if not completed:
                    return
                sequence = min(completed)
                entry = self._replacement_queue[sequence]
                state = entry.replacement_state
                self._replacement_queue.pop(sequence, None)

            if state == "ready":
                try:
                    self._apply_replacement(entry)
                except Exception:
                    log.exception(
                        "Не удалось заменить placeholder для %s",
                        entry.track.display_name,
                    )
            self._cleanup_replacement(entry)
            entry.replacement_state = "applied"
            processed += 1

    def close(self) -> None:
        with self._lock:
            for entry in self._replacement_queue.values():
                if entry.replacement_state == "pending":
                    entry.replacement_state = "skipped"
                    if entry.replacement_future is not None:
                        entry.replacement_future.cancel()
        if self._playing_emoji_active:
            try:
                self._telegram.restore_emoji_status()
            except Exception:
                log.exception(
                    "Не удалось восстановить Telegram emoji status при завершении"
                )
            else:
                self._playing_emoji_active = False
        if self._personal_channel_active:
            try:
                self._telegram.restore_personal_channel()
            except Exception:
                log.exception(
                    "Не удалось восстановить личный канал Telegram при завершении"
                )
            else:
                self._personal_channel_active = False
        if self._channel_enabled:
            try:
                if self._profile_music_enabled:
                    self._clear_channel_posts()
                else:
                    self.clear()
            except Exception:
                log.exception("Не удалось удалить публикацию из личного канала")
        self._executor.shutdown(wait=True, cancel_futures=True)
        for entry in list(self._replacement_queue.values()):
            self._cleanup_replacement(entry)
        self._replacement_queue.clear()

    def _create_entry(self, track: Track) -> CachedTrack:
        path = _temporary_mp3_path()
        profile_message = None
        profile_document = None
        channel_message = None
        profile_saved = False
        try:
            is_placeholder = False
            cached = (
                self._replacement_backend is not None
                and self._cached_audio is not None
                and self._cached_audio.restore(path, track)
            )
            if not cached:
                is_placeholder = (
                    self._replacement_backend is not None
                    or self._immediate_backend is self._fallback_backend
                )
                if not self._immediate_backend.create(path, track):
                    self._fallback_backend.create(path, track)
                    is_placeholder = True
            if self._profile_music_enabled:
                profile_message, profile_document = self._telegram.send_track(
                    path, track
                )
                self._telegram.save_music(profile_document, unsave=False)
                profile_saved = True
                if self._channel_enabled:
                    channel_message, _ = self._telegram.send_document(
                        profile_document,
                        personal_channel_id=self._personal_channel_id,
                    )
                return CachedTrack(
                    track=track,
                    message_id=profile_message.id,
                    document=profile_document,
                    channel_message_id=(
                        channel_message.id if channel_message is not None else None
                    ),
                    is_placeholder=is_placeholder,
                )

            channel_message, channel_document = self._telegram.send_track(
                path,
                track,
                personal_channel_id=self._personal_channel_id,
            )
            return CachedTrack(
                track=track,
                message_id=channel_message.id,
                document=channel_document,
                is_placeholder=is_placeholder,
            )
        except Exception:
            if channel_message is not None:
                try:
                    self._delete_channel_message(channel_message.id)
                except Exception:
                    log.exception("Не удалось удалить незавершённую публикацию канала")
            if profile_message is not None:
                if profile_saved and profile_document is not None:
                    try:
                        self._telegram.save_music(profile_document, unsave=True)
                    except Exception:
                        log.exception("Не удалось откатить добавление музыки профиля")
                try:
                    self._delete_profile_message(profile_message.id)
                except Exception:
                    log.exception("Не удалось удалить незавершённую загрузку Telegram")
            raise
        finally:
            path.unlink(missing_ok=True)

    def _schedule_replacement(self, entry: CachedTrack) -> None:
        if self._replacement_backend is None:
            return
        with self._lock:
            sequence = self._replacement_sequence
            self._replacement_sequence += 1
            entry.replacement_sequence = sequence
            entry.replacement_state = "pending"
            self._replacement_queue[sequence] = entry
        entry.replacement_future = self._executor.submit(
            self._prepare_replacement,
            entry,
        )

    def _replace_from_cache(self, entry: CachedTrack) -> bool:
        if self._cached_audio is None:
            return False
        path = _temporary_mp3_path()
        try:
            if not self._cached_audio.restore(path, entry.track):
                return False
            entry.replacement_path = path
            self._apply_replacement(entry)
            return True
        finally:
            entry.replacement_path = None
            path.unlink(missing_ok=True)

    def _prepare_replacement(self, entry: CachedTrack) -> None:
        path = _temporary_mp3_path()
        try:
            with self._lock:
                if entry.replacement_state == "skipped":
                    path.unlink(missing_ok=True)
                    return
            assert self._replacement_backend is not None
            result = self._replacement_backend.create(path, entry.track)
            with self._lock:
                if entry.replacement_state == "skipped":
                    path.unlink(missing_ok=True)
                elif result:
                    entry.replacement_path = path
                    entry.replacement_state = "ready"
                else:
                    entry.replacement_state = "failed"
                    path.unlink(missing_ok=True)
        except Exception:
            log.exception("Ошибка фоновой загрузки %s", entry.track.display_name)
            with self._lock:
                entry.replacement_state = "failed"
            path.unlink(missing_ok=True)

    def _apply_replacement(self, entry: CachedTrack) -> None:
        current = self._cache.get(entry.track.identity)
        if current is not entry or entry.replacement_path is None:
            return
        if self._profile_music_enabled:
            self._apply_profile_replacement(entry)
        else:
            self._apply_channel_replacement(entry)
        entry.is_placeholder = False
        self._notify_cache_changed()
        log.info("Placeholder заменён аудиофайлом: %s", entry.track.display_name)

    def _apply_profile_replacement(self, entry: CachedTrack) -> None:
        assert entry.replacement_path is not None
        after = self._document_after(entry.track.identity)
        message, document = self._telegram.send_track(
            entry.replacement_path, entry.track
        )
        channel_message = None
        try:
            self._telegram.save_music(document, unsave=False, after=after)
            if self._channel_enabled and (
                entry.channel_message_id is not None or entry.track.identity == self._active_identity
            ):
                channel_message, _ = self._telegram.send_document(
                    document,
                    personal_channel_id=self._personal_channel_id,
                )
            self._telegram.save_music(entry.document, unsave=True)
        except Exception:
            if channel_message is not None:
                try:
                    self._delete_channel_message(channel_message.id)
                except Exception:
                    log.exception("Не удалось удалить незавершённую замену канала")
            try:
                self._telegram.save_music(document, unsave=True)
                self._delete_profile_message(message.id)
            except Exception:
                log.exception("Не удалось откатить замену Telegram")
            raise

        if channel_message is not None:
            try:
                if entry.channel_message_id is not None:
                    self._delete_channel_message(entry.channel_message_id)
            except Exception:
                try:
                    self._delete_channel_message(channel_message.id)
                except Exception:
                    log.exception(
                        "Не удалось откатить замену публикации в личном канале"
                    )
                log.exception("Не удалось заменить публикацию в личном канале")
            else:
                entry.channel_message_id = channel_message.id

        old_message_id = entry.message_id
        entry.message_id = message.id
        entry.document = document
        try:
            self._delete_profile_message(old_message_id)
        except Exception:
            log.exception("Не удалось удалить старый placeholder из Saved Messages")

    def _apply_channel_replacement(self, entry: CachedTrack) -> None:
        assert entry.replacement_path is not None
        message, document = self._telegram.send_track(
            entry.replacement_path,
            entry.track,
            personal_channel_id=self._personal_channel_id,
        )
        try:
            self._delete_channel_message(entry.message_id)
        except Exception:
            try:
                self._delete_channel_message(message.id)
            except Exception:
                log.exception("Не удалось откатить замену публикации в личном канале")
            raise
        entry.message_id = message.id
        entry.document = document

    def _document_after(self, identity: tuple[str, ...]) -> Any:
        keys = list(self._cache)
        try:
            index = keys.index(identity)
        except ValueError:
            return None
        if index + 1 >= len(keys):
            return None
        return self._cache[keys[index + 1]].document

    def _evict_oldest(self) -> None:
        identity, entry = next(iter(self._cache.items()))
        self._remove_entry(entry)
        self._cache.pop(identity, None)
        self._notify_cache_changed()

    def _remove_entry(self, entry: CachedTrack) -> None:
        with self._lock:
            if entry.replacement_state == "pending":
                entry.replacement_state = "skipped"
                if entry.replacement_future is not None:
                    entry.replacement_future.cancel()
            if entry.replacement_sequence is not None:
                self._replacement_queue.pop(entry.replacement_sequence, None)
            self._cleanup_replacement(entry)
        if self._profile_music_enabled:
            if entry.channel_message_id is not None:
                self._delete_channel_message(entry.channel_message_id)
                entry.channel_message_id = None
            self._telegram.save_music(entry.document, unsave=True)
            self._delete_profile_message(entry.message_id)
        else:
            self._delete_channel_message(entry.message_id)

    def _repost_cached_to_channel(self, entry: CachedTrack) -> None:
        message, _document = self._telegram.send_document(
            entry.document,
            personal_channel_id=self._personal_channel_id,
        )
        previous_message_id = (
            entry.channel_message_id
            if self._profile_music_enabled
            else entry.message_id
        )
        try:
            if previous_message_id is not None:
                self._delete_channel_message(previous_message_id)
        except Exception:
            try:
                self._delete_channel_message(message.id)
            except Exception:
                log.exception("Не удалось откатить повторную публикацию в канале")
            raise
        if self._profile_music_enabled:
            entry.channel_message_id = message.id
        else:
            entry.message_id = message.id
            entry.document = _document

    def _clear_channel_posts(self, *, exclude: CachedTrack | None = None) -> None:
        failed: list[CachedTrack] = []
        for entry in self._cache.values():
            if entry is exclude or entry.channel_message_id is None:
                continue
            try:
                self._delete_channel_message(entry.channel_message_id)
            except Exception:
                failed.append(entry)
                log.exception(
                    "Не удалось удалить публикацию из личного канала: %s",
                    entry.track.display_name,
                )
            else:
                entry.channel_message_id = None
        self._notify_cache_changed()
        if failed:
            raise TelegramError(
                translate("sync.cleanup_failed", self._language, count=len(failed))
            )

    def _delete_profile_message(self, message_id: int) -> None:
        self._telegram.delete_message(message_id)

    def _delete_channel_message(self, message_id: int) -> None:
        self._telegram.delete_message(
            message_id,
            personal_channel_id=self._personal_channel_id,
        )

    @staticmethod
    def _cleanup_replacement(entry: CachedTrack) -> None:
        if entry.replacement_path is not None:
            entry.replacement_path.unlink(missing_ok=True)
            entry.replacement_path = None
        entry.replacement_future = None

    def _notify_cache_changed(self) -> None:
        if self._cache_changed is None:
            return
        try:
            self._cache_changed(list(self._cache.values()))
        except Exception:
            log.exception("Не удалось сохранить состояние кэша")


def _temporary_mp3_path() -> Path:
    descriptor, name = tempfile.mkstemp(prefix="ytmts-", suffix=".mp3", dir=app_temp_dir())
    os.close(descriptor)
    return Path(name)
