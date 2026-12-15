"""Offline DOCX editor for a library module."""

import base64
import os
import sys
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QVBoxLayout

from ..library import Module
from ..module_revision import ModuleRevision
from .common import open_module_in_word
from .components import Dropdown, HairlineDivider, action_button

EDITOR_ASSETS = Path(__file__).resolve().parents[3] / "word-editor" / "dist"


def prepare_word_editor() -> None:
    if (EDITOR_ASSETS / "index.html").is_file():
        if sys.platform == "darwin":
            # Use WebEngine's accelerated backing store from the first show. Otherwise
            # Qt recreates the NSWindow when the first embedded document opens.
            os.environ.setdefault("QT_WIDGETS_RHI", "1")
        # Qt WebEngine must be imported before QApplication is initialized.
        from . import word_webview  # noqa: F401


class _EditorBridge(QObject):
    loadRequested = Signal(int, str, str)
    unloadRequested = Signal()
    exportRequested = Signal(int)
    initialized = Signal()
    ready = Signal(int)
    changed = Signal(int)
    failed = Signal(int, str)
    exported = Signal(int, str, str)

    @Slot()
    def editorReady(self):
        self.initialized.emit()

    @Slot(int)
    def documentReady(self, generation):
        self.ready.emit(generation)

    @Slot(int)
    def documentChanged(self, generation):
        self.changed.emit(generation)

    @Slot(int, str)
    def loadError(self, generation, error):
        self.failed.emit(generation, error)

    @Slot(int, str, str)
    def exportFinished(self, request, encoded, error):
        self.exported.emit(request, encoded, error)


