"""Add a Word file to the library: in-app library panel view + modal dialog wrapper.

Three simple steps: choose the file → say what it is → the automatic check shows the result.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QScrollArea, QVBoxLayout, QWidget,
)

from ..importer import check, import_file, is_word_file, machines_using
from ..library import Library, slugify
from .components import (
    BaseDialog, DropZone, Dropdown, HairlineDivider, SegmentedControl,
    action_button, card, label, step_header,
)
from .theme import ERROR, MUTED, OK, WARN

LANG_LABELS = {"de": "Deutsch", "en": "English", "it": "Italiano", "fr": "Français", "es": "Español"}
MULTI_CHAPTER_SLOTS = {"general", "service"}


def _differs(a: str, b: str) -> bool:
    norm = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())  # noqa: E731
    a, b = norm(a), norm(b)
    return not (a in b or b in a)


def _field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setFixedWidth(90)
    return lbl


class ImportPanel(QFrame):
    """In-app Word import view embedded inside `library_stack` (or `ImportDialog`)."""

    back_requested = Signal()
    imported = Signal(str)  # module_id

    def __init__(self, lib: Library, parent=None, *, embedded: bool = True):
        super().__init__(parent)
        self.lib = lib
        self.file: Path | None = None
        self.ok_to_import = False
        self.imported_module: str | None = None
        self._embedded = embedded
        if embedded:
            self.setObjectName("panel")
        self.check_timer = QTimer(self, singleShot=True, interval=250, timeout=self.run_check)

        root = QVBoxLayout(self)
        root.setContentsMargins(16 if embedded else 0, 12 if embedded else 0,
                                16 if embedded else 0, 14 if embedded else 0)
        root.setSpacing(10)

        if embedded:
            head = QHBoxLayout()
            head.setSpacing(8)
            head.addWidget(
                action_button("Zurück zur Bibliothek", variant="ghost", size="sm",
                              icon_name="chevron-left", slot=self.back_requested.emit),
                0, Qt.AlignmentFlag.AlignVCenter,
            )
            head.addWidget(HairlineDivider(Qt.Orientation.Vertical, length=16),
                           0, Qt.AlignmentFlag.AlignVCenter)
            head.addWidget(label("Word-Datei hinzufügen", "panelTitle"),
                           0, Qt.AlignmentFlag.AlignVCenter)
            head.addStretch()
            root.addLayout(head)
            root.addWidget(label(
                "Neue oder geänderte Texte kommen als Word-Datei in die Bibliothek. "
                "Die Datei wird geprüft und vorbereitet – Ihr Original bleibt unverändert.",
                "hint", wrap=True,
            ))

        scroll_host = QWidget()
        body = QVBoxLayout(scroll_host)
        body.setContentsMargins(0, 0, 4 if embedded else 0, 0)
        body.setSpacing(12)

        # Step 1: file
        c1, l1 = card(padding=(14, 12, 14, 12), spacing=8)
        l1.addLayout(step_header("1", "Datei"))
        self.drop = DropZone()
        self.drop.file_dropped.connect(self.set_file)
        l1.addWidget(self.drop)
        body.addWidget(c1)

        # Step 2: what is it?
        c2, l2 = card(padding=(14, 12, 14, 12), spacing=10)
        l2.addLayout(step_header("2", "Was ist das für eine Datei?"))
        self.mode_control = SegmentedControl(size="sm")
        self.mode_control.set_items([
            ("Neue Fassung / Übersetzung", 0, "Bestehenden Baustein aktualisieren oder neue Sprache ergänzen"),
            ("Ganz neuer Baustein", 1, "Einen neuen Baustein in der Bibliothek anlegen"),
        ], current=0)
        self.mode_control.changed.connect(self._mode_changed)
        l2.addWidget(self.mode_control, 0, Qt.AlignmentFlag.AlignLeft)

        upd = QWidget()
        fu = QFormLayout(upd)
        fu.setContentsMargins(0, 4, 0, 0)
        fu.setVerticalSpacing(8)
        self.module_box = Dropdown()
        fu.addRow(_field_label("Baustein"), self.module_box)

        new = QWidget()
        fn = QFormLayout(new)
        fn.setContentsMargins(0, 4, 0, 0)
        fn.setVerticalSpacing(8)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("z. B. „Clipper DCX7“")
        self.slot_box = Dropdown()
        fn.addRow(_field_label("Name"), self.title_edit)
        fn.addRow(_field_label("Baugruppe"), self.slot_box)
        self.pages = [upd, new]
        l2.addWidget(upd)
        l2.addWidget(new)

        lang_row = QFormLayout()
        lang_row.setContentsMargins(0, 0, 0, 0)
        lang_row.setVerticalSpacing(8)
        self.lang_box = Dropdown()
        lang_row.addRow(_field_label("Sprache"), self.lang_box)
        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText("optional, z. B. „Neue Fotos Drahtvorschub“")
        lang_row.addRow(_field_label("Änderung"), self.note_edit)
        l2.addLayout(lang_row)
        body.addWidget(c2)

        # Step 3: automatic check
        c3, l3 = card(padding=(14, 12, 14, 12), spacing=8)
        l3.addLayout(step_header("3", "Prüfung"))
        self.result = label(f"<span style='color:{MUTED}'>Wählen Sie zuerst eine Datei.</span>", wrap=True)
        self.result.setTextFormat(Qt.TextFormat.RichText)
        l3.addWidget(self.result)
        self.outline_btn = action_button("Gliederung anzeigen", variant="link", slot=self._toggle_outline)
        self.outline_btn.setVisible(False)
        l3.addWidget(self.outline_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.outline = label("", wrap=True)
        self.outline.setVisible(False)
        self.outline.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        l3.addWidget(self.outline)
        body.addWidget(c3)
        body.addStretch()

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setWidget(scroll_host)
        root.addWidget(sc, 1)

        if embedded:
            root.addWidget(HairlineDivider())
            footer = QHBoxLayout()
            footer.setSpacing(8)
            footer.addStretch()
            footer.addWidget(action_button("Abbrechen", variant="secondary", size="md",
                                           slot=self.back_requested.emit))
            self.import_btn = action_button("Hinzufügen", variant="primary", size="md",
                                            slot=self.run_import)
            self.import_btn.setEnabled(False)
            footer.addWidget(self.import_btn)
            root.addLayout(footer)
        else:
            self.import_btn = action_button("Hinzufügen", variant="primary", size="md",
                                            slot=self.run_import)
            self.import_btn.setEnabled(False)

        for w in (self.module_box, self.slot_box, self.lang_box):
            w.currentIndexChanged.connect(lambda *_: self.check_timer.start())
        self.title_edit.textChanged.connect(lambda *_: self.check_timer.start())

        self.reset(lib)

    def reset(self, lib: Library, module_id: str | None = None, file: Path | None = None) -> None:
        self.lib = lib
        self.file = None
        self.ok_to_import = False
        self.imported_module = None
        self.import_btn.setEnabled(False)
        self.drop.setText(DropZone.EMPTY)
        self.title_edit.clear()
        self.note_edit.clear()
        self.result.setText(f"<span style='color:{MUTED}'>Wählen Sie zuerst eine Datei.</span>")
        self.outline.clear()
        self.outline.setVisible(False)
        self.outline_btn.setVisible(False)
        self.outline_btn.setText("Gliederung anzeigen")

        for box in (self.module_box, self.slot_box, self.lang_box):
            box.blockSignals(True)
            box.clear()
        for slot in lib.slots:
            for m in sorted(lib.modules_in_slot(slot.id), key=lambda m: m.label()):
                self.module_box.addItem(f"{m.label()}   ·   {slot.label('de')}", m.id)
        for s in lib.slots:
            self.slot_box.addItem(s.label("de"), s.id)
        for code in lib.languages:
            self.lang_box.addItem(LANG_LABELS.get(code, code), code)
        if module_id and self.module_box.findData(module_id) >= 0:
            self.module_box.setCurrentIndex(self.module_box.findData(module_id))
        for box in (self.module_box, self.slot_box, self.lang_box):
            box.blockSignals(False)

        start = 0 if (module_id or lib.modules) else 1
        self.mode_control.set_current(start)
        self._mode_changed(start)
        if file:
            self.set_file(file)

    # ---------------------------------------------------------------- state
    def _mode_changed(self, idx: int) -> None:
        for i, page in enumerate(self.pages):
            page.setVisible(i == idx)
        self.check_timer.start()

    def _toggle_outline(self) -> None:
        vis = not self.outline.isVisible()
        self.outline.setVisible(vis)
        self.outline_btn.setText("Gliederung ausblenden" if vis else "Gliederung anzeigen")

    def set_file(self, path: Path) -> None:
        if not is_word_file(path):
            QMessageBox.warning(self, "Keine Word-Datei",
                                f"„{path.name}“ ist keine .docx-Datei (oder eine Word-Sperrdatei ~$…).")
            return
        self.file = path
        self.drop.setText(f"<b>{path.name}</b><br><span style='color:{MUTED}'>{path.parent}</span>"
                          f"<br><span style='color:{MUTED}'>Andere Datei: hierher ziehen oder klicken</span>")
        if not self.title_edit.text():
            self.title_edit.setText(path.stem)
        self.run_check()

    def _target(self):
        lang = self.lang_box.currentData()
        if self.mode_control.current_value() == 0:
            m = self.lib.modules.get(self.module_box.currentData())
            return m, (m.kind if m else "component"), (m.label(lang) if m else "")
        slot = self.slot_box.currentData()
        kind = "chapters" if slot in MULTI_CHAPTER_SLOTS else "component"
        return None, kind, self.title_edit.text().strip()

    # ---------------------------------------------------------------- check / import
    def run_check(self) -> None:
        self.ok_to_import = False
        self.import_btn.setEnabled(False)
        if not self.file:
            return
        module, kind, title = self._target()
        lang = self.lang_box.currentData()
        rep = check(self.lib, self.file, kind=kind, title=title)
        good, warn, bad = [], [], []
        good.append(f"{len(rep.headings)} Überschriften und {rep.images} Bilder erkannt")
        removed = [h for h in rep.headings if h.removed_number]
        if removed:
            good.append(f"{len(removed)} getippte Kapitelnummern entfernt – die Nummern vergibt die Anleitung")
        for i in rep.issues:
            if i.level == "error":
                bad.append(i.message)
            elif i.level == "warning":
                warn.append(i.message)
        if module is not None:
            first = rep.headings[0].text if rep.headings else ""
            if module.kind == "component" and first and _differs(first, module.label(lang)) \
                    and _differs(first, module.label()):
                warn.append(f"Die erste Überschrift „{first}“ passt nicht zu „{module.label()}“ – "
                            f"richtigen Baustein gewählt?")
            if module.docx_path(lang).exists():
                good.append(f"Ersetzt die bisherige {LANG_LABELS.get(lang, lang)}-Fassung "
                            f"(wird archiviert, Version {module.version} → {module.version + 1})")
            else:
                good.append(f"Neue Sprache {LANG_LABELS.get(lang, lang)} für „{module.label()}“")
            used = machines_using(self.lib, module.id)
            if used:
                good.append("Wird beim nächsten Erstellen übernommen in: " + ", ".join(used))
        else:
            if not title:
                bad.append("Bitte einen Namen eingeben.")
            elif slugify(title) in self.lib.modules:
                bad.append(f"Einen Baustein „{title}“ gibt es schon – dann bitte "
                           f"„Neue Fassung“ wählen.")
        lines = [f"<span style='color:{OK}'>✓</span> {t}" for t in good]
        lines += [f"<span style='color:{WARN}'>▲</span> {t}" for t in warn]
        lines += [f"<span style='color:{ERROR}'>●</span> {t}" for t in bad]
        if warn and not bad:
            lines.append(f"<br><span style='color:{MUTED}'>Hinweise sind kein Hindernis – die Datei kann "
                         f"trotzdem hinzugefügt werden.</span>")
        self.result.setText("<br>".join(lines))
        self.outline.setText("<br>".join(
            ("&nbsp;" * 6 * (h.level - 1)) + (f"<b>{h.text}</b>" if h.level == 1 else h.text)
            for h in rep.headings))
        self.outline_btn.setVisible(bool(rep.headings))
        self.ok_to_import = not bad
        self.import_btn.setEnabled(self.ok_to_import)

    def run_import(self) -> None:
        self.run_check()
        if not self.ok_to_import or not self.file:
            return
        lang = self.lang_box.currentData()
        module, kind, title = self._target()
        if module is None:
            module = self.lib.new_module(slugify(title), {lang: title}, self.slot_box.currentData(), kind)
        rep = import_file(self.lib, self.file, module, lang, note=self.note_edit.text().strip())
        if rep.errors:
            self.result.setText("<br>".join(i.message for i in rep.errors))
            return
        self.imported_module = module.id
        self.imported.emit(module.id)


class ImportDialog(BaseDialog):
    """Standalone modal wrapper around `ImportPanel` for compatibility."""

    def __init__(self, lib: Library, parent=None, module_id: str | None = None,
                 file: Path | None = None):
        super().__init__(
            parent,
            title="Word-Datei hinzufügen",
            subtitle=("Neue oder geänderte Texte kommen als Word-Datei in die Bibliothek. "
                      "Die Datei wird geprüft und für die Anleitungen vorbereitet – "
                      "Ihr Original bleibt unverändert."),
            icon_name="upload",
        )
        self.resize(720, 820)
        self.panel = ImportPanel(lib, self, embedded=False)
        self.panel.reset(lib, module_id=module_id, file=file)
        self.panel.imported.connect(lambda _: self.accept())
        self.body.addWidget(self.panel, 1)

        self.add_footer_button("Abbrechen", variant="secondary", slot=self.reject)
        self.import_btn = self.panel.import_btn
        self.footer.addWidget(self.import_btn)

    @property
    def imported_module(self) -> str | None:
        return self.panel.imported_module
