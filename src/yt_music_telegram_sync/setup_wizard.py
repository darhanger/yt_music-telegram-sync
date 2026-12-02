"""Qt Designer setup dialog. Edit the layout in assets/setup_wizard.ui."""

from __future__ import annotations

import logging
import sys
import webbrowser
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QEvent,
    QFile,
    QLocale,
    QObject,
    QRegularExpression,
    QSignalBlocker,
    QSize,
    Qt,
    QThreadPool,
    Signal,
)
from PySide6.QtGui import (
    QDoubleValidator,
    QIntValidator,
    QKeySequence,
    QRegularExpressionValidator,
    QShortcut,
)
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QWidget,
)

from . import __version__
from .config import (
    AppConfig,
    ConfigurationError,
    default_config_path,
    default_draft_config_path,
    default_session_path,
    load_partial,
    validate_scrobbling_credentials,
)
from .localization import LANGUAGE_LABELS, normalize_language, translate
from .models import PlaybackError, Track
from .scrobbling import ScrobbleClient
from .setup_backend import (
    _run_async,
    _telegram_capture_personal_channel,
    _telegram_capture_playing_emoji,
    _telegram_is_authorized,
    _telegram_send_code,
    _telegram_sign_in,
)
from .theme import (
    ASSETS,
    NavigationDelegate,
    ToggleSwitch,
    app_theme,
    qt_application,
    set_qt_language,
    set_status_tone,
)
from .ui_jobs import UiJob

LASTFM_API_ACCOUNT_URL = "https://www.last.fm/api/account/create"
WEB_SCROBBLER_URL = "https://webscrobbler.com/"
log = logging.getLogger(__name__)


