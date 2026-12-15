"""Edit a module: metadata and Word files."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QMessageBox, QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget,
)

from ..library import Library, Module, tr
from .common import lang_name, open_module_in_word, open_path
from .components import BaseDialog, Dropdown, action_button, label
from .icons import slot_style


class ModuleDialog(BaseDialog):
    def __init__(self, lib: Library, module: Module, parent=None, lang: str = "de"):
        self.lib = lib
        self.module = module
        self.lang = lang
        self.changed_other = False

        lang_picker = QWidget()
        lp = QHBoxLayout(lang_picker)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.setSpacing(8)
        lp.addWidget(label("Sprache:", "hint"))
        self.lang_box = Dropdown()
        for code in lib.languages:
            self.lang_box.addItem(lang_name(code), code)
        self.lang_box.setCurrentIndex(max(0, lib.languages.index(lang) if lang in lib.languages else 0))
        self.lang_box.currentIndexChanged.connect(self._lang_changed)
        lp.addWidget(self.lang_box)

        icon_name, color = slot_style(module.slot)
        super().__init__(
            parent,
            title=module.label(lang),
            subtitle=f"Baustein-ID: {module.id} · Version {module.version}",
            window_title=f"Baustein: {module.label(lang)}",
            icon_name=icon_name,
            icon_color=color,
            header_right=lang_picker,
        )
        self.resize(980, 720)

        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)
        self._build_info_tab()

        self.add_footer_button("Abbrechen", variant="secondary", slot=self.reject)
        self.add_footer_button("Speichern", variant="primary", slot=self.save)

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
        self.desc_edit.setFixedHeight(64)
        self.conflicts_edit = QLineEdit(", ".join(m.conflicts))
        self.requires_edit = QLineEdit(", ".join(m.requires))
        form.setContentsMargins(18, 16, 18, 16)
        form.setVerticalSpacing(10)
        form.setHorizontalSpacing(14)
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
                b = action_button("In Word öffnen", variant="link",
                                  slot=lambda _=False, p=p: open_module_in_word(p, self))
                fl.addWidget(b, r, 1, Qt.AlignmentFlag.AlignLeft)
            else:
                fl.addWidget(label("noch nicht vorhanden – über „Word-Datei hinzufügen“ ergänzen", "hint"), r, 1)
        fl.addWidget(
            action_button("Ordner öffnen", variant="link", slot=lambda: open_path(m.path)),
            len(self.lib.languages), 0, 1, 2, Qt.AlignmentFlag.AlignLeft,
        )
        fl.setColumnStretch(1, 1)
        form.addRow("Word-Dateien:", files)

        hist = QListWidget()
        for h in reversed(m.history):
            hist.addItem(f"v{h.get('version')}  {h.get('date', '')}  "
                         f"{('[' + h['language'] + '] ') if h.get('language') else ''}{h.get('note', '')}")
        hist.setFixedHeight(96)
        form.addRow("Verlauf:", hist)

        adv_btn = action_button("Erweitert anzeigen", variant="link")
        adv = QWidget()
        af = QFormLayout(adv)
        af.setContentsMargins(0, 0, 0, 0)
        af.addRow("Interne ID:", QLabel(f"{m.id}   (Version {m.version})"))
        af.addRow("Kurzname in Übersichten:", self.component_edit)
        af.addRow("Art:", self.kind_box)
        af.addRow("Schließt aus (IDs):", self.conflicts_edit)
        af.addRow("Benötigt (IDs):", self.requires_edit)
        adv.setVisible(False)
        adv_btn.clicked.connect(lambda: (
            adv.setVisible(not adv.isVisible()),
            adv_btn.setText("Erweitert ausblenden" if adv.isVisible() else "Erweitert anzeigen"),
        ))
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
