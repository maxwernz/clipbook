"""Reusable UI primitives for Clipbook.

All dialogs, panels, cards, segmented controls, search inputs, badges, and
buttons should be built from these primitives so new features automatically
match the application's visual language.
"""

from __future__ import annotations

import datetime as _dt
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QKeySequence, QPainter, QPen, QPixmap, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSizePolicy, QSplitter,
    QSplitterHandle, QStackedWidget, QToolButton, QVBoxLayout, QWidget, QWidgetAction,
)

from .icons import icon, pixmap
from .theme import (
    BORDER_STRONG, MUTED, TEXT_ON_ACCENT, TEXT_SECONDARY, TEXT_SUBTLE, THEME, rgba,
)

ASSETS = Path(__file__).resolve().parent / "assets"


# ---------------------------------------------------------------- small helpers

def shortcut_tip(text: str, shortcut: str) -> str:
    keys = QKeySequence(shortcut).toString(QKeySequence.SequenceFormat.NativeText)
    return f"{text} ({keys})"


def repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after changing a dynamic property."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def clear_layout(lay) -> None:
    while lay.count():
        item = lay.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def fmt_date(iso: str) -> str:
    try:
        return _dt.datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return iso


def label(text: str = "", name: str | None = None, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def icon_label(name: str, color: str = TEXT_SECONDARY, size: int = 16) -> QLabel:
    lbl = QLabel()
    lbl.setPixmap(pixmap(name, color, size))
    lbl.setFixedSize(size, size)
    return lbl


class TintedBadge(QLabel):
    """Colored icon centered on a soft tinted rounded square (painted cleanly without inline QSS)."""

    def __init__(self, icon_name: str, color: str, box: int = 30, size: int = 16, radius: int = 8):
        super().__init__()
        self._bg = QColor(color)
        self._bg.setAlpha(28)
        self._radius = radius
        self.setPixmap(pixmap(icon_name, color, size))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(box, box)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._bg)
        painter.drawRoundedRect(QRectF(self.rect()), self._radius, self._radius)
        painter.end()
        super().paintEvent(event)


def badge(name: str, color: str, box: int = 30, size: int = 16, radius: int = 8) -> TintedBadge:
    return TintedBadge(name, color, box=box, size=size, radius=radius)


def icon_button(
    name: str,
    tip: str,
    slot=None,
    color: str = TEXT_SECONDARY,
    size: int = 16,
    box: int = 28,
) -> QToolButton:
    b = QToolButton()
    b.setObjectName("iconButton")
    b.setIcon(icon(name, color, size))
    b.setIconSize(QSize(size, size))
    b.setFixedSize(box, box)
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


def action_button(
    text: str,
    *,
    variant: str = "secondary",
    size: str = "md",
    icon_name: str | None = None,
    icon_color: str | None = None,
    slot=None,
    tip: str | None = None,
) -> QPushButton:
    """Standardized push button driven by theme QSS properties.

    Variants: 'primary', 'secondary', 'ghost', 'danger', 'link'.
    Sizes: 'sm', 'md', 'lg'.
    """
    b = QPushButton(text)
    b.setProperty("variant", variant)
    b.setProperty("controlSize", size)
    if icon_name:
        if icon_color is None:
            icon_color = TEXT_ON_ACCENT if variant in ("primary", "danger") else TEXT_SECONDARY
        icon_px = 14 if size == "sm" else 15
        b.setIcon(icon(icon_name, icon_color, icon_px))
        b.setIconSize(QSize(icon_px, icon_px))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    if slot:
        b.clicked.connect(slot)
    return b


def text_button(
    text: str,
    icon_name: str | None = None,
    name: str | None = None,
    slot=None,
    color: str = TEXT_SECONDARY,
) -> QPushButton:
    """Compatibility helper mapping legacy button names to `action_button` variants."""
    variant_map = {"primary": "primary", "flat": "ghost", "link": "link", "danger": "danger"}
    variant = variant_map.get(name or "", "secondary")
    btn = action_button(text, variant=variant, icon_name=icon_name, icon_color=color, slot=slot)
    if name and name not in variant_map:
        btn.setObjectName(name)
    return btn