class SetupWizard(QObject):
    _prompt_requested = Signal(object, object)

    def __init__(self, config_path: Path | None = None) -> None:
        super().__init__()
        self._app = qt_application()
        self._theme = app_theme(self._app)
        self.config_path = config_path or default_config_path()
        self.session_path = default_session_path()
        config = load_partial(
            self.config_path if self.config_path.is_file() else default_draft_config_path()
        )
        self.saved = False
        self._done = False
        self._phone_code_hash: str | None = None
        self._status_state = "info"
        self._job: UiJob | None = None
        self._on_success: Callable[[Any], None] | None = None
        self._on_error: Callable[[Exception], None] | None = None
        self._close_pending: str | None = None
        self._compact: bool | None = None
        self._prompt_requested.connect(self._answer_prompt, Qt.ConnectionType.QueuedConnection)

        ui_file = QFile(str(ASSETS / "setup_wizard.ui"))
        if not ui_file.open(QFile.OpenModeFlag.ReadOnly):
            raise OSError(ui_file.errorString())
        loader = QUiLoader()
        loader.registerCustomWidget(ToggleSwitch)
        try:
            loaded = loader.load(ui_file)
        finally:
            ui_file.close()
        if not isinstance(loaded, QDialog):
            raise RuntimeError("Не удалось загрузить assets/setup_wizard.ui")
        self.root = loaded
        self.root.installEventFilter(self)
        self._widget("statusLabel", QLabel).setTextFormat(Qt.TextFormat.PlainText)
        self.root.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.root.setMinimumSize(600, 360)
        self._navigation = self._widget("navigation", QListWidget)
        self._navigation.setIconSize(QSize(18, 18))
        self._navigation.setItemDelegate(NavigationDelegate(self._navigation))
        self._pages = self._widget("pages", QStackedWidget)
        for _ in range(self._pages.count()):
            nav_item = QListWidgetItem(self._navigation)
            nav_item.setSizeHint(QSize(0, 36))
        self._navigation.currentRowChanged.connect(self._pages.setCurrentIndex)
        self._navigation.currentRowChanged.connect(self._refresh_navigation_icons)
        self._navigation.setCurrentRow(0)
        self._widget("versionLabel", QLabel).setText(f"v{__version__}")

        self.language_combo = self._widget("languageCombo", QComboBox)
        for code, label in LANGUAGE_LABELS.items():
            self.language_combo.addItem(label, code)
        self.language_combo.setCurrentIndex(
            self.language_combo.findData(normalize_language(config.ui_language))
        )
        self.theme_combo = self._widget("themeCombo", QComboBox)
        for mode in ("dark", "light", "system"):
            self.theme_combo.addItem("", mode)
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(config.ui_theme)))
        self._set_text("lastfmUsernameEdit", config.lastfm_username)
        self._set_text("lastfmApiKeyEdit", config.lastfm_api_key)
        self._set_text("librefmUsernameEdit", config.librefm_username)
        self._set_text("listenbrainzUsernameEdit", config.listenbrainz_username)
        self._set_text("telegramApiIdEdit", str(config.telegram_api_id or ""))
        self._set_text("telegramApiHashEdit", config.telegram_api_hash)
        self._set_text("telegramPhoneEdit", config.telegram_phone)
        self._set_text("pollIntervalEdit", str(config.poll_interval_seconds))
        self._set_text("absentConfirmationsEdit", str(config.absent_confirmations))
        self._set_text("cacheSizeEdit", str(config.cache_size))
        self._set_text("downloadWorkersEdit", str(config.download_workers))
        self._set_text("personalChannelEdit", str(config.telegram_personal_channel_id or ""))
        self._set_text("playingEmojiEdit", str(config.telegram_playing_emoji_id or ""))
        self._widget("emojiEnabledCheck", QCheckBox).setChecked(
            config.telegram_playing_emoji_enabled
        )
        self._widget("removeWhenIdleCheck", QCheckBox).setChecked(config.remove_when_idle)
        self._widget("notificationsEnabledCheck", QCheckBox).setChecked(
            config.notifications_enabled
        )
        self._widget("notificationSoundCheck", QCheckBox).setChecked(
            config.notification_sound_enabled
        )
        self.audio_mode = self._widget("audioModeCombo", QComboBox)
        for mode in ("placeholder", "mixed", "audio"):
            self.audio_mode.addItem(mode, mode)
        self.audio_mode.setCurrentIndex(self.audio_mode.findData(config.audio_mode))
        self.output_mode = self._widget("outputModeCombo", QComboBox)
        for mode in ("profile_music", "personal_channel", "profile_and_channel"):
            self.output_mode.addItem("", mode)
        self.output_mode.setCurrentIndex(self.output_mode.findData(config.telegram_output_mode))

        self.language_combo.currentIndexChanged.connect(self._change_language)
        self.theme_combo.currentIndexChanged.connect(self._apply_theme)
        self._theme.changed.connect(self._refresh_icons)
        self._set_numeric_validators()
        self._widget("showLastfmSecretsCheck", QCheckBox).toggled.connect(self._toggle_secrets)
        self._widget("showTelegramSecretsCheck", QCheckBox).toggled.connect(self._toggle_secrets)
        self.output_mode.currentIndexChanged.connect(self._update_output_controls)
        self._widget("emojiEnabledCheck", QCheckBox).toggled.connect(self._update_emoji_controls)
        self._widget("notificationsEnabledCheck", QCheckBox).toggled.connect(
            self._update_notification_controls
        )
        for name, callback in (
            ("openApiButton", self._open_api_page),
            ("openScrobblerButton", self._open_scrobbler),
            ("testLastfmButton", self._test_lastfm),
            ("sendCodeButton", self._send_telegram_code),
            ("signInButton", self._sign_in_telegram),
            ("selectChannelButton", self._select_personal_channel),
            ("selectEmojiButton", self._select_playing_emoji),
            ("saveButton", self._save),
            ("cancelButton", self._cancel),
        ):
            self._widget(name, QPushButton).clicked.connect(callback)
        QShortcut(QKeySequence("Ctrl+S"), self.root).activated.connect(self._save)
        QShortcut(QKeySequence("Escape"), self.root).activated.connect(self._cancel)
        self._apply_language()
        self._apply_theme()
        self._update_output_controls()
        self._update_notification_controls()
        self._toggle_secrets(False)
        self._set_status(self._t("status.initial"))
        screen = self.root.screen().availableGeometry()
        self.root.resize(min(960, screen.width() - 24), min(704, screen.height() - 48))
        self._update_compact_layout()
        handle = self.root.windowHandle()
        if handle is not None:
            handle.screenChanged.connect(self._refresh_icons)

    def _widget(self, name: str, cls: type[QWidget]):
        found = self.root.findChild(cls, name)
        if found is None:
            raise RuntimeError(f"В setup_wizard.ui не найден {name}")
        return found

    def _text(self, name: str) -> str:
        return self._widget(name, QLineEdit).text()

    def _set_text(self, name: str, value: str) -> None:
        self._widget(name, QLineEdit).setText(value)

    def _t(self, key: str, **values: object) -> str:
        return translate(key, self.language_combo.currentData(), **values)

    def run(self) -> bool:
        self._check_telegram_session()
        self.root.exec()
        return self.saved

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is not self.root:
            return False
        if event.type() == QEvent.Type.Resize:
            self._update_compact_layout()
        if event.type() == QEvent.Type.Close and not self._done:
            if self._job is not None:
                self._defer_close("save")
                event.ignore()
                return True
            self._close()
        return False

    def _update_compact_layout(self) -> None:
        for name, threshold in (("sourceActions", 755), ("headerLayout", 700)):
            layout = self.root.findChild(QBoxLayout, name)
            if layout is not None:
                direction = (
                    QBoxLayout.Direction.TopToBottom
                    if self.root.width() < threshold
                    else QBoxLayout.Direction.LeftToRight
                )
                if layout.direction() != direction:
                    layout.setDirection(direction)
        compact = self.root.width() < 755
        if compact == self._compact:
            return
        self._compact = compact
        sidebar = self.root.findChild(QBoxLayout, "sidebarLayout")
        if sidebar is not None:
            sidebar.setContentsMargins(10, 8 if compact else 16, 10, 6 if compact else 12)
        self._widget("navigationLabel", QLabel).setVisible(not compact)
        for page in ("sources", "telegram", "sync"):
            layout = self.root.findChild(QBoxLayout, f"{page}PageLayout")
            if layout is not None:
                inset = 14 if compact else 20
                layout.setContentsMargins(inset, 18, inset, 18)
        for name in (
            "sourcesFields",
            "credentialsFields",
            "loginFields",
            "behaviorFields",
            "publicationFields",
            "emojiFields",
        ):
            grid = self.root.findChild(QGridLayout, name)
            if grid is not None:
                grid.setColumnMinimumWidth(0, 146 if compact else 192)
        for name, field, row in (
            ("publicationFields", "channelPicker", 2),
            ("emojiFields", "emojiPicker", 0),
        ):
            grid = self.root.findChild(QGridLayout, name)
            picker = self._widget(field, QWidget)
            if grid is not None:
                grid.removeWidget(picker)
                if compact:
                    grid.addWidget(picker, row + 1, 0, 1, 2)
                else:
                    grid.addWidget(picker, row, 1)

    def _apply_language(self) -> None:
        set_qt_language(self._app, self.language_combo.currentData())
        self.root.setWindowTitle(self._t("window.title", version=__version__))
        labels = {
            "subtitleLabel": "header.subtitle",
            "languageLabel": "language.label",
            "themeLabel": "theme.label",
            "navigationLabel": "setup.navigation",
            "sourcesGroupTitle": "setup.sources_group",
            "credentialsGroupTitle": "setup.credentials_group",
            "loginGroupTitle": "setup.login_group",
            "behaviorGroupTitle": "behavior.title",
            "publicationGroupTitle": "setup.publication_group",
            "emojiGroupTitle": "setup.emoji_group",
            "notificationsGroupTitle": "notifications.title",
            "sourcesIntro": "setup.sources_intro",
            "telegramIntro": "setup.telegram_intro",
            "syncIntro": "setup.sync_intro",
            "lastfmUsernameLabel": "lastfm.username",
            "librefmUsernameLabel": "librefm.username",
            "listenbrainzUsernameLabel": "listenbrainz.username",
            "lastfmNote": "lastfm.note",
            "telegramPhoneLabel": "telegram.phone",
            "telegramCodeLabel": "telegram.code",
            "telegramPasswordLabel": "telegram.password",
            "telegramPasswordNote": "telegram.password_note",
            "pollIntervalLabel": "behavior.poll",
            "absentConfirmationsLabel": "behavior.absent",
            "cacheSizeLabel": "behavior.cache",
            "audioModeLabel": "behavior.audio_mode",
            "outputModeLabel": "behavior.output_mode",
            "personalChannelLabel": "behavior.channel",
            "downloadWorkersLabel": "behavior.workers",
            "notificationsNote": "notifications.note",
            "footerHint": "footer.hint",
        }
        for name, key in labels.items():
            self._widget(name, QLabel).setText(self._t(key))
        checks = {
            "showLastfmSecretsCheck": "credentials.show",
            "showTelegramSecretsCheck": "credentials.show",
            "emojiEnabledCheck": "behavior.emoji",
            "removeWhenIdleCheck": "behavior.remove_idle",
            "notificationsEnabledCheck": "notifications.enabled",
            "notificationSoundCheck": "notifications.sound",
        }
        for name, key in checks.items():
            self._widget(name, QCheckBox).setText(self._t(key))
        buttons = {
            "openApiButton": "lastfm.get_api_key",
            "testLastfmButton": "lastfm.test",
            "sendCodeButton": "telegram.send_code",
            "signInButton": "telegram.sign_in",
            "selectChannelButton": "behavior.select",
            "selectEmojiButton": "behavior.select",
            "saveButton": "footer.save",
            "cancelButton": "footer.cancel",
        }
        for name, key in buttons.items():
            self._widget(name, QPushButton).setText(self._t(key))
        self._navigation.setAccessibleName(self._t("setup.navigation"))
        for index, page in enumerate(("sources", "telegram", "sync")):
            title = "Telegram" if page == "telegram" else self._t(f"tabs.{page}").strip()
            self._navigation.item(index).setText(title)
            self._widget(f"{page}Heading", QLabel).setText(title)
        for index in range(self.theme_combo.count()):
            self.theme_combo.setItemText(
                index, self._t(f"theme.{self.theme_combo.itemData(index)}")
            )
        for index, key in enumerate(
            ("behavior.output_profile", "behavior.output_channel", "behavior.output_both")
        ):
            self.output_mode.setItemText(index, self._t(key))

    def _change_language(self) -> None:
        self._apply_language()
        if self._job is None:
            self._set_status(self._t("status.language_changed"))

    def _apply_theme(self) -> None:
        self._theme.set_mode(self.theme_combo.currentData())
        self._refresh_icons()
        self._theme.caption(self.root)

    def _refresh_icons(self) -> None:
        brand = self._theme.icon("music", "accent", tile=True)
        self.root.setWindowIcon(brand)
        logo = self._widget("brandIcon", QLabel)
        logo.setPixmap(brand.pixmap(QSize(40, 40), logo.devicePixelRatioF()))
        self._refresh_navigation_icons(self._navigation.currentRow())
        for name in ("lastfmNoteIcon", "telegramPasswordNoteIcon"):
            label = self._widget(name, QLabel)
            label.setPixmap(
                self._theme.icon("info").pixmap(QSize(16, 16), label.devicePixelRatioF())
            )

    def _refresh_navigation_icons(self, selected: int) -> None:
        for index, icon in enumerate(("sources", "telegram", "sync")):
            item = self._navigation.item(index)
            if item is not None:
                item.setIcon(self._theme.icon(icon, "accent" if index == selected else "icon"))

    def _set_numeric_validators(self) -> None:
        poll = self._widget("pollIntervalEdit", QLineEdit)
        interval = QDoubleValidator(3.0, sys.float_info.max, -1, poll)
        interval.setLocale(QLocale.c())
        poll.setValidator(interval)
        for name, maximum in (
            ("absentConfirmationsEdit", 20),
            ("cacheSizeEdit", 100),
            ("downloadWorkersEdit", 4),
        ):
            edit = self._widget(name, QLineEdit)
            edit.setValidator(QIntValidator(1, maximum, edit))
        for name in ("telegramApiIdEdit", "personalChannelEdit", "playingEmojiEdit"):
            edit = self._widget(name, QLineEdit)
            edit.setValidator(QRegularExpressionValidator(QRegularExpression(r"[+]?[0-9]*"), edit))

    def _toggle_secrets(self, show: bool) -> None:
        for name in ("showLastfmSecretsCheck", "showTelegramSecretsCheck"):
            checkbox = self._widget(name, QCheckBox)
            with QSignalBlocker(checkbox):
                checkbox.setChecked(show)
        mode = QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password
        for name in ("lastfmApiKeyEdit", "telegramApiHashEdit", "telegramPhoneEdit"):
            self._widget(name, QLineEdit).setEchoMode(mode)

    def _update_output_controls(self) -> None:
        mode = self.output_mode.currentData()
        channel = mode in {"personal_channel", "profile_and_channel"}
        profile = mode in {"profile_music", "profile_and_channel"}
        self._widget("personalChannelEdit", QLineEdit).setEnabled(channel)
        self._widget("selectChannelButton", QPushButton).setEnabled(channel)
        self._widget("removeWhenIdleCheck", QCheckBox).setEnabled(profile)
        self._update_emoji_controls()

    def _update_emoji_controls(self) -> None:
        enabled = self._widget("emojiEnabledCheck", QCheckBox).isChecked()
        self._widget("playingEmojiEdit", QLineEdit).setEnabled(enabled)
        self._widget("selectEmojiButton", QPushButton).setEnabled(enabled)

    def _update_notification_controls(self) -> None:
        enabled = self._widget("notificationsEnabledCheck", QCheckBox).isChecked()
        self._widget("notificationSoundCheck", QCheckBox).setEnabled(enabled)

    def _set_status(self, message: str, state: str = "info") -> None:
        self._widget("statusLabel", QLabel).setText(message)
        self._status_state = state
        set_status_tone(self._widget("statusIndicator", QLabel), state)
        self._widget("statusProgress", QProgressBar).setVisible(state == "pending")

    def _config_from_form(self) -> AppConfig:
        try:
            config = AppConfig(
                lastfm_username=self._text("lastfmUsernameEdit").strip(),
                lastfm_api_key=self._text("lastfmApiKeyEdit").strip(),
                librefm_username=self._text("librefmUsernameEdit").strip(),
                listenbrainz_username=self._text("listenbrainzUsernameEdit").strip(),
                telegram_api_id=int(self._text("telegramApiIdEdit").strip()),
                telegram_api_hash=self._text("telegramApiHashEdit").strip(),
                telegram_phone=self._text("telegramPhoneEdit").strip(),
                poll_interval_seconds=float(self._text("pollIntervalEdit").strip()),
                absent_confirmations=int(self._text("absentConfirmationsEdit").strip()),
                cache_size=int(self._text("cacheSizeEdit").strip()),
                audio_mode=self.audio_mode.currentData(),
                download_workers=int(self._text("downloadWorkersEdit").strip()),
                remove_when_idle=self._widget("removeWhenIdleCheck", QCheckBox).isChecked(),
                telegram_output_mode=self.output_mode.currentData(),
                telegram_personal_channel_id=int(self._text("personalChannelEdit").strip() or "0"),
                telegram_playing_emoji_enabled=self._widget(
                    "emojiEnabledCheck", QCheckBox
                ).isChecked(),
                telegram_playing_emoji_id=int(self._text("playingEmojiEdit").strip() or "0"),
                notifications_enabled=self._widget(
                    "notificationsEnabledCheck", QCheckBox
                ).isChecked(),
                notification_sound_enabled=self._widget(
                    "notificationSoundCheck", QCheckBox
                ).isChecked(),
                ui_language=self.language_combo.currentData(),
                ui_theme=self.theme_combo.currentData(),
            )
        except ValueError as exc:
            raise ConfigurationError(self._t("setup.numeric_invalid")) from exc
        config.validate()
        return config

    def _telegram_api_credentials(self) -> tuple[int, str]:
        try:
            api_id = int(self._text("telegramApiIdEdit").strip())
        except ValueError as exc:
            raise ConfigurationError(self._t("setup.api_id_number")) from exc
        api_hash = self._text("telegramApiHashEdit").strip()
        if not api_id or not api_hash:
            raise ConfigurationError(self._t("setup.api_credentials_required"))
        return api_id, api_hash

    def _telegram_credentials(self) -> tuple[int, str, str]:
        api_id, api_hash = self._telegram_api_credentials()
        phone = self._text("telegramPhoneEdit").strip()
        if not phone:
            raise ConfigurationError(self._t("setup.phone_required"))
        return api_id, api_hash, phone

    def _message(
        self,
        icon: QMessageBox.Icon,
        title: str,
        message: str,
        buttons: QMessageBox.StandardButton = QMessageBox.StandardButton.Ok,
    ) -> int:
        box = QMessageBox(self.root)
        box.setOption(QMessageBox.Option.DontUseNativeDialog)
        box.setWindowTitle(title)
        box.setIcon(icon)
        self._theme.message_icon(box)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(message)
        box.setStandardButtons(buttons)
        for button, key in (
            (QMessageBox.StandardButton.Ok, "dialog.ok"),
            (QMessageBox.StandardButton.Yes, "dialog.yes"),
            (QMessageBox.StandardButton.No, "dialog.no"),
        ):
            control = box.button(button)
            if control is not None:
                control.setText(self._t(key))
                if button != QMessageBox.StandardButton.Yes:
                    control.setProperty("role", "primary")
        if buttons & QMessageBox.StandardButton.No:
            box.setDefaultButton(QMessageBox.StandardButton.No)
        self._theme.caption(box)
        return box.exec()

    def _show_error(self, title: str, error: Exception | str) -> None:
        self._message(QMessageBox.Icon.Critical, title, self._error_text(error))

    def _error_text(self, error: Exception | str) -> str:
        return _redact_auth_error(
            error, self._text("telegramCodeEdit").strip(), self._text("telegramPasswordEdit")
        )

    def _start_operation(
        self,
        pending: str,
        work: Callable[[], object],
        success: Callable[[Any], None],
        failure: Callable[[Exception], None] | None = None,
    ) -> None:
        if self._job is not None or self._done:
            return
        self._set_status(self._t(pending), "pending")
        self._pages.setEnabled(False)
        self._widget("saveButton", QPushButton).setEnabled(False)
        self._on_success = success
        self._on_error = failure
        job = UiJob(work)
        self._job = job
        job.signals.finished.connect(self._finish_operation, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    def _finish_operation(self, result: object, error: Exception | None) -> None:
        success, failure = self._on_success, self._on_error
        self._job = None
        self._on_success = self._on_error = None
        self._pages.setEnabled(True)
        self._widget("saveButton", QPushButton).setEnabled(True)
        close_pending, self._close_pending = self._close_pending, None
        if close_pending == "save":
            self.root.close()
        elif close_pending == "cancel":
            self._cancel()
        elif error is not None:
            if failure is None:
                self._set_status(self._t("status.initial"))
            else:
                failure(error)
        elif success is not None:
            success(result)

    def _defer_close(self, action: str) -> None:
        self._close_pending = action
        self._set_status(self._t("setup.waiting_to_close"), "pending")

    def _ask(self, prompt: Callable[[], Any]) -> Any:
        answer: Future[Any] = Future()
        self._prompt_requested.emit(prompt, answer)
        return answer.result()

    def _answer_prompt(self, prompt: Callable[[], Any], answer: Future[Any]) -> None:
        try:
            answer.set_result(None if self._close_pending is not None else prompt())
        except Exception as exc:
            answer.set_exception(exc)

    def _operation_error(self, title: str, key: str, error: Exception) -> None:
        message = self._error_text(error)
        self._set_status(self._t(key, error=message), "error")
        self._show_error(title, message)

    def _test_lastfm(self) -> None:
        config = AppConfig(
            lastfm_username=self._text("lastfmUsernameEdit").strip(),
            lastfm_api_key=self._text("lastfmApiKeyEdit").strip(),
            librefm_username=self._text("librefmUsernameEdit").strip(),
            listenbrainz_username=self._text("listenbrainzUsernameEdit").strip(),
            ui_language=self.language_combo.currentData(),
        )
        try:
            validate_scrobbling_credentials(
                config.lastfm_username,
                config.lastfm_api_key,
                config.librefm_username,
                config.listenbrainz_username,
                language=config.ui_language,
            )
        except ConfigurationError as exc:
            self._show_error(self._t("tabs.sources"), exc)
            return

        def work() -> tuple[str, str, Track | None, PlaybackError | None]:
            with ScrobbleClient(config) as client:
                try:
                    username, track = client.check_connection()
                except PlaybackError as exc:
                    return client.provider, "", None, exc
                return client.provider, username, track, None

        self._start_operation(
            "lastfm.checking",
            work,
            self._track_source_checked,
            lambda exc: self._operation_error(
                self._t("tabs.sources"), "setup.operation_error", exc
            ),
        )

    def _track_source_checked(
        self, result: tuple[str, str, Track | None, PlaybackError | None]
    ) -> None:
        provider, username, track, error = result
        if error is not None:
            self._set_status(
                self._t("lastfm.error", provider=provider, error=self._error_text(error)), "error"
            )
            self._show_error(provider, error)
            return
        username_field = {
            "Last.fm": "lastfmUsernameEdit",
            "Libre.fm": "librefmUsernameEdit",
            "ListenBrainz": "listenbrainzUsernameEdit",
        }[provider]
        self._set_text(username_field, username)
        message = (
            self._t("lastfm.connected_idle", provider=provider, username=username)
            if track is None
            else self._t(
                "lastfm.connected_track",
                provider=provider,
                username=username,
                track=track.display_name,
            )
        )
        self._set_status(message, "success")
        self._save_draft()

    def _check_telegram_session(self) -> None:
        try:
            api_id, api_hash = self._telegram_api_credentials()
        except ConfigurationError:
            return
        self._start_operation(
            "telegram.checking_session",
            lambda: _run_async(_telegram_is_authorized(self.session_path, api_id, api_hash)),
            self._telegram_session_checked,
        )

    def _telegram_session_checked(self, authorized: bool) -> None:
        if authorized:
            self._set_status(self._t("telegram.session_authorized"), "success")
        else:
            self._set_status(self._t("status.initial"))

    def _send_telegram_code(self) -> None:
        try:
            api_id, api_hash, phone = self._telegram_credentials()
            self._save_draft()
            self.session_path.parent.mkdir(parents=True, exist_ok=True)
        except (OSError, ConfigurationError) as exc:
            self._operation_error("Telegram", "telegram.error", exc)
            return
        self._start_operation(
            "telegram.sending_code",
            lambda: _run_async(_telegram_send_code(self.session_path, api_id, api_hash, phone)),
            self._telegram_code_sent,
            lambda exc: self._operation_error("Telegram", "telegram.error", exc),
        )

    def _telegram_code_sent(self, code_hash: str | None) -> None:
        if code_hash is None:
            self._set_status(self._t("telegram.already_authorized"), "success")
        else:
            self._phone_code_hash = code_hash
            self._set_status(self._t("telegram.code_sent"), "success")

    def _sign_in_telegram(self) -> None:
        try:
            api_id, api_hash, phone = self._telegram_credentials()
            code = self._text("telegramCodeEdit").strip().replace(" ", "")
            if not code:
                raise ConfigurationError(self._t("telegram.code_required"))
        except ConfigurationError as exc:
            self._operation_error("Telegram", "telegram.error", exc)
            return
        code_hash = self._phone_code_hash
        password = self._text("telegramPasswordEdit")

        def work() -> bool:
            prompted_password = ""

            def ask_password() -> str | None:
                nonlocal prompted_password
                prompted_password = self._ask(self._prompt_telegram_password) or ""
                return prompted_password or None

            try:
                return _run_async(
                    _telegram_sign_in(
                        self.session_path,
                        api_id,
                        api_hash,
                        phone,
                        code,
                        code_hash,
                        password,
                        ask_password,
                    )
                )
            except Exception as exc:
                raise RuntimeError(
                    _redact_auth_error(exc, code, password, prompted_password)
                ) from None

        self._start_operation(
            "telegram.authorizing",
            work,
            self._telegram_signed_in,
            lambda exc: self._operation_error("Telegram", "telegram.error", exc),
        )

    def _telegram_signed_in(self, needs_password: bool) -> None:
        if needs_password:
            self._set_status(self._t("telegram.2fa_cancelled"), "warning")
            self._message(QMessageBox.Icon.Warning, "Telegram 2FA", self._t("telegram.2fa_retry"))
        else:
            self._set_text("telegramPasswordEdit", "")
            self._set_text("telegramCodeEdit", "")
            self._set_status(self._t("telegram.authorized"), "success")

    def _prompt_telegram_password(self) -> str | None:
        prompt = QInputDialog(self.root)
        prompt.setWindowTitle("Telegram 2FA")
        prompt.setLabelText(self._t("telegram.2fa_prompt"))
        prompt.setTextEchoMode(QLineEdit.EchoMode.Password)
        prompt.setOkButtonText(self._t("dialog.ok"))
        prompt.setCancelButtonText(self._t("footer.cancel"))
        prompt.setMinimumWidth(420)
        self._theme.caption(prompt)
        return prompt.textValue() if prompt.exec() == QDialog.DialogCode.Accepted else None

    def _select_playing_emoji(self) -> None:
        self._capture_setting(
            "emoji", _telegram_capture_playing_emoji, self._playing_emoji_selected
        )

    def _playing_emoji_selected(self, document_id: int) -> None:
        self._set_text("playingEmojiEdit", str(document_id))
        self._set_status(self._t("emoji.selected"), "success")

    def _select_personal_channel(self) -> None:
        self._capture_setting(
            "channel", _telegram_capture_personal_channel, self._personal_channel_selected
        )

    def _personal_channel_selected(self, selected: tuple[int, str]) -> None:
        channel_id, title = selected
        self._set_text("personalChannelEdit", str(channel_id))
        self._set_status(self._t("channel.selected", title=title), "success")

    def _capture_setting(
        self, key: str, capture: Callable[..., Any], apply: Callable[[Any], None]
    ) -> None:
        title = self._t(f"{key}.dialog_title")
        try:
            api_id, api_hash = self._telegram_api_credentials()
        except ConfigurationError as exc:
            self._operation_error(title, f"{key}.error", exc)
            return
        language = self.language_combo.currentData()

        def prompt() -> bool:
            return (
                self._message(
                    QMessageBox.Icon.Question,
                    title,
                    self._t(f"{key}.dialog"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                == QMessageBox.StandardButton.Yes
            )

        def completed(result: Any) -> None:
            if result is None:
                self._set_status(self._t(f"{key}.cancelled"), "warning")
            else:
                apply(result)
                self._save_draft()

        self._start_operation(
            f"{key}.selecting",
            lambda: _run_async(
                capture(
                    self.session_path,
                    api_id,
                    api_hash,
                    lambda: self._ask(prompt),
                    language=language,
                )
            ),
            completed,
            lambda exc: self._operation_error(title, f"{key}.error", exc),
        )

    def _save(self) -> None:
        if self._job is not None:
            return
        self._set_status(self._t("setup.saving"), "pending")
        if self._persist_config(show_errors=True):
            self.saved = True
            self._done = True
            self.root.removeEventFilter(self)
            self.root.accept()

    def _persist_config(self, *, show_errors: bool) -> bool:
        try:
            config = self._config_from_form()
            config.save(self.config_path)
            default_draft_config_path().unlink(missing_ok=True)
        except (ConfigurationError, OSError) as exc:
            if show_errors:
                self._show_error(self._t("setup.title"), exc)
                self._set_status(self._t("setup.save_error", error=exc), "error")
            return False
        log.info(
            "Настройки сохранены: audio_mode=%s, output_mode=%s, ui_language=%s, ui_theme=%s",
            config.audio_mode,
            config.telegram_output_mode,
            config.ui_language,
            config.ui_theme,
        )
        return True

    def _save_draft(self) -> None:
        try:
            self._config_from_form().save(default_draft_config_path())
        except (ConfigurationError, OSError):
            return

    def _open_api_page(self) -> None:
        webbrowser.open(LASTFM_API_ACCOUNT_URL)

    def _open_scrobbler(self) -> None:
        webbrowser.open(WEB_SCROBBLER_URL)

    def _close(self) -> None:
        self.saved = self._persist_config(show_errors=False)
        if not self.saved:
            self._save_draft()
        self._done = True
        self.root.removeEventFilter(self)

    def _cancel(self) -> None:
        if self._job is not None:
            self._defer_close("cancel")
            return
        self._done = True
        self.root.removeEventFilter(self)
        self.root.reject()


def run_setup(config_path: Path | None = None) -> bool:
    return SetupWizard(config_path).run()


def _redact_auth_error(error: Exception | str, *secrets: str) -> str:
    message = str(error)
    for secret in secrets:
        if secret:
            message = message.replace(secret, "•••")
    return message
