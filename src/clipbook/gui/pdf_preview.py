"""In-app review of a generated PDF (embedded workspace view + dialog wrapper)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QHBoxLayout, QSpinBox, QVBoxLayout, QWidget

from .chrome import WindowDragBar, mac_left_inset
from .common import open_path
from .components import (
    shortcut_tip, BaseDialog, Dropdown, HairlineDivider, StatusPill, action_button,
    icon_button, label,
)
from .theme import TEXT_SECONDARY, THEME


class PdfPreviewView(QWidget):
    """Full-workspace in-app PDF viewer with a unified 40px top bar."""

    back_requested = Signal()
    sidebar_toggle_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._path: Path | None = None
        self._sidebar_collapsed = False
        self.ready = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Unified 40px top bar
        self.header_bar = WindowDragBar()
        self.header_bar.setObjectName("workspaceHeader")
        self.header_bar.setFixedHeight(THEME.topbar_height)
        self._hl = QHBoxLayout(self.header_bar)
        self._hl.setContentsMargins(14, 0, 12, 0)
        self._hl.setSpacing(8)

        self.sidebar_open_btn = icon_button(
            "sidebar", shortcut_tip("Seitenleiste einblenden", "Ctrl+\\"),
            self.sidebar_toggle_requested.emit, TEXT_SECONDARY, size=15, box=26,
        )
        self.sidebar_open_btn.hide()
        self._hl.addWidget(self.sidebar_open_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._hl.addWidget(
            action_button("Zurück", variant="ghost", size="sm",
                          icon_name="chevron-left", slot=self.back_requested.emit),
            0, Qt.AlignmentFlag.AlignVCenter,
        )
        self._hl.addWidget(HairlineDivider(Qt.Orientation.Vertical, length=16),
                           0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addWidget(label("PDF-Vorschau", "panelTitle"), 0, Qt.AlignmentFlag.AlignVCenter)
        self.file_pill = StatusPill("", tone="neutral")
        self._hl.addWidget(self.file_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addStretch(1)

        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, 1)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.setFixedWidth(68)
        page_lbl = label("Seite", "hint")
        page_lbl.setBuddy(self.page_spin)
        self.page_total = label("von 1", "hint")

        self.zoom = Dropdown()
        self.zoom.setAccessibleName("Zoom")
        self.zoom.addItem("Seitenbreite", QPdfView.ZoomMode.FitToWidth)
        self.zoom.addItem("Ganze Seite", QPdfView.ZoomMode.FitInView)
        for percent in (75, 100, 125, 150, 200):
            self.zoom.addItem(f"{percent} %", percent)

        self.open_ext_btn = icon_button(
            "external", "PDF in externem Viewer öffnen",
            self._open_external, TEXT_SECONDARY, size=15, box=28,
        )
        self.open_dir_btn = icon_button(
            "folder", "Ausgabeordner öffnen",
            self._open_folder, TEXT_SECONDARY, size=15, box=28,
        )

        self._hl.addWidget(page_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addWidget(self.page_spin, 0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addWidget(self.page_total, 0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addWidget(HairlineDivider(Qt.Orientation.Vertical, length=16),
                           0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addWidget(self.zoom, 0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addWidget(self.open_ext_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addWidget(self.open_dir_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(self.header_bar)

        self.document = QPdfDocument(self)
        self.view = QPdfView(self)
        self.view.setDocument(self.document)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        outer.addWidget(self.view, 1)

        nav = self.view.pageNavigator()
        self.page_spin.valueChanged.connect(self._jump_to_page)
        nav.currentPageChanged.connect(lambda idx: self.page_spin.setValue(idx + 1))
        self.zoom.currentIndexChanged.connect(lambda: self._set_zoom(self.zoom.currentData()))

    def load_pdf(self, path: Path) -> bool:
        self._path = path
        self.document.close()
        error = self.document.load(str(path))
        page_count = self.document.pageCount()
        self.ready = error == QPdfDocument.Error.None_ and page_count > 0
        if not self.ready:
            return False
        self.file_pill.setText(path.name)
        self.file_pill.setToolTip(str(path))
        self.page_spin.blockSignals(True)
        self.page_spin.setRange(1, page_count)
        self.page_spin.setValue(1)
        self.page_spin.blockSignals(False)
        self.page_total.setText(f"von {page_count}")
        self.zoom.setCurrentIndex(0)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self.view.pageNavigator().jump(0, QPointF(), 0)
        return True

    def unload(self) -> None:
        self.document.close()
        self._path = None
        self.ready = False

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        self._sidebar_collapsed = collapsed
        self.sidebar_open_btn.setVisible(collapsed)
        self.sync_chrome_inset()

    def sync_chrome_inset(self) -> None:
        inset = mac_left_inset(self.window()) if self._sidebar_collapsed else 0
        self._hl.setContentsMargins(inset or 14, 0, 12, 0)

    def _jump_to_page(self, value: int) -> None:
        nav = self.view.pageNavigator()
        if nav.currentPage() != value - 1:
            nav.jump(value - 1, QPointF(), 0)

    def _set_zoom(self, value: QPdfView.ZoomMode | int) -> None:
        if isinstance(value, QPdfView.ZoomMode):
            self.view.setZoomMode(value)
        else:
            self.view.setZoomMode(QPdfView.ZoomMode.Custom)
            self.view.setZoomFactor(value / 100)

    def _open_external(self) -> None:
        if self._path is not None:
            open_path(self._path)

    def _open_folder(self) -> None:
        if self._path is not None:
            open_path(self._path.parent)


class PdfPreview(BaseDialog):
    """Standalone modal wrapper around `PdfPreviewView` for compatibility."""

    def __init__(self, path: Path, parent: QWidget):
        super().__init__(
            parent,
            title="PDF-Vorschau",
            subtitle=path.name,
            window_title=f"PDF-Vorschau – {path.name}",
            icon_name="pdf",
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        available = parent.screen().availableGeometry()
        self.resize(min(980, available.width() - 40), min(860, available.height() - 80))
        self.panel = PdfPreviewView(self)
        self.panel.header_bar.hide()
        self.ready = self.panel.load_pdf(path)
        self.document = self.panel.document
        self.view = self.panel.view
        self.body.addWidget(self.panel, 1)
        self.add_footer_button("Schließen", variant="secondary", slot=self.accept)
