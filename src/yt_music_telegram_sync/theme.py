from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from string import Template

from PySide6.QtCore import (
    QLibraryInfo,
    QObject,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTemporaryDir,
    QTranslator,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QMessageBox,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from .localization import DEFAULT_LANGUAGE, normalize_language

ASSETS = Path(__file__).resolve().parent / "assets"

THEMES = {
    "dark": {
        "background": "#242428",
        "surface": "#303036",
        "foreground": "#F2F2F4",
        "secondary": "#A6A6B0",
        "icon": "#B7B7C2",
        "border": "#3E3E44",
        "hover": "#38383F",
        "pressed": "#43434B",
        "accent": "#B1BCFF",
        "accent_surface": "#383B56",
        "success": "#48CF91",
        "error": "#FF8585",
        "warning": "#F1CA76",
        "disabled": "#81818B",
    },
    "light": {
        "background": "#F9F9FB",
        "surface": "#EFEFF4",
        "foreground": "#202024",
        "secondary": "#707078",
        "icon": "#666670",
        "border": "#D8D8DF",
        "hover": "#EAEAF0",
        "pressed": "#DFDFE7",
        "accent": "#5269CE",
        "accent_surface": "#E2E7FB",
        "success": "#16834E",
        "error": "#B43B3B",
        "warning": "#84580E",
        "disabled": "#797981",
    },
}

# Geometry from the supplied HTML mock-up, shared by all Qt surfaces.
_GLYPHS = {
    "music": '<path d="M9 18V5l12-2v13M9 9l12-2"/><ellipse cx="6" cy="18" rx="3" ry="2"/><ellipse cx="18" cy="16" rx="3" ry="2"/>',
    "sources": '<path d="m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
    "telegram": '<path d="m22 2-7 20-4-9-9-4zM22 2 11 13"/>',
    "sync": '<path d="M20 7a9 9 0 0 0-15-2L3 8m0-5v5h5M4 17a9 9 0 0 0 15 2l2-3m0 5v-5h-5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7v1"/>',
    "question": '<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4 3c-1 .5-1 1-1 2m0 3v.1"/>',
    "warning": '<path d="m12 3 10 17H2zM12 9v5m0 3v.1"/>',
    "error": '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/>',
    "pause": '<path d="M9 4v16M15 4v16"/>',
    "resume": '<path d="m8 4 13 8-13 8z"/>',
    "clear": '<path d="m3 14 10-11 8 7-10 11H8zM8 9l8 7"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="m12 2 2 3 4 0 1 4 3 3-3 2-1 4-4 1-2 3-2-3-4-1-1-4-3-2 3-3 1-4 4 0z"/>',
    "log": '<path d="M5 3h10l4 4v14H5zM14 3v5h5M8 12h8M8 16h8"/>',
    "folder": '<path d="M3 6h7l2 3h9v11H3z"/>',
    "language": '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    "exit": '<path d="M10 3H4v18h6M10 12h12m-5-5 5 5-5 5"/>',
}


def qt_application() -> QApplication:
    app = QApplication.instance() or QApplication(sys.argv)
    assert isinstance(app, QApplication)
    return app


def app_theme(app: QApplication) -> FluentTheme:
    return app.findChild(FluentTheme) or FluentTheme(app)


def set_qt_language(app: QApplication, language: str) -> None:
    language = normalize_language(language)
    name = "ytMusicQtTranslations"
    existing = app.findChild(QTranslator, name)
    if existing is not None:
        if existing.property("language") == language:
            return
        app.removeTranslator(existing)
        existing.setObjectName("")
        existing.deleteLater()
    if language == DEFAULT_LANGUAGE:
        return
    translator = QTranslator(app)
    directory = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load(f"qtbase_{language}", directory):
        translator.setObjectName(name)
        translator.setProperty("language", language)
        app.installTranslator(translator)
    else:
        translator.deleteLater()


class FluentTheme(QObject):
    changed = Signal()

    def __init__(self, app: QApplication) -> None:
        super().__init__(app)
        self._app = app
        self._mode = "system"
        self._active = ""
        self._template = Template((ASSETS / "fluent.qss").read_text(encoding="utf-8"))
        self._stock_icons = QTemporaryDir()
        if not self._stock_icons.isValid():
            raise OSError(self._stock_icons.errorString())
        self._icons: dict[tuple[str, str, bool], QIcon] = {}
        app.setStyle("Fusion")
        families = QFontDatabase.families()
        family = "Segoe UI Variable" if "Segoe UI Variable" in families else "Segoe UI"
        if family in families:
            font = QFont(family)
            font.setPixelSize(13)
            app.setFont(font)
        app.styleHints().colorSchemeChanged.connect(self._update)
        self._update()

    @property
    def colors(self) -> dict[str, str]:
        return THEMES[self._active]

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        self._mode = mode if mode in THEMES else "system"
        self._update()

    def _update(self, *_: object) -> None:
        if self._mode == "system":
            scheme = self._app.styleHints().colorScheme()
            active = "dark" if scheme == Qt.ColorScheme.Dark else "light"
        else:
            active = self._mode
        if active == self._active:
            return
        self._active = active
        self._icons.clear()
        self._app.setPalette(self._palette())
        self._app.setStyleSheet(self._template.substitute(self.colors | self._control_icons()))
        for widget in self._app.topLevelWidgets():
            if widget.isVisible():
                if widget.windowFlags() & Qt.WindowType.WindowTitleHint:
                    self.caption(widget)
                if isinstance(widget, QMessageBox):
                    self.message_icon(widget)
        self.changed.emit()

    def message_icon(self, box: QMessageBox) -> None:
        style = box.property("fluentMessageIcon")
        if style is None:
            style = {
                QMessageBox.Icon.Information: "info",
                QMessageBox.Icon.Question: "question",
                QMessageBox.Icon.Warning: "warning",
                QMessageBox.Icon.Critical: "error",
            }.get(box.icon())
            box.setProperty("fluentMessageIcon", style)
        if style:
            token = style if style in {"error", "warning"} else "accent"
            icon = self.icon(style, token)
            box.setIconPixmap(icon.pixmap(QSize(34, 34), box.devicePixelRatioF()))

    def _control_icons(self) -> dict[str, str]:
        directory = Path(self._stock_icons.path())
        icons = {}
        for name, color, outline in (
            ("chevron", self.colors["icon"], "M3 5l4 4 4-4"),
            ("checkmark", self.colors["background"], "M2 7l3 3 7-7"),
        ):
            path = directory / f"{self._active}-{name}.svg"
            if not path.is_file():
                path.write_text(
                    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 14 14">'
                    f'<path d="{outline}" stroke="{color}" stroke-width="1.6" fill="none" '
                    'stroke-linecap="round" stroke-linejoin="round"/></svg>',
                    encoding="utf-8",
                )
            icons[name] = path.as_posix()
        return icons

    def _palette(self) -> QPalette:
        palette = QPalette()
        roles = {
            "Window": "background",
            "WindowText": "foreground",
            "Base": "background",
            "AlternateBase": "surface",
            "Text": "foreground",
            "Button": "surface",
            "ButtonText": "foreground",
            "Mid": "border",
            "Shadow": "border",
            "Light": "hover",
            "Dark": "pressed",
            "Highlight": "accent_surface",
            "HighlightedText": "accent",
            "Link": "accent",
            "ToolTipBase": "surface",
            "ToolTipText": "foreground",
            "PlaceholderText": "secondary",
        }
        for role, token in roles.items():
            palette.setColor(QPalette.ColorRole[role], QColor(self.colors[token]))
        for disabled_role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
            palette.setColor(
                QPalette.ColorGroup.Disabled, disabled_role, QColor(self.colors["disabled"])
            )
        return palette

    def caption(self, window: QWidget) -> None:
        if sys.platform != "win32":
            return
        handle = ctypes.c_void_p(int(window.winId()))
        setter = ctypes.windll.dwmapi.DwmSetWindowAttribute
        dark = ctypes.c_int(self._active == "dark")
        setter(handle, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        for attribute, token in ((35, "background"), (36, "foreground")):
            color = QColor(self.colors[token])
            color_ref = ctypes.c_uint(color.red() | color.green() << 8 | color.blue() << 16)
            setter(handle, attribute, ctypes.byref(color_ref), ctypes.sizeof(color_ref))

    def icon(self, name: str, token: str = "icon", *, tile: bool = False) -> QIcon:
        key = name, token, tile
        if key in self._icons:
            return self._icons[key]
        result = QIcon()
        svg = QSvgRenderer(
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
                f'stroke="{self.colors[token]}" stroke-width="1.7" stroke-linecap="round" '
                f'stroke-linejoin="round">{_GLYPHS[name]}</svg>'
            ).encode()
        )
        sizes = (16, 20, 24, 32, 36, 40, 48, 60, 64, 72, 80)
        for size in sizes:
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if tile:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(self.colors["accent_surface"]))
                painter.drawRoundedRect(QRectF(0, 0, size, size), size / 4, size / 4)
            inset = size * 0.20 if tile else 0
            svg.render(painter, QRectF(inset, inset, size - 2 * inset, size - 2 * inset))
            painter.end()
            result.addPixmap(pixmap)
        self._icons[key] = result
        return result