class HairlineDivider(QFrame):
    """Crisp 1px separator line (horizontal or vertical)."""

    def __init__(self, orientation: Qt.Orientation = Qt.Orientation.Horizontal, length: int | None = None):
        super().__init__()
        self.setObjectName("hairline")
        if orientation == Qt.Orientation.Horizontal:
            self.setFixedHeight(1)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if length is not None:
                self.setFixedWidth(length)
        else:
            self.setFixedWidth(1)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
            if length is not None:
                self.setFixedHeight(length)


class _HairlineSplitterHandle(QSplitterHandle):
    """Paints a crisp 1px hairline inside an easy-to-grab handle hit area."""

    def __init__(self, orientation: Qt.Orientation, parent: QSplitter,
                 left_bg: str, right_bg: str, top_right_bg: str | None = None,
                 topbar_height: int = 0):
        super().__init__(orientation, parent)
        self._left_bg = QColor(left_bg)
        self._right_bg = QColor(right_bg)
        self._top_right_bg = QColor(top_right_bg) if top_right_bg else None
        self._topbar_height = topbar_height
        self._hovered = False

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        w, h = self.width(), self.height()
        mid = w // 2
        if self.orientation() == Qt.Orientation.Horizontal:
            painter.fillRect(0, 0, mid, h, self._left_bg)
            if self._top_right_bg is not None and self._topbar_height > 0:
                th = min(self._topbar_height, h)
                painter.fillRect(mid + 1, 0, w - mid - 1, th, self._top_right_bg)
                if h > th:
                    painter.fillRect(mid + 1, th, w - mid - 1, h - th, self._right_bg)
                painter.fillRect(0, th - 1, w, 1, QColor(THEME.border))
            else:
                painter.fillRect(mid + 1, 0, w - mid - 1, h, self._right_bg)
            line_color = QColor(THEME.accent if self._hovered else THEME.border)
            painter.fillRect(mid, 0, 1 if not self._hovered else 2, h, line_color)
        else:
            painter.fillRect(0, 0, w, h, self._right_bg)
            line_color = QColor(THEME.accent if self._hovered else THEME.border)
            painter.fillRect(0, h // 2, w, 1 if not self._hovered else 2, line_color)
        painter.end()


class _PanelSplitterHandle(QSplitterHandle):
    """Wide drag target with a short, centered grip."""

    def __init__(self, orientation, parent):
        super().__init__(orientation, parent)
        self.setMouseTracking(True)
        self.setAccessibleName("Breite von Bibliothek und Anleitung ändern")

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.update()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        pressed = bool(self.mouseGrabber() is self)
        color = THEME.accent if pressed else THEME.border_hover if self.underMouse() else THEME.border_strong
        painter.setBrush(QColor(color))
        horizontal = self.orientation() == Qt.Orientation.Horizontal
        width = THEME.panel_splitter_grip_width if horizontal else THEME.panel_splitter_grip_length
        height = THEME.panel_splitter_grip_length if horizontal else THEME.panel_splitter_grip_width
        grip = QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)
        radius = THEME.panel_splitter_grip_width / 2
        painter.drawRoundedRect(grip, radius, radius)


class PanelSplitter(QSplitter):
    """Splitter for adjacent cards with an unobtrusive grip."""

    def __init__(self, orientation=Qt.Orientation.Horizontal):
        super().__init__(orientation)
        self.setObjectName("panelSplit")
        self.setHandleWidth(THEME.panel_splitter_hit_width)

    def createHandle(self):
        return _PanelSplitterHandle(self.orientation(), self)


class HairlineSplitter(QSplitter):
    """Horizontal splitter with a razor-thin 1px visual divider and comfortable drag target."""

    def __init__(self, orientation: Qt.Orientation = Qt.Orientation.Horizontal,
                 left_bg: str = THEME.bg_sidebar, right_bg: str = THEME.bg_canvas,
                 top_right_bg: str | None = None, topbar_height: int = 0):
        super().__init__(orientation)
        self._left_bg = left_bg
        self._right_bg = right_bg
        self._top_right_bg = top_right_bg
        self._topbar_height = topbar_height
        self.setHandleWidth(5)

    def createHandle(self) -> QSplitterHandle:  # noqa: N802
        return _HairlineSplitterHandle(
            self.orientation(), self, self._left_bg, self._right_bg,
            self._top_right_bg, self._topbar_height,
        )


