"""Windows notification-area registration for the Qt tray menu."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QPoint, QSize, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QIcon
from PySide6.QtWidgets import QWidget

_NIM_ADD, _NIM_MODIFY, _NIM_DELETE, _NIM_SETFOCUS, _NIM_SETVERSION = range(5)
_NIF_MESSAGE, _NIF_ICON, _NIF_TIP, _NIF_INFO, _NIF_SHOWTIP = 1, 2, 4, 16, 128
_NIIF_NOSOUND = 0x10
_CONTEXT_MENU = 0x007B
_KEY_SELECT = 0x0401
_TRAY_EVENT = 0x8001


class _NotifyIconData(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", wintypes.DWORD * 4),
        ("hBalloonIcon", wintypes.HICON),
    ]


if sys.platform == "win32":
    _shell_notify = ctypes.windll.shell32.Shell_NotifyIconW
    _shell_notify.argtypes = [wintypes.DWORD, ctypes.POINTER(_NotifyIconData)]
    _shell_notify.restype = wintypes.BOOL
    _load_image = ctypes.windll.user32.LoadImageW
    _load_image.argtypes = [
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _load_image.restype = wintypes.HANDLE


class _TrayWindow(QWidget):
    context_requested = Signal(QPoint)
    taskbar_created = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._taskbar_created = ctypes.windll.user32.RegisterWindowMessageW("TaskbarCreated")

    def nativeEvent(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            event = wintypes.MSG.from_address(int(message))
            if event.message == self._taskbar_created:
                self.taskbar_created.emit()
            if event.message == _TRAY_EVENT:
                action = event.lParam & 0xFFFF
                if action == _CONTEXT_MENU:
                    self.context_requested.emit(QCursor.pos())
                    return True, 0
                if action == _KEY_SELECT:
                    self.context_requested.emit(_logical_position(event.wParam))
                    return True, 0
        return False, 0


def _logical_position(coordinates: int) -> QPoint:
    x = ctypes.c_short(coordinates & 0xFFFF).value
    y = ctypes.c_short((coordinates >> 16) & 0xFFFF).value
    for screen in QGuiApplication.screens():
        rect = screen.geometry()
        scale = screen.devicePixelRatio()
        dx, dy = x - rect.x(), y - rect.y()
        if 0 <= dx < rect.width() * scale and 0 <= dy < rect.height() * scale:
            return rect.topLeft() + QPoint(round(dx / scale), round(dy / scale))
    return QCursor.pos()


class WindowsTrayIcon(QObject):
    context_requested = Signal(QPoint)

    def __init__(self, icon: QIcon, *, sound_enabled: bool) -> None:
        super().__init__()
        self._window = _TrayWindow()
        self._window.context_requested.connect(self.context_requested)
        self._window.taskbar_created.connect(self.show)
        self._data = _NotifyIconData()
        self._data.cbSize = ctypes.sizeof(_NotifyIconData)
        self._data.hWnd = int(self._window.winId())
        self._data.uID = 1
        self._data.uCallbackMessage = _TRAY_EVENT
        self._visible = False
        self._sound_enabled = sound_enabled
        self._icon_key = 0
        self.setIcon(icon)

    def _notify(self, command: int, flags: int = 0) -> bool:
        self._data.uFlags = flags
        return bool(_shell_notify(command, ctypes.byref(self._data)))

    def show(self) -> None:
        self._visible = True
        if self._notify(_NIM_ADD, _NIF_MESSAGE | _NIF_ICON | _NIF_TIP | _NIF_SHOWTIP):
            self._data.uVersion = 4
            self._notify(_NIM_SETVERSION)

    def close(self) -> None:
        self._window.taskbar_created.disconnect(self.show)
        if self._visible:
            self._visible = False
            self._notify(_NIM_DELETE)
        self._destroy_icon(self._data.hIcon)
        self._data.hIcon = None
        self._window.deleteLater()

    def setIcon(self, icon: QIcon) -> None:
        if icon.cacheKey() == self._icon_key:
            return
        with TemporaryDirectory(prefix="ytmts-tray-") as directory:
            path = str(Path(directory) / "icon.ico")
            if not icon.pixmap(QSize(48, 48)).save(path, "ICO"):
                raise OSError("Could not render the tray icon")
            handle = _load_image(None, path, 1, 0, 0, 0x0010)  # IMAGE_ICON, LR_LOADFROMFILE
        if not handle:
            raise OSError("Could not load the tray icon")
        previous = self._data.hIcon
        self._data.hIcon = handle
        self._icon_key = icon.cacheKey()
        if self._visible:
            self._notify(_NIM_MODIFY, _NIF_ICON)
        self._destroy_icon(previous)

    def setToolTip(self, text: str) -> None:
        self._data.szTip = _utf16_limit(text, 127)
        if self._visible:
            self._notify(_NIM_MODIFY, _NIF_TIP | _NIF_SHOWTIP)

    def showMessage(self, title: str, message: str) -> None:
        self._data.szInfoTitle = _utf16_limit(title, 63)
        self._data.szInfo = _utf16_limit(message, 255)
        self._data.dwInfoFlags = 0 if self._sound_enabled else _NIIF_NOSOUND
        self._notify(_NIM_MODIFY, _NIF_INFO)

    def focus_menu(self, menu: QWidget) -> None:
        ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(int(menu.winId())))

    def restore_focus(self) -> None:
        self._notify(_NIM_SETFOCUS)

    @staticmethod
    def _destroy_icon(handle: int | None) -> None:
        if handle:
            ctypes.windll.user32.DestroyIcon(ctypes.c_void_p(handle))


def _utf16_limit(text: str, limit: int) -> str:
    return text.encode("utf-16-le", errors="replace")[: limit * 2].decode(
        "utf-16-le", errors="ignore"
    )
