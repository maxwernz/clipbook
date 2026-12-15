"""Desktop host for the panel designer. Editor assets stay in a private preview."""
from __future__ import annotations

import json
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QVBoxLayout

from ..panel.export import build_panel
from ..panel.layout import save_changes
from .chrome import WindowDragBar, mac_left_inset
from .components import action_button
from .theme import THEME


ASSETS = Path(__file__).parents[1] / "panel" / "designer"


def review_export(parent, folder: Path, finished):
    """Measure the exported document without displaying another window."""
    page = QWebEnginePage(parent)
    script = (ASSETS / "review.js").read_text("utf-8")

    def complete(raw):
        page.deleteLater()
        finished(json.loads(raw) if raw else ["Automatische Layoutprüfung fehlgeschlagen"])

    def loaded(ok):
        if ok:
            page.runJavaScript(script + "\nJSON.stringify(PanelReview.audit(PanelReview.collect()).map(PanelReview.description))",
                               complete)
        else:
            complete(None)

    page.loadFinished.connect(loaded)
    page.load(QUrl.fromLocalFile(str(folder / "index.html")))


class DesignerSession:
    def __init__(self, lib, machine, out_dir, log):
        self.temp = tempfile.TemporaryDirectory(prefix="clipbook-panel-")
        self.lib = lib
        self.machine = machine
        result = build_panel(lib, machine, Path(self.temp.name), log)
        folder = result.folder
        self.folder = folder
        self.issues = result.issues
        raw = (folder / "data.js").read_text("utf-8")
        self.manual = json.loads(raw.removeprefix("window.MANUAL = ").rstrip().removesuffix(";"))
        if not any(pages for c in self.manual["components"] for pages in c["pages"].values()):
            raise ValueError("Keine bearbeitbaren Kapitel in dieser Anleitung.")
        for file in ASSETS.glob("*.*"):
            shutil.copyfile(file, folder / file.name)
        tokens = []
        for key, value in asdict(THEME).items():
            unit = "ms" if key.endswith("_ms") else "px"
            tokens.append(f"--ui-{key}:{value}{unit if isinstance(value, int) else ''}")
        (folder / "theme.css").write_text(":root{" + ";".join(tokens) + "}", "utf-8")
        html = (folder / "index.html").read_text("utf-8")
        html = html.replace("<head>", """<head>
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'">
<link rel="stylesheet" href="theme.css">
<link rel="stylesheet" href="designer.css">""")
        html = html.replace('<script src="app.js">',
                            '<script src="review.js"></script><script src="designer.js"></script><script src="app.js">')
        (folder / "designer.html").write_text(html, "utf-8")


class PanelDesigner(QFrame):
    leave = Signal(bool)

    def __init__(self, win, session):
        super().__init__()
        self.session = session
        self.dirty = self.saving = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        bar = WindowDragBar()
        bar.setObjectName("workspaceHeader")
        bar.setFixedHeight(THEME.topbar_height)
        row = QHBoxLayout(bar)
        row.setContentsMargins(mac_left_inset(win) or THEME.header_padding, 0, THEME.space_md, 0)
        row.setSpacing(THEME.space_sm)
        row.addWidget(action_button("← Zurück", size="sm", slot=self.back))
        row.addWidget(QLabel("Panel-Designer  ·  " + session.machine.name))
        row.addStretch()
        self.status = QLabel("Vorschau wird geladen …")
        row.addWidget(self.status)
        self.save_btn = action_button("Speichern", size="sm", slot=self.save)
        self.export_btn = action_button("Speichern und exportieren", variant="primary", size="sm",
                                        slot=lambda: self.save(export=True))
        for button in (self.save_btn, self.export_btn):
            button.setEnabled(False)
            row.addWidget(button)
        outer.addWidget(bar)
        self.web = QWebEngineView()
        self.web.setAcceptDrops(False)
        self.web.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        outer.addWidget(self.web)
        self.web.titleChanged.connect(self._state)
        self.web.loadFinished.connect(self._loaded)
        url = QUrl.fromLocalFile(str(session.folder / "designer.html"))
        url.setQuery("lang=" + session.machine.language)
        self.web.load(url)
        QShortcut(QKeySequence.StandardKey.Save, self, activated=self.save)

    def _loaded(self, ok):
        if not ok or not self.web.title().startswith("Panel-Designer"):
            self.status.setText("Designer konnte nicht geladen werden")

    def _state(self, title):
        if not title.startswith("Panel-Designer"):
            return
        self.dirty = title.endswith("*")
        self.status.setText("Ungespeichert" if self.dirty else "Gespeichert")
        self.save_btn.setEnabled(self.dirty)
        self.export_btn.setEnabled(True)

    def save(self, *, export=False, close=False):
        if self.saving or not self.export_btn.isEnabled():
            return
        self.saving = True
        self.status.setText("Prüfe alle Sprachen …" if export else "Speichere …")
        self.web.setEnabled(False)

        def finish(raw):
            self.saving = False
            self.web.setEnabled(True)
            self._state(self.web.title())
            try:
                payload = json.loads(raw)
                if export and payload["warnings"]:
                    if QMessageBox.question(self, "Layout prüfen",
                            f'{payload["warnings"]} Seiten mit Hinweisen. Trotzdem exportieren?',
                            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                        return
                save_changes(self.session.lib, self.session.manual, payload["changes"])
            except (OSError, ValueError, TypeError, KeyError) as exc:
                QMessageBox.warning(self, "Speichern fehlgeschlagen", str(exc))
                return
            self.web.page().runJavaScript("designer.saved()")
            self._state("Panel-Designer")
            if close or export:
                self.leave.emit(export)

        self.web.page().runJavaScript(f"designer.collect({json.dumps(export)})", finish)

    def back(self):
        if self.confirm_leave():
            self.leave.emit(False)

    def confirm_leave(self):
        if self.saving:
            return False
        if not self.dirty:
            return True
        buttons = QMessageBox.StandardButton
        choice = QMessageBox.question(self, "Panel-Designer", "Änderungen in der Bibliothek speichern?",
                                       buttons.Save | buttons.Discard | buttons.Cancel, buttons.Save)
        if choice == buttons.Save:
            self.save(close=True)
        return choice == buttons.Discard
