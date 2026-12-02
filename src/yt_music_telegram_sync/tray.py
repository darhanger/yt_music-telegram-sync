from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from subprocess import Popen

from PySide6.QtCore import QObject, QPoint, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QStyleOptionMenuItem,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from . import __version__
from .config import AppConfig, ConfigurationError, app_data_dir, default_log_path
from .localization import LANGUAGE_LABELS, Language, normalize_language, translate
from .service import ServiceStatus, SyncApplicationService
from .theme import app_theme, qt_application, set_qt_language, set_status_tone
from .ui_jobs import UiJob
from .windows_tray import WindowsTrayIcon

log = logging.getLogger(__name__)


class _TrayMenu(QMenu):
    def initStyleOption(self, option: QStyleOptionMenuItem, action: QAction) -> None:
        super().initStyleOption(option, action)
        if action.objectName() == "exit":
            color = QColor(app_theme(qt_application()).colors["error"])
            for role in (
                QPalette.ColorRole.Text,
                QPalette.ColorRole.WindowText,
                QPalette.ColorRole.ButtonText,
                QPalette.ColorRole.HighlightedText,
            ):
                option.palette.setColor(role, color)


class TrayController(QObject):
    _status_ready = Signal(object)
    _setup_finished = Signal(object, int)

    def __init__(
        self,
        service: SyncApplicationService,
        *,
        config_path: Path,
    ) -> None:
        super().__init__()
        self._app = qt_application()
        self._app.setQuitOnLastWindowClosed(False)
        self._theme = app_theme(self._app)
        self._theme.set_mode(service.config.ui_theme)
        self.service = service
        self._config_path = config_path
        self._setup_process: Popen[bytes] | None = None
        self._stop_job: UiJob | None = None
        self._stopped_action: Callable[[], None] | None = None
        self._exiting = False
        self._language = normalize_language(service.config.ui_language)
        set_qt_language(self._app, self._language)
        self._notifications_enabled = service.config.notifications_enabled
        self.menu = _TrayMenu()
        self.menu.setMinimumWidth(320)
        self.menu.setAccessibleName("YT Music → Telegram")
        self._actions: dict[str, QAction] = {}
        self._language_actions: dict[Language, QAction] = {}
        self._build_menu()
        self.menu.aboutToShow.connect(self._update_language_access)
        logo = self._theme.icon("music", "accent", tile=True)
        if sys.platform == "win32":
            self.icon: WindowsTrayIcon | QSystemTrayIcon = WindowsTrayIcon(
                logo, sound_enabled=service.config.notification_sound_enabled
            )
            self.icon.context_requested.connect(self._popup_menu)
            self.menu.aboutToHide.connect(self.icon.restore_focus)
        else:
            self.icon = QSystemTrayIcon(logo, self)
            self.icon.setContextMenu(self.menu)
        self._theme.changed.connect(self._refresh_icons)
        self._status_ready.connect(self.on_status, Qt.ConnectionType.QueuedConnection)
        self._setup_finished.connect(self._finish_setup, Qt.ConnectionType.QueuedConnection)
        self._refresh_icons()
        self._update_status(service.status)

    def _t(self, key: str, **values: object) -> str:
        return translate(key, self._language, **values)

    def _build_menu(self) -> None:
        header = QWidget(self.menu)
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(4, 4, 4, 4)
        header_layout.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(10)
        self._logo = QLabel(header)
        self._logo.setFixedSize(40, 40)
        row.addWidget(self._logo)
        identity = QVBoxLayout()
        identity.setSpacing(2)
        name = QLabel("YT Music → Telegram", header)
        name.setObjectName("trayName")
        name.setProperty("role", "group")
        identity.addWidget(name)
        self._caption = QLabel(header)
        self._caption.setObjectName("trayCaption")
        self._caption.setProperty("role", "secondary")
        identity.addWidget(self._caption)
        row.addLayout(identity, 1)
        self._dot = QLabel(header)
        self._dot.setProperty("role", "dot")
        self._dot.setFixedSize(8, 8)
        row.addWidget(self._dot)
        header_layout.addLayout(row)
        message = QFrame(header)
        message.setProperty("role", "status")
        message_layout = QHBoxLayout(message)
        message_layout.setContentsMargins(10, 8, 10, 8)
        self._message = QLabel(message)
        self._message.setObjectName("trayMessage")
        self._message.setWordWrap(True)
        self._message.setTextFormat(Qt.TextFormat.PlainText)
        self._message.setProperty("role", "secondary")
        self._message.setMaximumWidth(290)
        message_layout.addWidget(self._message)
        header_layout.addWidget(message)

        heading = QWidgetAction(self.menu)
        heading.setDefaultWidget(header)
        heading.setEnabled(False)
        self.menu.addAction(heading)
        header.setEnabled(True)
        self.menu.addSeparator()
        self._add_action("pause", self._toggle_pause)
        self._add_action("sync_now", self.service.sync_now)
        self._add_action("clear", self.service.clear_profile_music)
        self.menu.addSeparator()
        self._add_action("settings", self._open_setup)
        self._language_menu = self.menu.addMenu(self._t("language.label"))
        group = QActionGroup(self._language_menu)
        for code, label in LANGUAGE_LABELS.items():
            action = self._language_menu.addAction(label)
            action.setCheckable(True)
            group.addAction(action)
            action.setChecked(code == self._language)
            action.triggered.connect(
                lambda _checked=False, selected=code: self._choose_language(selected),
                Qt.ConnectionType.QueuedConnection,
            )
            self._language_actions[code] = action
        self._add_action("open_log", self._open_log)
        self._add_action("open_data", self._open_data)
        self._add_action("restart", self._restart)
        self.menu.addSeparator()
        self._add_action("exit", self._exit)

    def _add_action(self, key: str, callback: Callable[[], None]) -> None:
        action = self.menu.addAction(self._t(f"tray.{key}"))
        action.setObjectName(key)
        # Let the menu finish closing before an action can show a different window.
        action.triggered.connect(callback, Qt.ConnectionType.QueuedConnection)
        self._actions[key] = action

    def _popup_menu(self, position: QPoint) -> None:
        self.menu.popup(position)
        if isinstance(self.icon, WindowsTrayIcon):
            self.icon.focus_menu(self.menu)

    def _refresh_icons(self) -> None:
        logo = self._theme.icon("music", "accent", tile=True)
        self._logo.setPixmap(logo.pixmap(QSize(40, 40), self._logo.devicePixelRatioF()))
        self.icon.setIcon(logo)
        self._language_menu.menuAction().setIcon(self._theme.icon("language"))
        for action, glyph in {
            "sync_now": "sync",
            "clear": "clear",
            "settings": "settings",
            "open_log": "log",
            "open_data": "folder",
            "restart": "sync",
            "exit": "exit",
        }.items():
            self._actions[action].setIcon(
                self._theme.icon(glyph, "error" if action == "exit" else "icon")
            )
        self._set_pause_action()

    def _update_language_access(self) -> None:
        self._language_menu.menuAction().setEnabled(
            self._setup_process is None and self._stop_job is None
        )

    def _refresh_language(self) -> None:
        set_qt_language(self._app, self._language)
        self._language_menu.setTitle(self._t("language.label"))
        for key, action in self._actions.items():
            if key != "pause":
                action.setText(self._t(f"tray.{key}"))
        self._language_actions[self._language].setChecked(True)
        self._update_status(self.service.status)

    def _choose_language(self, language: Language) -> None:
        if (
            self._setup_process is not None
            or self._stop_job is not None
            or language == self._language
        ):
            self._refresh_language()
            return
        try:
            config = AppConfig.load(self._config_path)
            config.ui_language = language
            config.save(self._config_path)
        except (ConfigurationError, OSError) as exc:
            self._refresh_language()
            box = QMessageBox(
                QMessageBox.Icon.Critical,
                self._t("language.label"),
                self._t("tray.language_error", error=exc),
            )
            box.setOption(QMessageBox.Option.DontUseNativeDialog)
            box.setTextFormat(Qt.TextFormat.PlainText)
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.button(QMessageBox.StandardButton.Ok).setText(self._t("dialog.ok"))
            self._theme.message_icon(box)
            self._theme.caption(box)
            box.exec()
            return
        self.service.config.ui_language = language
        self._language = language
        self._refresh_language()

    def _set_pause_action(self) -> None:
        key = "resume" if self.service.is_paused else "pause"
        action = self._actions["pause"]
        action.setText(self._t(f"tray.{key}"))
        action.setIcon(self._theme.icon(key))

    def run(self) -> None:
        self.service.set_status_callback(self._status_ready.emit)
        try:
            self.icon.show()
            self.service.start()
            self._app.exec()
        finally:
            self.service.set_status_callback(None)
            if isinstance(self.icon, WindowsTrayIcon):
                self.icon.close()
            else:
                self.icon.hide()
            self.service.stop()

    def _update_status(self, status: ServiceStatus) -> None:
        status_key = "tray.inactive"
        tone = "idle"
        if status.kind in {"running", "idle"}:
            status_key, tone = "tray.active", "success"
        elif status.kind == "paused":
            status_key, tone = "service.paused", "warning"
        elif status.kind == "starting":
            status_key, tone = "service.connecting", "pending"
        elif status.kind == "error":
            status_key, tone = "tray.sync_error", "error"
        self._caption.setText(self._t(status_key))
        message = status.localized_message(self._language)
        self._message.setText(message)
        set_status_tone(self._dot, tone)
        self.icon.setToolTip(f"YT Music → Telegram · v{__version__}\n{message}")
        self._set_pause_action()

    def on_status(self, status: ServiceStatus) -> None:
        self._update_status(status)
        message = status.localized_message(self._language)
        if status.track is not None:
            self._notify(status.track.display_name, self._t("tray.synced"))
        elif status.kind == "error":
            self._notify(message, self._t("tray.sync_error"))
        elif status.kind == "idle" and message in {
            self._t("service.idle_cleaned"),
            self._t("service.profile_cleared"),
        }:
            self._notify(message, self._t("tray.cleanup_done"))

    def _toggle_pause(self) -> None:
        self.service.toggle_pause()
        self._set_pause_action()

    def _open_setup(self) -> None:
        if self._setup_process is not None:
            self._notify(self._t("tray.setup_open"), self._t("tray.setup_title"))
        else:
            self._stop_for(self._launch_setup)

    def _launch_setup(self) -> None:
        try:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "yt_music_telegram_sync",
                    "--setup",
                    "--config",
                    str(self._config_path),
                ],
                close_fds=True,
            )
        except OSError as exc:
            log.exception("Не удалось открыть настройки")
            self.service.start()
            self._notify(str(exc), self._t("tray.setup_open_error"))
            return
        self._setup_process = process
        threading.Thread(
            target=self._wait_for_setup, args=(process,), name="setup-waiter", daemon=True
        ).start()
        self._notify(self._t("tray.setup_restart"), self._t("tray.setup_title"))

    def _wait_for_setup(self, process: Popen[bytes]) -> None:
        self._setup_finished.emit(process, process.wait())

    def _finish_setup(self, process: Popen[bytes], return_code: int) -> None:
        if self._setup_process is not process:
            return
        self._setup_process = None
        if self._exiting:
            return
        if return_code == 0:
            self._launch_restart()
        else:
            self.service.start()
            self._notify(self._t("tray.setup_discarded"), self._t("tray.setup_closed"))

    def _open_log(self) -> None:
        path = default_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
        _open_path(path)

    def _open_data(self) -> None:
        path = app_data_dir()
        path.mkdir(parents=True, exist_ok=True)
        _open_path(path)

    def _restart(self) -> None:
        if self._setup_process is not None:
            self._notify(self._t("tray.restart_wait"), self._t("tray.restart_wait_title"))
        else:
            self._stop_for(self._launch_restart)

    def _launch_restart(self) -> None:
        try:
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "yt_music_telegram_sync",
                    "--tray",
                    "--restart-wait",
                    "--config",
                    str(self._config_path),
                ],
                close_fds=True,
            )
        except OSError as exc:
            log.exception("Не удалось перезапустить приложение")
            self.service.start()
            self._notify(str(exc), self._t("tray.restart_error"))
            return
        self._app.quit()

    def _stop_for(self, action: Callable[[], None]) -> None:
        if self._stop_job is not None:
            return
        self._stopped_action = action
        job = UiJob(self.service.stop)
        self._stop_job = job
        job.signals.finished.connect(self._service_stopped, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    def _service_stopped(self, stopped: bool, error: Exception | None) -> None:
        action, self._stopped_action = self._stopped_action, None
        self._stop_job = None
        if stopped and action is not None:
            action()
        else:
            self._exiting = False
            if error is not None:
                log.error("Ошибка завершения сервиса: %s", error)
            self._notify(self._t("tray.stop_timeout"), self._t("tray.stop_timeout_title"))

    def _exit(self) -> None:
        if self._stop_job is None and not self._exiting:
            self._exiting = True
            self._stop_for(self._app.quit)

    def _notify(self, message: str, title: str) -> None:
        if self._notifications_enabled:
            try:
                self.icon.showMessage(title, message)
            except Exception:
                log.debug("Tray notification failed", exc_info=True)


def _open_path(path: Path) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)], close_fds=True)
