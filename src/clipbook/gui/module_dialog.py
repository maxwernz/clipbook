"""Edit a module: metadata and Word files."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QGridLayout,
                               QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
                               QTabWidget,
                               QVBoxLayout, QWidget)

from ..library import Library, Module, tr
from .common import lang_name, open_module_in_word, open_path
from .style import Dropdown

class ModuleDialog(QDialog):
    def __init__(self, lib: Library, module: Module, parent=None, lang: str = "de"):
        super().__init__(parent)
        self.lib = lib
        self.module = module
        self.lang = lang
        self.changed_other = False
        self.setWindowTitle(f"Baustein: {module.label(lang)}")
        self.resize(1100, 760)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        top = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(4)
        t = QLabel(module.label(lang))
        t.setObjectName("title")
        col.addWidget(t)
        top.addLayout(col, 1)
        top.addSpacing(16)
        top.addWidget(QLabel("Sprache:"))
        self.lang_box = Dropdown()
        for code in lib.languages:
            self.lang_box.addItem(lang_name(code), code)
        self.lang_box.setCurrentIndex(max(0, lib.languages.index(lang) if lang in lib.languages else 0))
        self.lang_box.currentIndexChanged.connect(self._lang_changed)
        top.addWidget(self.lang_box)
        top.addStretch()
        lay.addLayout(top)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)
        self._build_info_tab()
        bb = QHBoxLayout()
        bb.addStretch()
        cancel = QPushButton("Abbrechen")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Speichern")
        save.setObjectName("primary")
        save.clicked.connect(self.save)
        bb.addWidget(cancel)
        bb.addWidget(save)
        lay.addLayout(bb)

    # ---------------------------------------------------------------- info tab
    def _build_info_tab(self) -> None:
        m = self.module
        w = QWidget()
        outer = QVBoxLayout(w)
        form = QFormLayout()
        outer.addLayout(form)
        outer.addStretch()
        self.title_edit = QLineEdit()
        self.component_edit = QLineEdit()
        self.component_edit.setPlaceholderText("leer = Titel; Name in den Übersichtstabellen")
        self.slot_box = Dropdown()
        for s in self.lib.slots:
            self.slot_box.addItem(s.label("de"), s.id)
        self.slot_box.setCurrentIndex(max(0, self.slot_box.findData(m.slot)))
        self.kind_box = Dropdown()
        self.kind_box.addItem("Ein Kapitel (Baugruppe)", "component")
        self.kind_box.addItem("Mehrere Kapitel (z. B. Allgemeines)", "chapters")
        self.kind_box.setCurrentIndex(max(0, self.kind_box.findData(m.kind)))
        self.desc_edit = QPlainTextEdit(m.description)
        self.desc_edit.setFixedHeight(60)
        self.conflicts_edit = QLineEdit(", ".join(m.conflicts))
        self.requires_edit = QLineEdit(", ".join(m.requires))
        form.setContentsMargins(18, 16, 18, 16)
        form.setVerticalSpacing(10)
        form.addRow("Name:", self.title_edit)
        form.addRow("Baugruppe:", self.slot_box)
        form.addRow("Beschreibung:", self.desc_edit)

        files = QWidget()
        fl = QGridLayout(files)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setHorizontalSpacing(12)
        fl.setVerticalSpacing(4)
        for r, code in enumerate(self.lib.languages):
            p = m.docx_path(code)
            fl.addWidget(QLabel(lang_name(code)), r, 0)
            if p.exists():
                b = QPushButton("In Word öffnen")
                b.setObjectName("link")
                b.clicked.connect(lambda _=False, p=p: open_module_in_word(p, self))
                fl.addWidget(b, r, 1, Qt.AlignmentFlag.AlignLeft)
            else:
                miss = QLabel("noch nicht vorhanden – über „Word-Datei hinzufügen“ ergänzen")
                miss.setObjectName("hint")
                fl.addWidget(miss, r, 1)
        b = QPushButton("Ordner öffnen")
        b.setObjectName("link")
        b.clicked.connect(lambda: open_path(m.path))
        fl.addWidget(b, len(self.lib.languages), 0, 1, 2, Qt.AlignmentFlag.AlignLeft)
        fl.setColumnStretch(1, 1)
        form.addRow("Word-Dateien:", files)

        hist = QListWidget()
        for h in reversed(m.history):
            hist.addItem(f"v{h.get('version')}  {h.get('date', '')}  "
                         f"{('[' + h['language'] + '] ') if h.get('language') else ''}{h.get('note', '')}")
        hist.setFixedHeight(90)
        form.addRow("Verlauf:", hist)
        adv_btn = QPushButton("Erweitert anzeigen")
        adv_btn.setObjectName("link")
        adv = QWidget()
        af = QFormLayout(adv)
        af.setContentsMargins(0, 0, 0, 0)
        af.addRow("Interne ID:", QLabel(f"{m.id}   (Version {m.version})"))
        af.addRow("Kurzname in Übersichten:", self.component_edit)
        af.addRow("Art:", self.kind_box)
        af.addRow("Schließt aus (IDs):", self.conflicts_edit)
        af.addRow("Benötigt (IDs):", self.requires_edit)
        adv.setVisible(False)
        adv_btn.clicked.connect(lambda: (adv.setVisible(not adv.isVisible()),
                                         adv_btn.setText("Erweitert ausblenden" if adv.isVisible()
                                                         else "Erweitert anzeigen")))
        adv_row = QHBoxLayout()
        adv_row.addWidget(adv_btn)
        adv_row.addStretch()
        form.addRow("", adv_row)
        form.addRow(adv)
        self.tabs.insertTab(0, w, "Allgemein")
        self._load_titles()

    def _load_titles(self) -> None:
        self.title_edit.setText(self.module.title.get(self.lang, ""))
        self.title_edit.setPlaceholderText(tr(self.module.title, self.lang)[0])
        self.component_edit.setText(self.module.component.get(self.lang, ""))

    def _store_titles(self) -> None:
        for field_, edit in ((self.module.title, self.title_edit),
                             (self.module.component, self.component_edit)):
            text = edit.text().strip()
            if text:
                field_[self.lang] = text
            else:
                field_.pop(self.lang, None)

    def _lang_changed(self) -> None:
        self._store_titles()
        self.lang = self.lang_box.currentData()
        self._load_titles()

    # ---------------------------------------------------------------- save
    def save(self) -> None:
        self._store_titles()
        if not self.module.title:
            QMessageBox.warning(self, "Titel fehlt", "Bitte einen Titel eingeben.")
            return
        m = self.module
        m.slot = self.slot_box.currentData()
        m.kind = self.kind_box.currentData()
        m.description = self.desc_edit.toPlainText().strip()
        m.conflicts = [x.strip() for x in self.conflicts_edit.text().split(",") if x.strip()]
        m.requires = [x.strip() for x in self.requires_edit.text().split(",") if x.strip()]
        saved_module = Module.load(m.path)
        m.version = saved_module.version
        m.history = saved_module.history
        m.word_revisions = saved_module.word_revisions
        m.save_meta()
        self.accept()