def motion_enabled() -> bool:
    hints = QApplication.styleHints()
    return hints.accessibility().motionPreference() != Qt.MotionPreference.ReducedMotion


class _PageFade(QWidget):
    """Fade out the previous page without applying graphics effects to WebEngine."""

    def __init__(self, parent: QWidget, previous: QPixmap):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        self.previous = previous
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(THEME.view_transition_ms)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.animation.setStartValue(1.0)
        self.animation.setEndValue(0.0)
        self.animation.valueChanged.connect(lambda _: self.update())
        self.animation.finished.connect(self.hide)
        self.animation.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.animation.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setOpacity(self.animation.currentValue())
        painter.drawPixmap(0, 0, self.previous)
        painter.end()


class ViewStack(QStackedWidget):
    """Switch focus immediately and briefly dissolve the outgoing view."""

    def setCurrentWidget(self, page: QWidget) -> None:
        current = self.currentWidget()
        if current is page:
            return
        # On a quick second switch, continue from the actual blended frame.
        previous = self.grab() if current and self.isVisible() and motion_enabled() else None
        self._clear_fade()
        super().setCurrentWidget(page)
        if previous is not None and previous.deviceIndependentSize().toSize() == self.size():
            _PageFade(self, previous)

    def _clear_fade(self) -> None:
        for overlay in self.findChildren(_PageFade, options=Qt.FindChildOption.FindDirectChildrenOnly):
            overlay.hide()
            overlay.deleteLater()

    def resizeEvent(self, event):
        self._clear_fade()
        super().resizeEvent(event)


class SidebarViewport(QWidget):
    """Clip the sidebar during a slide so its controls keep their normal widths."""

    def __init__(self, panel: QWidget):
        super().__init__()
        self.panel = panel
        panel.setParent(self)
        self.setMinimumWidth(THEME.sidebar_min_width)
        self.slide_width = 0

    def layout_panel(self) -> None:
        width = max(self.width(), self.slide_width)
        self.panel.setGeometry(0, 0, width, self.height())

    def resizeEvent(self, event):
        self.layout_panel()
        super().resizeEvent(event)


class ElidedLabel(QLabel):
    """Single- or multi-line label that elides with '…' when narrow and shows full text as tooltip."""

    def __init__(self, text: str = "", name: str | None = None, lines: int = 1):
        super().__init__()
        if name:
            self.setObjectName(name)
        self._full = ""
        self._lines = lines
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setWordWrap(lines > 1)
        if lines > 1:
            self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt naming)
        self._full = text or ""
        self._update()

    def fullText(self) -> str:  # noqa: N802
        return self._full

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update()

    def minimumSizeHint(self):
        sh = super().minimumSizeHint()
        sh.setWidth(20)
        return sh

    def _update(self) -> None:
        fm = self.fontMetrics()
        width = max(self.width() - 2, 10)
        if self._lines == 1:
            shown = fm.elidedText(self._full, Qt.TextElideMode.ElideRight, width)
        else:
            words, lines, cur = self._full.split(), [], ""
            for w in words:
                trial = f"{cur} {w}".strip()
                if fm.horizontalAdvance(trial) <= width or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = w
            lines.append(cur)
            if len(lines) > self._lines:
                lines = lines[:self._lines - 1] + [" ".join(lines[self._lines - 1:])]
            lines = [fm.elidedText(line, Qt.TextElideMode.ElideRight, width) for line in lines]
            shown = "\n".join(lines)
        super().setText(shown)
        self.setToolTip(self._full if shown.replace("\n", " ") != self._full else "")


class BrandMark(QLabel):
    """Text-only title in the sidebar's draggable header."""

    def __init__(self, title: str = "Clipbook"):
        super().__init__(title)
        self.setObjectName("brandTitle")
        self.setToolTip("Profi L-Clip GmbH · Verpackungstechnik")


