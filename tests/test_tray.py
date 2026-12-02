import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, Mock, patch

from PySide6.QtCore import QObject, QPoint, QThreadPool, Signal

from yt_music_telegram_sync.config import AppConfig
from yt_music_telegram_sync.service import ServiceStatus
from yt_music_telegram_sync.theme import app_theme, qt_application
from yt_music_telegram_sync.tray import TrayController
from yt_music_telegram_sync.windows_tray import WindowsTrayIcon


class _TrayIconProbe(QObject):
    context_requested = Signal(QPoint)

    def __init__(self, _icon, *, sound_enabled: bool) -> None:
        super().__init__()
        self.sound_enabled = sound_enabled
        self.show = Mock()
        self.close = Mock()
        self.setIcon = Mock()
        self.setToolTip = Mock()
        self.showMessage = Mock()
        self.restore_focus = Mock()


class TraySettingsLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = qt_application()

    def _controller(self, process: Mock | None = None) -> tuple[TrayController, Mock]:
        service = Mock(
            config=AppConfig(ui_language="en"),
            status=ServiceStatus("running", "Checking playback"),
            is_paused=False,
        )
        self.enterContext(patch("yt_music_telegram_sync.tray.WindowsTrayIcon", _TrayIconProbe))
        self.enterContext(patch.object(sys, "platform", "win32"))
        controller = TrayController(service, config_path=Path("custom-config.json"))
        controller._setup_process = process
        self.addCleanup(controller.menu.close)
        return controller, service

    def test_service_is_stopped_if_tray_loop_ends_unexpectedly(self) -> None:
        controller, service = self._controller()
        with patch.object(self.app, "exec", side_effect=RuntimeError("tray failed")):
            with self.assertRaisesRegex(RuntimeError, "tray failed"):
                controller.run()
        service.start.assert_called_once_with()
        service.stop.assert_called_once_with()
        controller.icon.close.assert_called_once_with()

    def test_saved_settings_restart_tray_with_same_config(self) -> None:
        setup_process = Mock()
        controller, service = self._controller(setup_process)
        with (
            patch("yt_music_telegram_sync.tray.subprocess.Popen") as popen,
            patch.object(self.app, "quit") as quit_app,
        ):
            controller._finish_setup(setup_process, 0)
        service.start.assert_not_called()
        popen.assert_called_once_with(
            [
                ANY,
                "-m",
                "yt_music_telegram_sync",
                "--tray",
                "--restart-wait",
                "--config",
                "custom-config.json",
            ],
            close_fds=True,
        )
        quit_app.assert_called_once_with()
        self.assertIsNone(controller._setup_process)

    def test_cancelled_settings_resume_existing_service(self) -> None:
        setup_process = Mock()
        controller, service = self._controller(setup_process)
        with patch("yt_music_telegram_sync.tray.subprocess.Popen") as popen:
            controller._finish_setup(setup_process, 1)
        popen.assert_not_called()
        service.start.assert_called_once_with()
        self.assertIsNone(controller._setup_process)

    def test_manual_restart_is_rejected_while_settings_are_open(self) -> None:
        controller, service = self._controller(Mock())
        with patch("yt_music_telegram_sync.tray.subprocess.Popen") as popen:
            controller._restart()
        popen.assert_not_called()
        service.stop.assert_not_called()
        controller.icon.showMessage.assert_called_once()

    def test_settings_are_not_opened_while_service_is_still_stopping(self) -> None:
        controller, service = self._controller()
        service.stop.return_value = False
        with patch("yt_music_telegram_sync.tray.subprocess.Popen") as popen:
            controller._open_setup()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(2000))
            self.app.processEvents()
        popen.assert_not_called()
        controller.icon.showMessage.assert_called_once_with(
            controller._t("tray.stop_timeout_title"), controller._t("tray.stop_timeout")
        )

    def test_notifications_can_be_disabled(self) -> None:
        controller, _ = self._controller()
        controller._notifications_enabled = False
        controller._notify("Message", "Title")
        controller.icon.showMessage.assert_not_called()

    def test_tray_actions_are_localized_and_invoke_existing_service(self) -> None:
        controller, service = self._controller()
        self.assertEqual(controller._actions["settings"].text(), "Settings…")
        controller._actions["sync_now"].trigger()
        controller._actions["clear"].trigger()
        self.app.processEvents()
        service.sync_now.assert_called_once_with()
        service.clear_profile_music.assert_called_once_with()

    def test_language_is_saved_and_the_existing_tray_retranslated(self) -> None:
        controller, service = self._controller()
        service.status = ServiceStatus("stopped", "Stopped", translation_key="service.stopped")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            AppConfig(
                librefm_username="profile", telegram_api_id=123, telegram_api_hash="sample"
            ).save(path)
            controller._config_path = path
            self.assertTrue(controller._language_actions["en"].isChecked())
            controller._language_actions["uk"].trigger()
            self.app.processEvents()
            self.assertEqual(AppConfig.load(path).ui_language, "uk")
        self.assertEqual(service.config.ui_language, "uk")
        self.assertEqual(controller._language_menu.title(), "Мова")
        self.assertEqual(controller._actions["settings"].text(), "Налаштування…")
        self.assertEqual(controller._message.text(), "Зупинено")
        service.stop.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "Windows notification flag")
    def test_notification_sound_can_be_disabled(self) -> None:
        icon = WindowsTrayIcon(app_theme(self.app).icon("music"), sound_enabled=False)
        self.addCleanup(icon.close)
        with patch.object(icon, "_notify") as notify:
            icon.showMessage("Title", "Message")
        self.assertEqual(icon._data.dwInfoFlags, 0x00000010)
        self.assertEqual(icon._data.szInfoTitle, "Title")
        notify.assert_called_once_with(1, 16)


if __name__ == "__main__":
    unittest.main()
