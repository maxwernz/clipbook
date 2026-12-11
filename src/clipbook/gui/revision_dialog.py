"""Browse and restore saved Word versions of a module."""

from difflib import unified_diff

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QListWidget, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout,
)

from ..library import Module
from ..module_revision import ModuleRevision, word_history, word_text
from .common import lang_name
from .style import Dropdown


class RevisionDialog(QDialog):
    def __init__(self, module: Module, lang: str, parent):
        super().__init__(parent)
        self.module = module
        self.restored = False
        self.setWindowTitle(f"Versionsverlauf – {module.label(lang)}")
        self.resize(820, 530)

        header = QHBoxLayout()
        header.addWidget(QLabel("Word-Datei"))
        self.language = Dropdown()
        self.language.setAccessibleName("Sprache")
        for code in sorted(set(module.languages()) | module.word_revisions.keys()):
            self.language.addItem(lang_name(code), code)
        self.language.setCurrentIndex(max(0, self.language.findData(lang)))
        self.language.currentIndexChanged.connect(self._load_history)
        header.addWidget(self.language)
        header.addStretch()

        self.versions = QListWidget()
        self.versions.setAccessibleName("Word-Versionen")
        self.versions.currentRowChanged.connect(self._show_revision)
        self.preview = QPlainTextEdit()
        self.preview.setAccessibleName("Textvergleich")
        self.preview.setReadOnly(True)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.versions)
        split.addWidget(self.preview)
        split.setSizes([255, 545])

        self.restore = QPushButton("Version wiederherstellen")
        self.restore.setObjectName("primary")
        self.restore.clicked.connect(self._restore)
        close = QPushButton("Schließen")
        close.clicked.connect(self.accept)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(close)
        actions.addWidget(self.restore)

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(split, 1)
        layout.addLayout(actions)
        self._load_history()

    def _load_history(self) -> None:
        lang = self.language.currentData()
        self.entries = word_history(self.module, lang) if lang else []
        self.versions.clear()
        for entry in self.entries:
            suffix = " · Aktuell" if entry.current else ""
            self.versions.addItem(f"Version {entry.version} · {entry.date}{suffix}\n{entry.note}".rstrip())
        if self.entries:
            self.versions.setCurrentRow(0)
        else:
            self._show_revision(-1)

    def _show_revision(self, row: int) -> None:
        self.restore.setEnabled(False)
        if row < 0:
            self.preview.setPlainText("Für diese Sprache sind keine Word-Versionen gespeichert.")
            return
        entry = self.entries[row]
        try:
            text = word_text(entry.path)
            if row + 1 < len(self.entries):
                previous = self.entries[row + 1]
                diff = "\n".join(unified_diff(word_text(previous.path), text,
                                              f"Version {previous.version}", f"Version {entry.version}", lineterm=""))
                text = diff or "Keine Textänderungen gegenüber der vorherigen Version."
            else:
                text = "\n".join(text)
        except Exception as error:
            self.preview.setPlainText(f"Die Version konnte nicht gelesen werden.\n\n{error}")
            return
        self.preview.setPlainText(text)
        self.restore.setEnabled(not entry.current and self.module.docx_path(self.language.currentData()).exists())

    def _restore(self) -> None:
        entry = self.entries[self.versions.currentRow()]
        if QMessageBox.question(
            self, "Version wiederherstellen",
            f"Version {entry.version} als neue Version speichern? Die aktuelle Version bleibt im Verlauf.",
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            path = self.module.docx_path(self.language.currentData())
            ModuleRevision(path).save(entry.path.read_bytes(), note=f"Version {entry.version} wiederhergestellt")
            self.module = Module.load(self.module.path)
        except Exception as error:
            QMessageBox.warning(self, "Version wiederherstellen", f"Die Version konnte nicht wiederhergestellt werden.\n\n{error}")
            return
        self.restored = True
        self._load_history()