def set_status_tone(widget: QWidget, state: str) -> None:
    widget.setProperty("tone", state)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class NavigationDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index) -> None:
        item = QStyleOptionViewItem(option)
        super().paint(painter, item, index)
        if item.state & QStyle.StateFlag.State_Selected:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(item.palette.highlightedText())
            painter.drawRoundedRect(
                QRectF(item.rect.left(), item.rect.center().y() - 9, 3, 18), 1.5, 1.5
            )
            painter.restore()


class ToggleSwitch(QCheckBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        policy = self.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def minimumSizeHint(self) -> QSize:
        return QSize(120, 24)

    def heightForWidth(self, width: int) -> int:
        text_rect = self.fontMetrics().boundingRect(
            QRect(0, 0, max(1, width - 44), 1000), Qt.TextFlag.TextWordWrap.value, self.text()
        )
        return max(24, text_rect.height() + 4)

    def hitButton(self, position: QPoint) -> bool:
        return self.rect().contains(position)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = app_theme(qt_application()).colors
        enabled = self.isEnabled()
        checked = self.isChecked()
        focus = self.hasFocus()
        painter.setPen(QColor(colors["foreground" if enabled else "disabled"]))
        painter.drawText(
            self.rect().adjusted(44, 0, 0, 0),
            Qt.AlignmentFlag.AlignVCenter.value | Qt.TextFlag.TextWordWrap.value,
            self.text(),
        )
        track = QRectF(2, (self.height() - 16) / 2, 32, 16)
        fill = colors["accent"] if checked and enabled else colors["surface"]
        if enabled and not checked:
            fill = (
                colors["pressed"]
                if self.isDown()
                else colors["hover"]
                if self.underMouse()
                else fill
            )
        painter.setBrush(QColor(fill))
        painter.setPen(
            QColor(colors["accent"] if focus or checked and enabled else colors["disabled"])
        )
        painter.drawRoundedRect(track, 8, 8)
        painter.setPen(Qt.PenStyle.NoPen)
        knob = "background" if checked and enabled else "icon" if enabled else "disabled"
        painter.setBrush(QColor(colors[knob]))
        painter.drawEllipse(QRectF(track.left() + (19 if checked else 3), track.top() + 3, 10, 10))
        painter.end()