class ModuleEditor(QFrame):
    back_requested = Signal()
    saved = Signal()
    history_requested = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.module: Module | None = None
        self.revision: ModuleRevision | None = None
        self.dirty = False
        self._generation = 0
        self._document_ready = False
        self._page_ready = False
        self._save_request = 0
        self._saving = False
        self._view = None

        self.bridge = _EditorBridge(self)
        self.bridge.initialized.connect(self._page_loaded)
        self.bridge.ready.connect(self._document_loaded)
        self.bridge.changed.connect(self._document_changed)
        self.bridge.failed.connect(self._document_failed)

        self.layout_root = QVBoxLayout(self)
        self.layout_root.setContentsMargins(16, 14, 16, 14)
        self.layout_root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        back = action_button("Zurück zur Bibliothek", variant="ghost", size="sm",
                             icon_name="chevron-left", slot=self.back_requested)
        head.addWidget(back)
        head.addStretch()
        self.history_button = action_button("Verlauf", variant="secondary", size="sm",
                                            icon_name="history", slot=self._show_history)
        head.addWidget(self.history_button)
        self.language = Dropdown()
        self.language.setAccessibleName("Sprache des Bausteins")
        self.language.activated.connect(self._change_language)
        head.addWidget(self.language)
        self.layout_root.addLayout(head)

        self.title = QLabel()
        self.title.setObjectName("panelTitle")
        self.title.setWordWrap(True)
        self.layout_root.addWidget(self.title)

        self.status = QLabel()
        self.status.setObjectName("hint")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.layout_root.addStretch(1)
        self.layout_root.addWidget(self.status)
        self.layout_root.addWidget(HairlineDivider())

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.external = action_button("In Word öffnen", variant="secondary", size="md",
                                      icon_name="word", slot=self._open_word)
        actions.addWidget(self.external)
        reload_button = action_button("Neu laden", variant="ghost", size="md",
                                      icon_name="refresh", slot=self._reload)
        actions.addWidget(reload_button)
        actions.addStretch()
        self.save_button = action_button("Speichern", variant="primary", size="md", slot=self.save)
        self.save_button.setEnabled(False)
        actions.addWidget(self.save_button)
        self.layout_root.addLayout(actions)

        shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.save)

    def open(self, module: Module, preferred_language: str) -> None:
        self.module = module
        self.language.clear()
        for code in module.languages():
            self.language.addItem(code.upper(), code)
        index = self.language.findData(preferred_language)
        if index >= 0:
            self.language.setCurrentIndex(index)
        self._load_document()

    def unload(self) -> None:
        self._generation += 1
        self._document_ready = False
        self.revision = None
        self.dirty = False
        self.save_button.setEnabled(False)
        if self._page_ready:
            self.bridge.unloadRequested.emit()

    def _load_document(self) -> None:
        self.unload()
        code = self.language.currentData()
        self.title.setText(self.module.label(code or "de"))
        self.external.setEnabled(bool(code))
        self.history_button.setEnabled(bool(code) or bool(self.module.word_revisions))
        if self._view is not None:
            self._view.setVisible(bool(code))
        if not code:
            self.status.setText("Keine Word-Datei verfügbar.")
            return
        if not (EDITOR_ASSETS / "index.html").is_file():
            self.status.setText("Offline-Editor fehlt. Im Quellprojekt npm ci und npm run build im Ordner word-editor ausführen.")
            return
        try:
            self.revision = ModuleRevision(self.module.docx_path(code))
            if self._view is None:
                from .word_webview import WordWebView
                self._view = WordWebView(EDITOR_ASSETS, self.bridge, self)
                self._view.loadFinished.connect(self._shell_loaded)
                self._view.page().renderProcessTerminated.connect(self._renderer_stopped)
                self.layout_root.removeItem(self.layout_root.itemAt(2))
                self.layout_root.insertWidget(2, self._view, 1)
        except (ImportError, OSError) as error:
            self.status.setText(f"Die Word-Datei konnte nicht geöffnet werden. {error}")
            return
        self.status.setText("Word-Datei wird geladen …")
        self._send_document()

    def _shell_loaded(self, ok: bool) -> None:
        if not ok:
            self._page_ready = False
            self.status.setText("Der Offline-Editor konnte nicht geladen werden.")

    def _renderer_stopped(self, *_):
        self._page_ready = self._document_ready = False
        self.save_button.setEnabled(False)
        self.status.setText("Der Offline-Editor wurde beendet. Bitte den Baustein neu laden.")

    def _page_loaded(self) -> None:
        self._page_ready = True
        self._send_document()

    def _send_document(self) -> None:
        if self._page_ready and self.revision is not None:
            encoded = base64.b64encode(self.revision.original).decode("ascii")
            self.bridge.loadRequested.emit(self._generation, self.revision.path.name, encoded)

    def _document_loaded(self, generation: int) -> None:
        if generation == self._generation:
            self._document_ready = True
            self.status.setText(f"Version {self.module.version} · {self.revision.path.name}")

    def _document_changed(self, generation: int) -> None:
        if generation == self._generation and self._document_ready:
            self.dirty = True
            self.save_button.setEnabled(not self._saving)
            self.status.setText("Ungespeicherte Änderungen")

    def _document_failed(self, generation: int, error: str) -> None:
        if generation == self._generation and not self._document_ready:
            self.status.setText(f"Die Word-Datei konnte nicht geladen werden. {error}")

    def save(self) -> bool:
        if not self.dirty:
            return True
        if self._saving or not self._document_ready:
            return False
        self._saving = True
        self._save_request += 1
        request = self._save_request
        self.setEnabled(False)
        self.status.setText("Word-Datei wird gespeichert …")
        result = []
        loop = QEventLoop(self)
        timeout = QTimer(loop)
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)

        def receive(token: int, encoded: str, error: str) -> None:
            if token == request:
                result.append((encoded, error))
                loop.quit()

        self.bridge.exported.connect(receive)
        try:
            timeout.start(15000)
            self.bridge.exportRequested.emit(request)
            loop.exec()
            encoded, error = result[0] if result else ("", "Der Word-Export hat nicht geantwortet.")
            if error:
                raise ValueError(error)
            version = self.revision.save(base64.b64decode(encoded, validate=True))
        except Exception as error:
            self.status.setText("Ungespeicherte Änderungen")
            QMessageBox.warning(self, "Baustein bearbeiten", f"Speichern fehlgeschlagen.\n\n{error}")
            return False
        finally:
            self.bridge.exported.disconnect(receive)
            self.setEnabled(True)
            self._saving = False

        self.module = Module.load(self.module.path)
        self.dirty = False
        self.save_button.setEnabled(False)
        self.status.setText(f"Version {version} gespeichert.")
        self.saved.emit()
        return True

    def refresh_external_change(self) -> None:
        if self.dirty:
            self.status.setText("Die Word-Datei wurde extern geändert. Bitte den Baustein neu laden.")
        else:
            self.module = Module.load(self.module.path)
            self._load_document()

    def confirm_leave(self) -> bool:
        if self._saving:
            return False
        if not self.dirty:
            return True
        choice = QMessageBox.question(
            self, "Ungespeicherte Änderungen", "Änderungen am Baustein speichern?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if choice == QMessageBox.StandardButton.Save:
            return self.save()
        return choice == QMessageBox.StandardButton.Discard

    def _change_language(self, index: int) -> None:
        if self.revision:
            self.language.setCurrentIndex(self.language.findData(self.revision.path.stem))
        if self.confirm_leave():
            self.language.setCurrentIndex(index)
            self._load_document()

    def _reload(self) -> None:
        if self.confirm_leave():
            self.module = Module.load(self.module.path)
            self._load_document()
            if self._view is not None and not self._page_ready:
                self._view.reload()

    def _open_word(self) -> None:
        if self.dirty and not self.save():
            return
        open_module_in_word(self.module.docx_path(self.language.currentData()), self)

    def _show_history(self) -> None:
        self.history_requested.emit(self.module.id, self.language.currentData() or "")
