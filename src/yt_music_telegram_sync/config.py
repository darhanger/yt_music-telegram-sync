from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from .localization import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, translate

APP_NAME = "YTMusicTelegramSync"


class ConfigurationError(ValueError):
    pass


def app_data_dir() -> Path:
    source_dir = Path(__file__).resolve().parent.parent
    if source_dir.name == "src" and (source_dir.parent / "pyproject.toml").is_file():
        return source_dir.parent / "data"

    if os.name == "nt":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
    return Path.home() / ".config" / APP_NAME


def app_temp_dir() -> Path:
    path = app_data_dir() / "tmp"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_config_path() -> Path:
    return app_data_dir() / "config.json"


def default_draft_config_path() -> Path:
    return app_data_dir() / "config.draft.json"


def default_session_path() -> Path:
    return app_data_dir() / "telegram"


def default_log_path() -> Path:
    return app_data_dir() / "logs" / "app.log"


def default_state_path() -> Path:
    return app_data_dir() / "state.json"


def validate_scrobbling_credentials(
    lastfm_username: str,
    lastfm_api_key: str,
    librefm_username: str,
    listenbrainz_username: str = "",
    *,
    language: str,
) -> None:
    has_username = bool(lastfm_username.strip())
    has_key = bool(lastfm_api_key.strip())
    has_librefm = bool(librefm_username.strip())
    has_listenbrainz = bool(listenbrainz_username.strip())
    if has_username != has_key or not (has_username or has_librefm or has_listenbrainz):
        raise ConfigurationError(translate("lastfm.credentials_required", language))


@dataclass(slots=True)
class AppConfig:
    lastfm_username: str = ""
    lastfm_api_key: str = ""
    telegram_api_id: int = 0
    telegram_api_hash: str = ""
    telegram_phone: str = ""
    poll_interval_seconds: float = 5.0
    absent_confirmations: int = 3
    cache_size: int = 20
    audio_mode: str = "placeholder"
    download_workers: int = 2
    remove_when_idle: bool = True
    telegram_output_mode: str = "profile_music"
    telegram_personal_channel_id: int = 0
    telegram_playing_emoji_enabled: bool = False
    telegram_playing_emoji_id: int = 0
    notifications_enabled: bool = True
    notification_sound_enabled: bool = True
    ui_language: str = DEFAULT_LANGUAGE
    ui_theme: str = "dark"
    librefm_username: str = ""
    listenbrainz_username: str = ""

    def validate(self) -> None:
        language = self.ui_language if self.ui_language in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE
        if self.ui_language not in SUPPORTED_LANGUAGES:
            raise ConfigurationError(translate("config.language", language))
        if self.ui_theme not in {"dark", "light", "system"}:
            raise ConfigurationError(translate("config.theme", language))
        validate_scrobbling_credentials(
            self.lastfm_username,
            self.lastfm_api_key,
            self.librefm_username,
            self.listenbrainz_username,
            language=language,
        )
        missing: list[str] = []
        if self.telegram_api_id <= 0:
            missing.append("Telegram API ID")
        if not self.telegram_api_hash.strip():
            missing.append("Telegram API hash")
        if missing:
            raise ConfigurationError(
                translate("config.missing", language, fields=", ".join(missing))
            )
        if self.poll_interval_seconds < 3:
            raise ConfigurationError(translate("config.poll_min", language))
        if not 1 <= self.absent_confirmations <= 20:
            raise ConfigurationError(translate("config.absent_range", language))
        if not 1 <= self.cache_size <= 100:
            raise ConfigurationError(translate("config.cache_range", language))
        if self.audio_mode not in {"placeholder", "mixed", "audio"}:
            raise ConfigurationError(translate("config.audio_mode", language))
        if not 1 <= self.download_workers <= 4:
            raise ConfigurationError(translate("config.workers_range", language))
        if self.telegram_output_mode not in {
            "profile_music",
            "personal_channel",
            "profile_and_channel",
        }:
            raise ConfigurationError(translate("config.output_mode", language))
        if not 0 <= self.telegram_personal_channel_id <= (1 << 63) - 1:
            raise ConfigurationError(translate("config.channel_id", language))
        if (
            self.telegram_output_mode in {"personal_channel", "profile_and_channel"}
            and self.telegram_personal_channel_id == 0
        ):
            raise ConfigurationError(translate("config.channel_required", language))
        if not 0 <= self.telegram_playing_emoji_id <= (1 << 63) - 1:
            raise ConfigurationError(translate("config.emoji_id", language))
        if self.telegram_playing_emoji_enabled and self.telegram_playing_emoji_id == 0:
            raise ConfigurationError(translate("config.emoji_required", language))

    @classmethod
    def load(cls, path: Path | None = None) -> AppConfig:
        config_path = path or default_config_path()
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ConfigurationError(
                translate("config.not_created", DEFAULT_LANGUAGE)
            ) from exc
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigurationError(
                translate("config.read_failed", DEFAULT_LANGUAGE, error=exc)
            ) from exc

        if not isinstance(raw, dict):
            raise ConfigurationError(
                translate(
                    "config.invalid",
                    DEFAULT_LANGUAGE,
                    error="the JSON root must be an object",
                )
            )

        allowed = {field.name for field in fields(cls)}
        values = {key: value for key, value in raw.items() if key in allowed}
        _migrate_emoji_enabled(raw, values)
        try:
            config = cls(**values)
            config.validate()
        except ConfigurationError:
            raise
        except (AttributeError, TypeError) as exc:
            language = str(raw.get("ui_language", DEFAULT_LANGUAGE))
            raise ConfigurationError(
                translate("config.invalid", language, error=exc)
            ) from exc
        return config

    def save(self, path: Path | None = None) -> None:
        self.validate()
        config_path = path or default_config_path()
        config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n"

        handle, temp_name = tempfile.mkstemp(
            prefix="config-", suffix=".tmp", dir=config_path.parent
        )
        temp_path = Path(temp_name)
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, config_path)
        finally:
            temp_path.unlink(missing_ok=True)


def load_partial(path: Path | None = None) -> AppConfig:
    config_path = path or default_config_path()
    try:
        raw: Any = json.loads(config_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return AppConfig()
    if not isinstance(raw, dict):
        return AppConfig()
    allowed = {field.name for field in fields(AppConfig)}
    values = {key: value for key, value in raw.items() if key in allowed}
    _migrate_emoji_enabled(raw, values)
    try:
        return AppConfig(**values)
    except TypeError:
        return AppConfig()


def _migrate_emoji_enabled(raw: dict[str, Any], values: dict[str, Any]) -> None:
    if "telegram_playing_emoji_enabled" not in raw:
        values["telegram_playing_emoji_enabled"] = bool(
            raw.get("telegram_playing_emoji_id", 0)
        )