class InlineTitleEdit(QLineEdit):
    """Inline-editable top-bar title that hugs its text so surrounding bar space stays draggable."""

    def __init__(self, min_width: int = 90, max_width: int = 380):
        super().__init__()
        self._min_w = min_width
        self._max_w = max_width
        self.setObjectName("titleEdit")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.textChanged.connect(self._fit_width)
        self._fit_width()

    def _fit_width(self) -> None:
        sample = self.text() or self.placeholderText() or "Unbenannt"
        width = self.fontMetrics().horizontalAdvance(sample) + 22
        self.setFixedWidth(max(self._min_w, min(self._max_w, width)))


class LogoLabel(QLabel):
    """Profil-Clip logo, scaled sharply to the available width."""

    def __init__(self, max_height: int = 24):
        super().__init__()
        self._src = QPixmap(str(ASSETS / "logo.png"))
        self._max_height = max_height
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setToolTip("Profi L-Clip GmbH · Verpackungstechnik")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._apply(self.width())

    def _apply(self, width: int) -> None:
        if self._src.isNull() or width <= 0:
            return
        dpr = self.devicePixelRatioF() or 1.0
        pm = self._src.scaled(
            round(width * dpr),
            round(self._max_height * dpr),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        pm.setDevicePixelRatio(dpr)
        self.setPixmap(pm)
        self.setFixedHeight(round(pm.height() / dpr))


# ---------------------------------------------------------------- controls

class SearchField(QLineEdit):
    """Unified search input with leading icon and clear button."""

    def __init__(self, placeholder: str = "Suchen …", subtle: bool = False, compact: bool = False):
        super().__init__()
        self.setObjectName("searchField")
        if subtle:
            self.setProperty("subtle", True)
        if compact:
            self.setProperty("compact", True)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.addAction(icon("search", TEXT_SUBTLE, 14), QLineEdit.ActionPosition.LeadingPosition)


class SegmentedControl(QFrame):
    """Modern pill-track segmented control (used for language & mode switches)."""

    changed = Signal(object)

    def __init__(self, parent: QWidget | None = None, size: str = "md"):
        super().__init__(parent)
        self._size = size
        self.setObjectName("segmentedTrack")
        self.setProperty("controlSize", size)
        self.setFixedHeight(THEME.btn_height_sm if size == "sm" else THEME.btn_height_md)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._layout = QHBoxLayout(self)
        margin = 2 if size == "sm" else 3
        self._layout.setContentsMargins(margin, margin, margin, margin)
        self._layout.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._values: list[object] = []

    def set_items(self, items: list[tuple[str, object, str]], current: object = None) -> None:
        """Populate with `(label, value, tooltip)` tuples."""
        for btn in list(self._group.buttons()):
            self._group.removeButton(btn)
        clear_layout(self._layout)
        self._values = []
        for idx, (text, value, tip) in enumerate(items):
            btn = QPushButton(text)
            btn.setObjectName("segmentedBtn")
            btn.setProperty("controlSize", self._size)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if tip:
                btn.setToolTip(tip)
            btn.setChecked(value == current)
            btn.clicked.connect(lambda _=False, v=value: self.changed.emit(v))
            self._group.addButton(btn, idx)
            self._layout.addWidget(btn)
            self._values.append(value)

    def set_current(self, value: object) -> None:
        for idx, v in enumerate(self._values):
            if v == value:
                btn = self._group.button(idx)
                if btn is not None:
                    btn.setChecked(True)
                return

    def current_value(self) -> object:
        idx = self._group.checkedId()
        return self._values[idx] if 0 <= idx < len(self._values) else None

    def buttons(self) -> list[QPushButton]:
        return list(self._group.buttons())  # type: ignore[return-value]


class StatusPill(QLabel):
    """Compact metadata or status pill badge."""

    def __init__(self, text: str = "", tone: str = "neutral"):
        super().__init__(text)
        self.setObjectName("statusPill")
        self.setProperty("tone", tone)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_tone(self, tone: str) -> None:
        self.setProperty("tone", tone)
        repolish(self)


class EmptyState(QWidget):
    """Centered empty-state placeholder with icon, title, optional hint and CTA."""

    def __init__(
        self,
        icon_name: str,
        title: str,
        hint: str = "",
        action_text: str | None = None,
        on_action=None,
    ):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(THEME.space_lg, THEME.space_xl, THEME.space_lg, THEME.space_xl)
        lay.setSpacing(THEME.space_sm)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic = badge(icon_name, TEXT_SUBTLE, box=40, size=20, radius=10)
        lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignHCenter)
        t = label(title, "emptyTitle", wrap=True)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)
        if hint:
            h = label(hint, "hint", wrap=True)
            h.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(h)
        if action_text and on_action:
            lay.addSpacing(THEME.space_xs)
            lay.addWidget(action_button(action_text, variant="secondary", size="sm", slot=on_action),
                          0, Qt.AlignmentFlag.AlignHCenter)


