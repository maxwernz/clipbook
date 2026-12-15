"""Native window chrome integration for macOS and Windows 11.

Zero external dependencies:
- macOS: disables Qt's safe-area top margin so content extends cleanly to y=0,
  enables full-size content view with a transparent title bar and an empty
  UnifiedCompact NSToolbar so the native traffic lights sit vertically centered
  inside our 40px top bar (center_y = 19px).
- Windows 11: tints the native DWM title bar and border to match the top bar
  surface while preserving native Snap Layouts, shadows, and DPI handling.
"""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QComboBox, QFrame, QLineEdit, QSpinBox, QWidget,
)

from .theme import THEME

_MAC_FULL_SIZE_CONTENT_VIEW = 1 << 15
_MAC_TITLE_HIDDEN = 1
_MAC_TITLEBAR_SEPARATOR_NONE = 1
_MAC_TOOLBAR_STYLE_UNIFIED_COMPACT = 4

_INTERACTIVE_TYPES = (QAbstractButton, QLineEdit, QComboBox, QSpinBox)


def has_integrated_mac_titlebar() -> bool:
    """True when running on macOS with a real Cocoa window (not offscreen)."""
    if sys.platform != "darwin":
        return False
    app = QApplication.instance()
    return app is None or app.platformName().lower() == "cocoa"


def mac_left_inset(window: QWidget | None = None) -> int:
    """Leading inset in the top bar for macOS traffic lights (0 in fullscreen or non-macOS)."""
    if not has_integrated_mac_titlebar():
        return 0
    if window is not None and window.isFullScreen():
        return 0
    return THEME.mac_traffic_light_inset


