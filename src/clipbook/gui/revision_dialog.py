"""Browse and restore saved Word versions of a module (in-app view + dialog wrapper)."""

from __future__ import annotations

from difflib import unified_diff

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QListWidget, QMessageBox, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget,
)

from ..library import Module
from ..module_revision import ModuleRevision, word_history, word_text
from .chrome import WindowDragBar, mac_left_inset
from .common import lang_name
from .components import (
    shortcut_tip, BaseDialog, DiffHighlighter, Dropdown, HairlineDivider, StatusPill,
    action_button, icon_button, label, monospace_font,
)
from .theme import TEXT_SECONDARY, THEME


class RevisionPanel(QWidget):
    """Full-workspace revision browser and syntax-highlighted diff view."""

    back_requested = Signal()
    restored_changed = Signal(str, str)  # module_id, language
    sidebar_toggle_requested = Signal()

    def __init__(self, parent: QWidget | None = None, *, embedded_header: bool = True):
        super().__init__(parent)
        self.module: Module | None = None
        self.restored = False
        self.entries = []
        self._sidebar_collapsed = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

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
        self._hl.addWidget(label("Versionsverlauf", "panelTitle"), 0, Qt.AlignmentFlag.AlignVCenter)
        self.module_pill = StatusPill("", tone="neutral")
        self._hl.addWidget(self.module_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addStretch(1)

        self._hl.addWidget(label("Sprache:", "hint"), 0, Qt.AlignmentFlag.AlignVCenter)
        self.language = Dropdown()
        self.language.setAccessibleName("Sprache")
        self.language.currentIndexChanged.connect(self._load_history)
        self._hl.addWidget(self.language, 0, Qt.AlignmentFlag.AlignVCenter)

        self.restore = action_button(
            "Wiederherstellen", variant="primary", size="sm",
            icon_name="undo", slot=self._restore,
        )
        self.restore.setEnabled(False)
        self._hl.addWidget(self.restore, 0, Qt.AlignmentFlag.AlignVCenter)

        if embedded_header:
            outer.addWidget(self.header_bar)
        else:
            self.header_bar.hide()

        body = QWidget()
        body.setObjectName("workspaceBody")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(16 if embedded_header else 0, 14 if embedded_header else 0,
                              16 if embedded_header else 0, 16 if embedded_header else 0)
        bl.setSpacing(10)

        self.versions = QListWidget()
        self.versions.setAccessibleName("Word-Versionen")
        self.versions.setWordWrap(True)
        self.versions.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.versions.currentRowChanged.connect(self._show_revision)

        self.preview = QPlainTextEdit()
        self.preview.setObjectName("codeView")
        self.preview.setAccessibleName("Textvergleich")
        self.preview.setReadOnly(True)
        self.preview.setFont(monospace_font())
        self._highlighter = DiffHighlighter(self.preview.document())

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setHandleWidth(12)
        split.addWidget(self.versions)
        split.addWidget(self.preview)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        split.setSizes([280, 640])
        bl.addWidget(split, 1)
        outer.addWidget(body, 1)

    def open(self, module: Module, lang: str) -> None:
        self.module = module
        self.restored = False
        self.module_pill.setText(module.label(lang))
        self.language.blockSignals(True)
        self.language.clear()
        for code in sorted(set(module.languages()) | module.word_revisions.keys()):
            self.language.addItem(lang_name(code), code)
        self.language.setCurrentIndex(max(0, self.language.findData(lang)))
        self.language.blockSignals(False)
        self._load_history()

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        self._sidebar_collapsed = collapsed
        self.sidebar_open_btn.setVisible(collapsed)
        self.sync_chrome_inset()

    def sync_chrome_inset(self) -> None:
        inset = mac_left_inset(self.window()) if self._sidebar_collapsed else 0
        self._hl.setContentsMargins(inset or 14, 0, 12, 0)

    def _load_history(self) -> None:
        if self.module is None:
            return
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
        if row < 0 or self.module is None:
            self.preview.setPlainText("Für diese Sprache sind keine Word-Versionen gespeichert.")
            return
        entry = self.entries[row]
        try:
            text = word_text(entry.path)
            if row + 1 < len(self.entries):
                previous = self.entries[row + 1]
                diff = "\n".join(unified_diff(
                    word_text(previous.path), text,
                    f"Version {previous.version}", f"Version {entry.version}", lineterm="",
                ))
                text = diff or "Keine Textänderungen gegenüber der vorherigen Version."
            else:
                text = "\n".join(text)
        except Exception as error:
            self.preview.setPlainText(f"Die Version konnte nicht gelesen werden.\n\n{error}")
            return
        self.preview.setPlainText(text)
        self.restore.setEnabled(not entry.current and self.module.docx_path(self.language.currentData()).exists())

    def _restore(self) -> None:
        if self.module is None or self.versions.currentRow() < 0:
            return
        entry = self.entries[self.versions.currentRow()]
        if QMessageBox.question(
            self, "Version wiederherstellen",
            f"Version {entry.version} als neue Version speichern? Die aktuelle Version bleibt im Verlauf.",
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            lang = self.language.currentData()
            path = self.module.docx_path(lang)
            ModuleRevision(path).save(entry.path.read_bytes(), note=f"Version {entry.version} wiederhergestellt")
            self.module = Module.load(self.module.path)
        except Exception as error:
            QMessageBox.warning(self, "Version wiederherstellen",
                                f"Die Version konnte nicht wiederhergestellt werden.\n\n{error}")
            return
        self.restored = True
        self._load_history()
        self.restored_changed.emit(self.module.id, lang)


class RevisionDialog(BaseDialog):
    """Standalone modal wrapper around `RevisionPanel` for compatibility."""

    def __init__(self, module: Module, lang: str, parent):
        self.panel = RevisionPanel(parent, embedded_header=False)
        lang_picker = QWidget()
        lp = QHBoxLayout(lang_picker)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.setSpacing(8)
        lp.addWidget(label("Sprache:", "hint"))
        lp.addWidget(self.panel.language)

        super().__init__(
            parent,
            title="Versionsverlauf",
            subtitle=f"{module.label(lang)} · Gespeicherte Word-Fassungen vergleichen oder wiederherstellen.",
            window_title=f"Versionsverlauf – {module.label(lang)}",
            icon_name="history",
            header_right=lang_picker,
        )
        self.resize(880, 580)
        self.panel.setParent(self)
        self.body.addWidget(self.panel, 1)

        self.add_footer_button("Schließen", variant="secondary", slot=self.accept)
        self.restore = self.add_footer_button(
            "Version wiederherstellen", variant="primary", icon_name="undo",
            slot=self.panel._restore, enabled=False,
        )
        self.panel.restore = self.restore
        self.panel.open(module, lang)

    @property
    def restored(self) -> bool:
        return self.panel.restored