def card(padding: tuple[int, int, int, int] = (18, 14, 18, 16), spacing: int = 10) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(*padding)
    lay.setSpacing(spacing)
    return frame, lay


def sub_card(padding: tuple[int, int, int, int] = (14, 12, 14, 12), spacing: int = 8) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("subCard")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(*padding)
    lay.setSpacing(spacing)
    return frame, lay


def step_header(num: str, title: str) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(8)
    n = label(num, "stepNumber", wrap=False)
    n.setAlignment(Qt.AlignmentFlag.AlignCenter)
    row.addWidget(n)
    row.addWidget(label(title, "sectionTitle", wrap=False))
    row.addStretch()
    return row


class DropZone(QLabel):
    """Drag-and-drop file picker styled via the `[dragActive]` dynamic property."""

    file_dropped = Signal(Path)

    EMPTY = (
        "<b>Word-Datei hierher ziehen</b><br>"
        f"<span style='color:{MUTED}'>oder klicken, um eine Datei auszuwählen (.docx)</span>"
    )

    def __init__(self, dialog_title: str = "Word-Datei wählen", file_filter: str = "Word (*.docx)"):
        super().__init__(self.EMPTY)
        self._dialog_title = dialog_title
        self._file_filter = file_filter
        self.setObjectName("dropZone")
        self.setProperty("dragActive", False)
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(86)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _set_active(self, active: bool) -> None:
        if bool(self.property("dragActive")) != active:
            self.setProperty("dragActive", active)
            repolish(self)

    def mouseReleaseEvent(self, e):
        f, _ = QFileDialog.getOpenFileName(self, self._dialog_title, "", self._file_filter)
        if f:
            self.file_dropped.emit(Path(f))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            self._set_active(True)
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._set_active(False)

    def dropEvent(self, e):
        self._set_active(False)
        urls = e.mimeData().urls()
        if urls:
            self.file_dropped.emit(Path(urls[0].toLocalFile()))


# ---------------------------------------------------------------- popups & dropdowns