def _hex_to_colorref(hex_color: str) -> int:
    """Windows COLORREF is 0x00BBGGRR."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b << 16) | (g << 8) | r


def _apply_macos_chrome(widget: QWidget) -> bool:
    if not has_integrated_mac_titlebar():
        return False
    try:
        objc = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.dylib")
        sel_register = objc.sel_registerName
        sel_register.argtypes = [ctypes.c_char_p]
        sel_register.restype = ctypes.c_void_p
        get_class = objc.objc_getClass
        get_class.argtypes = [ctypes.c_char_p]
        get_class.restype = ctypes.c_void_p

        msg_ptr = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        msg_u64 = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        msg_set_u64 = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64)(("objc_msgSend", objc))
        msg_set_i64 = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64)(("objc_msgSend", objc))
        msg_set_bool = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool)(("objc_msgSend", objc))
        msg_set_ptr = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        msg_ptr_ptr = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(
            ("objc_msgSend", objc)
        )
        msg_str = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)(
            ("objc_msgSend", objc)
        )
        msg_responds = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(
            ("objc_msgSend", objc)
        )

        ns_view = ctypes.c_void_p(int(widget.winId()))
        if not ns_view.value:
            return False
        ns_window = msg_ptr(ns_view, sel_register(b"window"))
        if not ns_window:
            return False

        mask = msg_u64(ns_window, sel_register(b"styleMask"))
        if not (mask & _MAC_FULL_SIZE_CONTENT_VIEW):
            msg_set_u64(ns_window, sel_register(b"setStyleMask:"), mask | _MAC_FULL_SIZE_CONTENT_VIEW)
        msg_set_bool(ns_window, sel_register(b"setTitlebarAppearsTransparent:"), True)
        msg_set_i64(ns_window, sel_register(b"setTitleVisibility:"), _MAC_TITLE_HIDDEN)
        msg_set_bool(ns_window, sel_register(b"setMovableByWindowBackground:"), False)

        sep_sel = sel_register(b"setTitlebarSeparatorStyle:")
        if msg_responds(ns_window, sel_register(b"respondsToSelector:"), sep_sel):
            msg_set_i64(ns_window, sep_sel, _MAC_TITLEBAR_SEPARATOR_NONE)

        # Attach an empty UnifiedCompact NSToolbar once so macOS centers the
        # traffic-light buttons vertically inside our 40px top bar (center_y=19px).
        if not getattr(widget, "_clipbook_mac_toolbar", None):
            ns_string_cls = get_class(b"NSString")
            ident = msg_str(ns_string_cls, sel_register(b"stringWithUTF8String:"), b"ClipbookUnifiedToolbar")
            tb_cls = get_class(b"NSToolbar")
            tb = msg_ptr_ptr(msg_ptr(tb_cls, sel_register(b"alloc")), sel_register(b"initWithIdentifier:"), ident)
            if tb:
                msg_set_bool(tb, sel_register(b"setShowsBaselineSeparator:"), False)
                msg_set_ptr(ns_window, sel_register(b"setToolbar:"), tb)
                tb_style_sel = sel_register(b"setToolbarStyle:")
                if msg_responds(ns_window, sel_register(b"respondsToSelector:"), tb_style_sel):
                    msg_set_i64(ns_window, tb_style_sel, _MAC_TOOLBAR_STYLE_UNIFIED_COMPACT)
                widget._clipbook_mac_toolbar = tb  # keep handle reference
        return True
    except Exception:
        return False


def _apply_windows_chrome(widget: QWidget) -> bool:
    if sys.platform != "win32":
        return False
    app = QApplication.instance()
    if app is not None and app.platformName().lower() != "windows":
        return False
    try:
        hwnd = ctypes.c_void_p(int(widget.winId()))
        dwm = ctypes.windll.dwmapi  # type: ignore[attr-defined]
        for attr, value in (
            (35, _hex_to_colorref(THEME.bg_surface)),  # DWMWA_CAPTION_COLOR
            (36, _hex_to_colorref(THEME.text)),        # DWMWA_TEXT_COLOR
            (34, _hex_to_colorref(THEME.border)),      # DWMWA_BORDER_COLOR
        ):
            color = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(color), ctypes.sizeof(color))
        return True
    except Exception:
        return False


def apply_window_chrome(widget: QWidget) -> bool:
    """Apply platform-native clean titlebar styling to a top-level window."""
    if sys.platform == "darwin":
        return _apply_macos_chrome(widget)
    if sys.platform == "win32":
        return _apply_windows_chrome(widget)
    return False


class WindowDragBar(QFrame):
    """Top-bar container whose empty space and non-interactive labels drag/maximize the window."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._fallback_drag_offset: QPoint | None = None

    def _is_interactive(self, widget: QWidget | None) -> bool:
        cur = widget
        while cur is not None and cur is not self:
            if isinstance(cur, _INTERACTIVE_TYPES):
                return True
            cur = cur.parentWidget()
        return False

    def _begin_window_drag(self, event: QMouseEvent) -> bool:
        win = self.window()
        handle = win.windowHandle()
        if handle is not None and handle.startSystemMove():
            self._fallback_drag_offset = None
            return True
        self._fallback_drag_offset = event.globalPosition().toPoint() - win.frameGeometry().topLeft()
        return True

    def _toggle_maximize(self) -> None:
        win = self.window()
        if win.isMaximized():
            win.showNormal()
        else:
            win.showMaximized()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if not self._is_interactive(child):
                self._begin_window_drag(event)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._fallback_drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.window().move(event.globalPosition().toPoint() - self._fallback_drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._fallback_drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if not self._is_interactive(child):
                self._toggle_maximize()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)


def install_window_chrome_hook(window: QWidget, on_chrome_changed=None) -> None:
    """Prepare native chrome attributes before show and apply native window tweaks on show."""
    is_mac = has_integrated_mac_titlebar()
    app = QApplication.instance()
    is_win = sys.platform == "win32" and (app is None or app.platformName().lower() == "windows")
    if not (is_mac or is_win):
        return
    if is_mac:
        if hasattr(Qt.WidgetAttribute, "WA_ContentsMarginsRespectsSafeArea"):
            window.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
        if hasattr(Qt.WindowType, "NoTitleBarBackgroundHint"):
            window.setWindowFlag(Qt.WindowType.NoTitleBarBackgroundHint, True)

    class _Hook(QWidget):
        def __init__(self, target: QWidget):
            super().__init__(target)
            self.hide()
            self._applied = False
            target.installEventFilter(self)

        def _ensure_applied(self) -> None:
            target = self.parentWidget()
            if target is not None:
                self._applied = apply_window_chrome(target)
                if on_chrome_changed is not None:
                    on_chrome_changed()

        def eventFilter(self, watched, event):
            if watched is self.parent():
                et = event.type()
                if et == QEvent.Type.Show and not self._applied:
                    self._ensure_applied()
                    QTimer.singleShot(0, self._ensure_applied)
                elif et == QEvent.Type.WindowStateChange and on_chrome_changed is not None:
                    on_chrome_changed()
            return False

    _Hook(window)
