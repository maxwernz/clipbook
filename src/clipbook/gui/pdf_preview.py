"""In-app review of a generated PDF."""

from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from .style import Dropdown


class PdfPreview(QDialog):
    def __init__(self, path: Path, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(f"PDF-Vorschau – {path.name}")
        available = parent.screen().availableGeometry()
        self.resize(min(960, available.width() - 40), min(850, available.height() - 80))

        self.document = QPdfDocument(self)
        error = self.document.load(str(path))
        page_count = self.document.pageCount()
        self.ready = error == QPdfDocument.Error.None_ and page_count > 0
        if not self.ready:
            return

        self.view = QPdfView(self)
        self.view.setDocument(self.document)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        navigator = self.view.pageNavigator()

        page = QSpinBox()
        page.setRange(1, page_count)
        page.setKeyboardTracking(False)
        page_label = QLabel("Seite")
        page_label.setBuddy(page)
        def jump_to_page(value: int) -> None:
            if navigator.currentPage() != value - 1:
                navigator.jump(value - 1, QPointF(), 0)

        page.valueChanged.connect(jump_to_page)
        navigator.currentPageChanged.connect(lambda index: page.setValue(index + 1))

        zoom = Dropdown()
        zoom.setAccessibleName("Zoom")
        zoom.addItem("Seitenbreite", QPdfView.ZoomMode.FitToWidth)
        zoom.addItem("Ganze Seite", QPdfView.ZoomMode.FitInView)
        for percent in (75, 100, 125, 150, 200):
            zoom.addItem(f"{percent} %", percent)
        zoom.currentIndexChanged.connect(lambda: self._set_zoom(zoom.currentData()))

        close = QPushButton("Schließen")
        close.clicked.connect(self.accept)
        controls = QHBoxLayout()
        controls.addWidget(page_label)
        controls.addWidget(page)
        controls.addWidget(QLabel(f"von {page_count}"))
        controls.addStretch()
        controls.addWidget(zoom)
        controls.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.view, 1)

    def _set_zoom(self, value: QPdfView.ZoomMode | int) -> None:
        if isinstance(value, QPdfView.ZoomMode):
            self.view.setZoomMode(value)
        else:
            self.view.setZoomMode(QPdfView.ZoomMode.Custom)
            self.view.setZoomFactor(value / 100)