class PopupMenu(QMenu):
    """Crisp rounded popup menu with native OS drop shadow and clean section headers."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def add_section(self, title: str) -> QWidgetAction:
        """Add a subtle uppercase caption header inside the menu."""
        wa = QWidgetAction(self)
        lbl = label(title.upper(), "menuSection")
        wa.setDefaultWidget(lbl)
        self.addAction(wa)
        return wa

    def add_item(self, icon_name: str | None, text: str, slot=None, color: str = TEXT_SECONDARY):
        """Add a menu action with a crisp 15px Retina line icon."""
        if icon_name:
            action = self.addAction(icon(icon_name, color, 15), text)
        else:
            action = self.addAction(text)
        if slot is not None:
            action.triggered.connect(lambda _=False, cb=slot: cb())
        return action


class _ComboPopupPainter(QObject):
    def eventFilter(self, widget: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Paint:
            with QPainter(widget) as painter:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                rect = QRectF(widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
                painter.setPen(QPen(QColor(BORDER_STRONG), 1.0))
                painter.setBrush(widget.palette().base())
                painter.drawRoundedRect(rect, THEME.radius_lg, THEME.radius_lg)
        return False


class Dropdown(QComboBox):
    """Rounded combo box whose popup paints a crisp bordered surface with clean offset."""

    def showPopup(self) -> None:
        popup = self.view().window()
        if not popup.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground):
            popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            painter = _ComboPopupPainter(popup)
            popup.installEventFilter(painter)
        super().showPopup()
        # Add a crisp 4px visual separation between the trigger field and its popup
        if popup.y() >= self.mapToGlobal(self.rect().bottomLeft()).y() - 2:
            popup.move(popup.x(), popup.y() + 4)
        else:
            popup.move(popup.x(), popup.y() - 4)


# ---------------------------------------------------------------- base dialog

class BaseDialog(QDialog):
    """Consistent foundation for all Clipbook dialogs.

    Provides uniform margins, an optional crisp header (title + subtitle + right
    slot), a flexible `body` layout, and a right-aligned `footer` bar with
    equal-height buttons.
    """

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        title: str = "",
        subtitle: str = "",
        window_title: str | None = None,
        icon_name: str | None = None,
        icon_color: str = THEME.accent,
        header_right: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(window_title or title or "Clipbook")
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(THEME.space_xl, 20, THEME.space_xl, 20)
        self._root.setSpacing(THEME.space_lg)

        if title or subtitle or header_right is not None:
            head = QHBoxLayout()
            head.setSpacing(THEME.space_md)
            if icon_name:
                head.addWidget(badge(icon_name, icon_color, box=36, size=18, radius=9),
                               0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(3)
            if title:
                self.title_label = label(title, "title")
                col.addWidget(self.title_label)
            if subtitle:
                self.subtitle_label = label(subtitle, "subtitle", wrap=True)
                col.addWidget(self.subtitle_label)
            head.addLayout(col, 1)
            if header_right is not None:
                head.addWidget(header_right, 0, Qt.AlignmentFlag.AlignVCenter)
            self._root.addLayout(head)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(THEME.space_md)
        self._root.addLayout(self.body, 1)

        self.footer = QHBoxLayout()
        self.footer.setContentsMargins(0, 4, 0, 0)
        self.footer.setSpacing(THEME.space_sm)
        self.footer.addStretch()
        self._root.addLayout(self.footer)

    def add_footer_button(
        self,
        text: str,
        *,
        variant: str = "secondary",
        icon_name: str | None = None,
        slot=None,
        enabled: bool = True,
    ) -> QPushButton:
        btn = action_button(text, variant=variant, size="md", icon_name=icon_name, slot=slot)
        btn.setEnabled(enabled)
        self.footer.addWidget(btn)
        return btn


# ---------------------------------------------------------------- diff highlighter

class DiffHighlighter(QSyntaxHighlighter):
    """Colors unified diff output (+ added, - removed, @@ hunk headers)."""

    def __init__(self, document):
        super().__init__(document)
        self._add = QTextCharFormat()
        self._add.setForeground(QColor(THEME.diff_add_fg))
        self._add.setBackground(QColor(THEME.diff_add_bg))

        self._del = QTextCharFormat()
        self._del.setForeground(QColor(THEME.diff_del_fg))
        self._del.setBackground(QColor(THEME.diff_del_bg))

        self._hunk = QTextCharFormat()
        self._hunk.setForeground(QColor(THEME.diff_hunk_fg))
        self._hunk.setFontWeight(QFont.Weight.DemiBold)

        self._meta = QTextCharFormat()
        self._meta.setForeground(QColor(THEME.muted))

    def highlightBlock(self, text: str) -> None:  # noqa: N802
        if text.startswith("+++") or text.startswith("---"):
            self.setFormat(0, len(text), self._meta)
        elif text.startswith("+"):
            self.setFormat(0, len(text), self._add)
        elif text.startswith("-"):
            self.setFormat(0, len(text), self._del)
        elif text.startswith("@@"):
            self.setFormat(0, len(text), self._hunk)


def monospace_font(size: int = THEME.font_caption) -> QFont:
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPixelSize(size)
    return font


def soft_tint_css(color: str, alpha: float = 0.12) -> str:
    return rgba(color, alpha)
