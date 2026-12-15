"""Main window – unified modern top bar, collapsible sidebar, and two-pane workspace:

    ┌──────────────┬─────────────────────────────────────────────────────────┐
    │ [● ● ●] ◫ CB │  Machine name  [Type]          [DE|EN]  Panel  [PDF ▶] │
    ├──────────────┼─────────────────────────────────────────────────────────┤
    │ Search    ≡ +│  ┌─────────────────────────┬─────────────────────────┐ │
    │ ▸ SKT H10    │  │ Bibliothek              │ Anleitung               │ │
    │   SKT H8     │  │ [tile] [tile] ──drag──▶ │ 1  Allgemeines        × │ │
    ├──────────────┤  └─────────────────────────┴─────────────────────────┘ │
    │ ⚙ Einst. v0.3│                                                        │
    └──────────────┴─────────────────────────────────────────────────────────┘

Tiles are dragged from the library into the manual, reordered there, and dragged
back (or ×) to remove them. Changes are saved automatically; Ctrl+Z undoes.
"""

from __future__ import annotations

import datetime as _dt
import logging
import traceback
from pathlib import Path

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QEvent, QObject, QPoint, Qt, QThread, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFormLayout, QFrame,
    QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
    QScrollArea, QSizePolicy, QSplitter, QToolButton,
    QVBoxLayout, QWidget,
)

from .. import __version__, updater
from ..build import BuildError, build_manual
from ..engines import available_engines
from ..library import Library, Machine, Module, slugify
from ..module_revision import ModuleRevision
from ..outline import Entry, outline
from .chrome import WindowDragBar, install_window_chrome_hook, mac_left_inset
from .common import app_settings, open_module_in_word, open_path
from .components import (
    shortcut_tip, BaseDialog, BrandMark, Dropdown, ElidedLabel, EmptyState, HairlineDivider,
    HairlineSplitter, InlineTitleEdit, PanelSplitter, PopupMenu, SearchField, SegmentedControl,
    SidebarViewport, StatusPill, ViewStack, action_button, badge, card, clear_layout, fmt_date, icon_button,
    icon_label, label, motion_enabled, repolish, sub_card,
)
from .flow import FlowLayout
from .icons import icon, slot_style
from .import_dialog import ImportDialog, ImportPanel
from .module_dialog import ModuleDialog
from .module_editor import ModuleEditor
from .pdf_preview import PdfPreview, PdfPreviewView
from .revision_dialog import RevisionDialog, RevisionPanel
from .theme import (
    ACCENT, BG_CANVAS, BG_SIDEBAR, BG_SURFACE, ERROR, MUTED, OK,
    TEXT_ON_ACCENT, TEXT_SECONDARY, TEXT_SUBTLE, THEME, WARN,
)
from .update_ui import UpdateBanner, UpdateManager, describe

LANG_LABELS = {"de": "Deutsch", "en": "English", "it": "Italiano", "fr": "Français", "es": "Español"}
MAIN_VARIABLES = [("Maschinentyp", "Maschinentyp"), ("Kunde", "Kunde"),
                  ("Seriennummer", "Seriennummer"), ("Baujahr", "Baujahr")]
ENGINE_NAMES = {"auto": "Automatisch (empfohlen)", "word": "Microsoft Word", "libreoffice": "LibreOffice",
                "none": "Kein PDF – nur Word-Datei"}


def draft_marker(module: Module, size: int = 14) -> QLabel | None:
    """Amber marker for modules whose tables contain unchecked draft rows."""
    n = module.draft_count()
    if not n:
        return None
    w = icon_label("alert", WARN, size)
    w.setToolTip(f"Entwurf: {n} Tabellenzeilen (Wartung/Ersatzteile) sind automatisch zugeordnet "
                 "und nicht geprüft. Die Tabellenbearbeitung zeigt die Details.")
    return w


# ---------------------------------------------------------------- drag & drop

class DragController:
    """Drag & drop inside the app (no OS drag session): an elevated copy of the tile
    follows the mouse, the manual shows where it will land, release drops it."""

    MODULE, CHAPTER = "module", "chapter"

    def __init__(self, ws: "Workspace"):
        self.ws = ws
        self.kind: str | None = None
        self.payload = ""
        self.ghost: QLabel | None = None
        self.hot = QPoint()

    @property
    def active(self) -> bool:
        return self.kind is not None

    def begin(self, source: QWidget, kind: str, payload: str, gpos: QPoint) -> None:
        host = self.ws.window().centralWidget()
        pm = source.grab()
        ghost = QLabel(host)
        ghost.setPixmap(pm)
        ghost.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        shadow = QGraphicsDropShadowEffect(ghost)
        shadow.setBlurRadius(20)
        shadow.setOffset(0, 6)
        c = QColor(THEME.shadow)
        c.setAlpha(45)
        shadow.setColor(c)
        ghost.setGraphicsEffect(shadow)
        ghost.adjustSize()
        self.hot = QPoint(min(40, ghost.width() // 2), ghost.height() // 2)
        self.ghost, self.kind, self.payload = ghost, kind, payload
        QApplication.setOverrideCursor(Qt.CursorShape.ClosedHandCursor)
        ghost.show()
        self.move(gpos)

    def _target(self, gpos: QPoint) -> str | None:
        manual, library = self.ws.manual, self.ws.library
        if manual.rect().contains(manual.mapFromGlobal(gpos)):
            return "manual"
        if self.kind == self.CHAPTER and library.rect().contains(library.mapFromGlobal(gpos)):
            return "library"
        return None

    def move(self, gpos: QPoint) -> None:
        if not self.active:
            return
        host = self.ghost.parentWidget()
        self.ghost.move(host.mapFromGlobal(gpos) - self.hot)
        self.ghost.raise_()
        target = self._target(gpos)
        chapters = self.ws.manual.chapters
        if target == "manual":
            chapters.show_indicator(chapters.index_at(chapters.mapFromGlobal(gpos).y()))
            self._autoscroll(gpos)
        else:
            chapters.hide_indicator()
        self.ws.library.set_drop_highlight(target == "library")

    def _autoscroll(self, gpos: QPoint) -> None:
        sc = self.ws.manual.chapter_scroll
        y = sc.viewport().mapFromGlobal(gpos).y()
        bar = sc.verticalScrollBar()
        if y < 40:
            bar.setValue(bar.value() - 12)
        elif y > sc.viewport().height() - 40:
            bar.setValue(bar.value() + 12)

    def end(self, gpos: QPoint | None) -> None:
        if not self.active:
            return
        kind, payload = self.kind, self.payload
        target = self._target(gpos) if gpos is not None else None
        chapters = self.ws.manual.chapters
        idx = chapters.index_at(chapters.mapFromGlobal(gpos).y()) if target == "manual" else -1
        chapters.hide_indicator()
        self.ws.library.set_drop_highlight(False)
        self.ghost.deleteLater()
        self.ghost, self.kind, self.payload = None, None, ""
        QApplication.restoreOverrideCursor()
        if target is None:
            return
        # run after the mouse event has finished (the source tile gets rebuilt)
        if target == "manual" and kind == self.MODULE:
            QTimer.singleShot(0, lambda: self.ws.add_module(payload, idx))
        elif target == "manual" and kind == self.CHAPTER:
            QTimer.singleShot(0, lambda: self.ws.move_index(int(payload), idx))
        elif target == "library":
            QTimer.singleShot(0, lambda: self.ws.remove_index(int(payload)))


class DraggableTile(QFrame):
    """Base for tiles that can be dragged with the in-app DragController."""
    drag_kind = DragController.MODULE

    def drag_payload(self) -> str:  # pragma: no cover - overridden
        return ""

    def _init_drag(self, ws: "Workspace") -> None:
        self.ws = ws
        self._press: QPoint | None = None
        self._dragging = False

    def _set_hover_action(self, button: QToolButton) -> None:
        self._action = button
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        button.installEventFilter(self)
        if menu := button.menu():
            menu.aboutToShow.connect(lambda: self._set_menu_open(True))
            menu.aboutToHide.connect(lambda: self._set_menu_open(False))

    def _set_menu_open(self, opened: bool) -> None:
        self._action.setProperty("menuOpen", opened)
        repolish(self._action)
        self._action.update()

    def eventFilter(self, watched, event):
        if watched is self._action and event.type() == QEvent.Type.Paint:
            # Keep the icon installed even when a popup takes the mouse grab.
            # A tile rebuilt under a stationary pointer may never receive Enter.
            active = (watched.underMouse() or watched.hasFocus() or watched.isDown()
                      or watched.property("menuOpen") or self.underMouse()
                      or self.visibleRegion().contains(self.mapFromGlobal(QCursor.pos())))
            return not active
        return super().eventFilter(watched, event)

    def event(self, event):
        if event.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            self._action.update()
        return super().event(event)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.position().toPoint()
            self._dragging = False

    def mouseMoveEvent(self, e):
        gpos = e.globalPosition().toPoint()
        if self._dragging:
            self.ws.drag.move(gpos)
        elif self._press is not None and (e.position().toPoint() - self._press).manhattanLength() \
                >= QApplication.startDragDistance():
            self._dragging = True
            self.ws.drag.begin(self, self.drag_kind, self.drag_payload(), gpos)

    def mouseReleaseEvent(self, e):
        if self._dragging:
            self.ws.drag.end(e.globalPosition().toPoint())
        self._press = None
        self._dragging = False


# ---------------------------------------------------------------- machines sidebar (left)

class MachineItem(QFrame):
    clicked = Signal()

    def __init__(self, machine: Machine, selected: bool, menu_factory):
        super().__init__()
        self._selected = selected
        self.setObjectName("machineItem")
        self.setProperty("selected", selected)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 7, 5, 7)
        lay.setSpacing(9)
        lay.addWidget(badge("machine", ACCENT if selected else MUTED, 28, 15, radius=7))
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(ElidedLabel(machine.name, "machineName"))
        typ = machine.variables.get("Maschinentyp", "")
        count = len(machine.modules)
        summary = "1 Baustein" if count == 1 else f"{count} Bausteine"
        sub = " · ".join(x for x in (typ, machine.language.upper(), summary) if x)
        col.addWidget(ElidedLabel(sub, "hint"))
        lay.addLayout(col, 1)
        self._more = icon_button("dots", "Aktionen", color=TEXT_SECONDARY if selected else TEXT_SUBTLE,
                                 size=15, box=26)
        self._more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._more.setMenu(menu_factory(machine))
        lay.addWidget(self._more)

    def enterEvent(self, event):
        self._more.setIcon(icon("dots", TEXT_SECONDARY, 15))
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._selected:
            self._more.setIcon(icon("dots", TEXT_SUBTLE, 15))
        super().leaveEvent(event)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class MachinesPanel(QFrame):
    selected = Signal(object)

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.setObjectName("sidebar")
        self.setMinimumWidth(THEME.sidebar_min_width)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Unified 40px sidebar top bar (aligns seamlessly with traffic lights & workspace top bar)
        self.header_bar = WindowDragBar()
        self.header_bar.setObjectName("sidebarHeader")
        self.header_bar.setFixedHeight(THEME.topbar_height)
        self._header_layout = QHBoxLayout(self.header_bar)
        self._header_layout.setSpacing(6)
        self.toggle_btn = icon_button("sidebar", shortcut_tip("Seitenleiste ausblenden", "Ctrl+\\"),
                                      win.toggle_sidebar, TEXT_SECONDARY, size=15, box=26)
        self._header_layout.addWidget(self.toggle_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._header_layout.addWidget(BrandMark("Clipbook"), 0, Qt.AlignmentFlag.AlignVCenter)
        self._header_layout.addStretch(1)
        self.new_btn = icon_button("plus", "Neue Maschine anlegen", self.new_machine, ACCENT, size=15, box=26)
        self._header_layout.addWidget(self.new_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.sync_chrome_inset()
        root.addWidget(self.header_bar)

        # Search + filter controls (both exact 28px height)
        body = QVBoxLayout()
        body.setContentsMargins(10, 10, 10, 8)
        body.setSpacing(8)

        search_row = QHBoxLayout()
        search_row.setSpacing(6)
        self.search = SearchField("Maschine suchen …", subtle=True, compact=True)
        self.search.textChanged.connect(lambda: self.refresh())
        search_row.addWidget(self.search, 1)

        self.sort_order = "name_asc"
        self.language_filter: str | None = None
        self.filter_languages: list[str] = []
        self.filter_button = icon_button("sliders", "Maschinen sortieren und filtern", size=15, box=28)
        self.filter_menu = PopupMenu(self.filter_button)
        self.filter_menu.aboutToShow.connect(self._populate_filter_menu)
        self.filter_button.setMenu(self.filter_menu)
        self.filter_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        search_row.addWidget(self.filter_button, 0, Qt.AlignmentFlag.AlignVCenter)
        body.addLayout(search_row)

        caption_row = QHBoxLayout()
        caption_row.setContentsMargins(2, 2, 2, 0)
        caption_row.addWidget(label("MASCHINEN", "panelCaption"), 0, Qt.AlignmentFlag.AlignVCenter)
        caption_row.addStretch()
        self.count_caption = label("", "hint")
        caption_row.addWidget(self.count_caption, 0, Qt.AlignmentFlag.AlignVCenter)
        body.addLayout(caption_row)

        # Inline new-machine input row (replaces modal QInputDialog)
        self.create_row = QFrame()
        self.create_row.setObjectName("inlineCreateRow")
        cr = QHBoxLayout(self.create_row)
        cr.setContentsMargins(6, 4, 4, 4)
        cr.setSpacing(4)
        self.create_edit = QLineEdit()
        self.create_edit.setPlaceholderText("z. B. SKT H10 Müller …")
        self.create_edit.returnPressed.connect(self._commit_new_machine)
        cr.addWidget(self.create_edit, 1)
        cr.addWidget(icon_button("check", "Anlegen (Enter)", self._commit_new_machine, ACCENT, size=14, box=24))
        cr.addWidget(icon_button("x", "Abbrechen (Esc)", self._cancel_new_machine, TEXT_SUBTLE, size=14, box=24))
        self.create_row.hide()
        body.addWidget(self.create_row)

        host = QWidget()
        self.list = QVBoxLayout(host)
        self.list.setContentsMargins(0, 0, 0, 4)
        self.list.setSpacing(3)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setWidget(host)
        body.addWidget(sc, 1)
        root.addLayout(body, 1)

        # Clean bottom utility bar
        footer = QFrame()
        footer.setObjectName("sidebarFooter")
        footer.setFixedHeight(38)
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(8, 0, 12, 0)
        fl.setSpacing(6)
        self.settings_btn = action_button("Einstellungen", variant="ghost", size="sm",
                                          icon_name="settings", slot=win.toggle_settings)
        self.settings_btn.setObjectName("sidebarFooterBtn")
        self.settings_btn.setProperty("active", False)
        fl.addWidget(self.settings_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        fl.addStretch()
        fl.addWidget(label(f"v{__version__}", "hint"), 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(footer)

    def set_settings_active(self, active: bool) -> None:
        if bool(self.settings_btn.property("active")) != active:
            self.settings_btn.setProperty("active", active)
            repolish(self.settings_btn)

    def sync_chrome_inset(self) -> None:
        left_inset = mac_left_inset(self.win) or 10
        self._header_layout.setContentsMargins(left_inset, 0, 8, 0)

    def refresh(self, current: Path | None = None) -> None:
        if current is None and self.win.workspace.machine is not None:
            current = self.win.workspace.machine.path
        clear_layout(self.list)
        query = self.search.text().strip().casefold()
        machines = []
        for p in self.win.lib.machines():
            try:
                machines.append(Machine.load(p))
            except Exception:
                continue
        self.filter_languages = list(dict.fromkeys(self.win.lib.languages + [m.language for m in machines]))
        if self.language_filter not in self.filter_languages:
            self.language_filter = None
        language = self.language_filter
        self.filter_button.setIcon(icon("sliders", ACCENT if language is not None else TEXT_SECONDARY, 15))

        order = self.sort_order
        matches = [m for m in machines
                   if (language is None or m.language == language)
                   and query in " ".join((m.name, *m.variables.values())).casefold()]
        matches.sort(key=lambda m: m.name.casefold(), reverse=order == "name_desc")
        if order == "last_built":
            matches.sort(key=lambda m: m.last_built, reverse=True)
        self.count_caption.setText(str(len(matches)) if machines else "")
        for m in matches:
            it = MachineItem(m, current is not None and m.path == current, self._menu)
            it.clicked.connect(lambda m=m: self.selected.emit(m))
            self.list.addWidget(it)
        if not machines:
            self.list.addWidget(EmptyState(
                "machine", "Noch keine Maschine", "Lege die erste Anleitung an.",
                "Neue Maschine", self.new_machine,
            ))
        elif not matches:
            self.list.addWidget(EmptyState("search", "Keine Treffer", "Filter oder Suche anpassen."))
        self.list.addStretch()

    def _populate_filter_menu(self) -> None:
        menu = self.filter_menu
        menu.clear()
        menu.add_section("Sortieren")
        for order, title in (("name_asc", "Name (A–Z)"), ("name_desc", "Name (Z–A)"),
                             ("last_built", "Zuletzt erstellt")):
            action = menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(order == self.sort_order)
            action.triggered.connect(lambda checked, order=order: self._set_sort_order(order))
        menu.addSeparator()
        menu.add_section("Sprache")
        languages = [(None, "Alle Sprachen")]
        languages.extend((code, LANG_LABELS.get(code, code.upper())) for code in self.filter_languages)
        for code, title in languages:
            action = menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(code == self.language_filter)
            action.triggered.connect(lambda checked, code=code: self._set_language_filter(code))

    def _set_sort_order(self, order: str) -> None:
        self.sort_order = order
        self.refresh()

    def _set_language_filter(self, code: str | None) -> None:
        self.language_filter = code
        self.refresh()

    def _menu(self, machine: Machine) -> PopupMenu:
        menu = PopupMenu(self)
        menu.add_item("edit", "Umbenennen …", lambda: self.rename(machine))
        menu.add_item("copy", "Duplizieren …", lambda: self.duplicate(machine))
        menu.addSeparator()
        menu.add_item("trash", "Löschen", lambda: self.delete(machine), ERROR)
        return menu

    def _unique_path(self, name: str) -> Path:
        base = slugify(name)
        path = self.win.lib.machines_dir / f"{base}.yaml"
        i = 2
        while path.exists():
            path = self.win.lib.machines_dir / f"{base}-{i}.yaml"
            i += 1
        return path

    def new_machine(self) -> None:
        self.create_edit.clear()
        self.create_row.show()
        self.create_edit.setFocus()

    def _cancel_new_machine(self) -> None:
        self.create_edit.clear()
        self.create_row.hide()

    def _commit_new_machine(self) -> None:
        name = self.create_edit.text().strip()
        if not name:
            self._cancel_new_machine()
            return
        self._cancel_new_machine()
        lib = self.win.lib
        m = Machine(name=name, language=lib.default_language)
        m.modules = lib.sort_by_slot([mods[0].id for s in lib.slots if s.required
                                      for mods in [lib.modules_in_slot(s.id)] if mods])
        m.save(self._unique_path(name))
        self.selected.emit(m)

    def rename(self, machine: Machine) -> None:
        ws = self.win.workspace
        if ws.machine is not None and ws.machine.path == machine.path:
            self.win.show_workspace()
            ws.name_edit.setFocus()
            ws.name_edit.selectAll()
            return
        name, ok = QInputDialog.getText(self, "Umbenennen", "Neuer Name:", text=machine.name)
        if ok and name.strip():
            machine.name = name.strip()
            machine.save()
            self.refresh()

    def duplicate(self, machine: Machine) -> None:
        name, ok = QInputDialog.getText(self, "Duplizieren", "Name der Kopie:", text=machine.name + " (Kopie)")
        if not ok or not name.strip():
            return
        copy = Machine(name=name.strip(), language=machine.language, modules=list(machine.modules),
                       variables=dict(machine.variables))
        copy.save(self._unique_path(name))
        self.selected.emit(copy)

    def delete(self, machine: Machine) -> None:
        if QMessageBox.question(self, "Löschen?", f"„{machine.name}“ löschen?\n\nNur die Zusammenstellung wird "
                                "gelöscht – Bausteine und erstellte PDFs bleiben erhalten.") \
                != QMessageBox.StandardButton.Yes:
            return
        if machine.path:
            machine.path.unlink(missing_ok=True)
        ws = self.win.workspace
        if ws.machine is not None and ws.machine.path == machine.path:
            ws.load(None)
            rest = self.win.lib.machines()
            if rest:
                self.selected.emit(Machine.load(rest[0]))
                return
        self.refresh()


# ---------------------------------------------------------------- library (middle)

class LibraryTile(DraggableTile):
    drag_kind = DragController.MODULE

    def __init__(self, ws: "Workspace", module: Module, used: bool):
        super().__init__()
        self._init_drag(ws)
        self.module = module
        self.setObjectName("tile")
        self.setProperty("used", used)
        self.setFixedSize(172, 110)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        lang = ws.lang
        icon_name, color = slot_style(module.slot)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 10, 10)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(badge(icon_name, color, 28, 16, radius=7), 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch()
        if used:
            ok = icon_label("check-circle", OK, 16)
            ok.setToolTip("Ist in der Anleitung enthalten")
            top.addWidget(ok, 0, Qt.AlignmentFlag.AlignVCenter)
        self._more = icon_button("dots", "Baustein-Aktionen", color=TEXT_SECONDARY, size=15, box=THEME.space_xl)
        self._more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._more.setMenu(ws.library.module_menu(module, self))
        self._set_hover_action(self._more)
        top.addWidget(self._more, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(top)
        title = ElidedLabel(module.label(lang), "tileTitle", lines=2)
        title.setFixedHeight(36)
        lay.addWidget(title)
        lay.addStretch()
        have = module.languages()
        meta = [" ".join(c.upper() for c in have)] if have else ["Kein Word-Dokument"]
        bottom = QHBoxLayout()
        bottom.setSpacing(4)
        bottom.addWidget(label(" · ".join(meta), "hint"))
        bottom.addStretch()
        if (dm := draft_marker(module)) is not None:
            bottom.addWidget(dm)
        if have and lang not in have:
            warn = icon_label("globe", WARN, 14)
            warn.setToolTip(f"Kein Text auf {LANG_LABELS.get(lang, lang)} – deutscher Text wird verwendet")
            bottom.addWidget(warn)
        lay.addLayout(bottom)
        tip = [module.label(lang), f"Version {module.version}"]
        if module.description:
            tip.append(module.description)
        tip.append("Ziehen oder doppelklicken zum Hinzufügen")
        self.setToolTip("\n".join(tip))

    def drag_payload(self) -> str:
        return self.module.id

    def mouseDoubleClickEvent(self, e):
        self.ws.add_module(self.module.id)

    def contextMenuEvent(self, e):
        self.ws.library.module_menu(self.module, self).exec(e.globalPos())


class LibraryPanel(QFrame):
    def __init__(self, ws: "Workspace"):
        super().__init__()
        self.ws = ws
        self.setObjectName("panel")
        self.setMinimumWidth(340)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 10, 12)
        lay.setSpacing(10)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 6, 0)
        head.setSpacing(8)
        head.addWidget(icon_label("layers", ACCENT, 17), 0, Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(label("Bibliothek", "panelTitle"), 0, Qt.AlignmentFlag.AlignVCenter)
        head.addSpacing(8)
        self.search = SearchField("Baustein suchen …", compact=True)
        self.search.textChanged.connect(lambda: self.refresh())
        self.search.setMinimumWidth(90)
        head.addWidget(self.search, 1, Qt.AlignmentFlag.AlignVCenter)
        self.add_btn = action_button(
            "Word-Datei hinzufügen", variant="secondary", size="sm",
            icon_name="upload", slot=lambda: self.import_file(),
            tip="Neue oder geänderte Word-Datei hinzufügen",
        )
        head.addWidget(self.add_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(head)
        self.hint = ElidedLabel("Per Doppelklick oder Ziehen hinzufügen · Zum Entfernen zurückziehen", "hint")
        lay.addWidget(self.hint)
        host = QWidget()
        self.sections = QVBoxLayout(host)
        self.sections.setContentsMargins(0, 0, 8, 0)
        self.sections.setSpacing(6)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setWidget(host)
        lay.addWidget(sc, 1)

    def refresh(self) -> None:
        clear_layout(self.sections)
        lib = self.ws.win.lib
        lang = self.ws.lang
        used = set(self.ws.machine.modules) if self.ws.machine else set()
        flt = self.search.text().strip().lower()
        shown_any = False
        for slot in lib.slots:
            mods = [m for m in sorted(lib.modules_in_slot(slot.id), key=lambda m: m.label(lang))
                    if not flt or flt in (m.label(lang) + " " + m.id).lower()]
            if not mods:
                continue
            shown_any = True
            icon_name, color = slot_style(slot.id)
            h = QHBoxLayout()
            h.setContentsMargins(0, 10, 0, 2)
            h.setSpacing(6)
            h.addWidget(icon_label(icon_name, color, 15), 0, Qt.AlignmentFlag.AlignVCenter)
            h.addWidget(label(slot.label("de"), "sectionTitle"), 0, Qt.AlignmentFlag.AlignVCenter)
            rule = ("eine Variante wählen" if slot.max == 1 and len(mods) > 1 else
                    "mehrere möglich" if slot.max is None else "")
            if slot.required:
                rule = (rule + " · " if rule else "") + "Pflicht"
            if rule:
                h.addWidget(label(rule, "hint"), 0, Qt.AlignmentFlag.AlignVCenter)
            h.addStretch()
            self.sections.addLayout(h)
            box = QWidget()
            flow = FlowLayout(box, spacing=10)
            for m in mods:
                flow.addWidget(LibraryTile(self.ws, m, m.id in used))
            self.sections.addWidget(box)
        if not shown_any:
            self.sections.addWidget(EmptyState("search", "Keine Bausteine gefunden",
                                               "Suchbegriff ändern oder neue Word-Datei hinzufügen."))
        self.sections.addStretch()

    def module_menu(self, module: Module, parent: QWidget) -> PopupMenu:
        menu = PopupMenu(parent)
        in_manual = self.ws.machine is not None and module.id in self.ws.machine.modules
        if in_manual:
            menu.add_item("x", "Aus der Anleitung entfernen",
                          lambda: self.ws.remove_index(self.ws.machine.modules.index(module.id)))
        else:
            menu.add_item("plus", "Zur Anleitung hinzufügen",
                          lambda: self.ws.add_module(module.id), ACCENT)
        menu.addSeparator()
        menu.add_item("edit", "Baustein bearbeiten …", lambda: self.ws.open_module_editor(module.id))
        lang = self.ws.lang
        have = module.languages()
        if have:
            p = module.docx_path(lang) if lang in have else module.docx_path(have[0])
            menu.add_item("word", f"In Word öffnen ({p.stem.upper()})", lambda: open_module_in_word(p, parent))
        if have or module.word_revisions:
            menu.add_item("history", "Versionsverlauf …",
                          lambda: self.ws.show_revision_history(module.id, lang))
        menu.add_item("upload", "Neue Fassung / Übersetzung hochladen …",
                      lambda: self.import_file(module.id))
        menu.add_item("folder", "Ordner öffnen", lambda: open_path(module.path))
        return menu

    def edit(self, mid: str) -> None:
        dlg = ModuleDialog(self.ws.win.lib, self.ws.win.lib.modules[mid], self, lang=self.ws.lang)
        dlg.exec()
        self.ws.reload_library()

    def import_file(self, module_id: str | None = None) -> None:
        self.ws.open_import_panel(module_id)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.add_btn.setText("" if self.width() < 540 else "Word-Datei hinzufügen")
        self.hint.setVisible(self.width() >= 500)

    def set_drop_highlight(self, on: bool) -> None:
        """Shown while a chapter tile is dragged over the library: dropping removes it."""
        if bool(self.property("dropTarget")) != on:
            self.setProperty("dropTarget", on)
            repolish(self)


# ---------------------------------------------------------------- manual (right)

class ChapterTile(DraggableTile):
    drag_kind = DragController.CHAPTER

    def __init__(self, ws: "Workspace", index: int, module: Module, entries: list[Entry]):
        super().__init__()
        self._init_drag(ws)
        self.index = index
        self.module = module
        self.setObjectName("chapterTile")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        lang = ws.lang
        icon_name, color = slot_style(module.slot)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(7)
        row.addWidget(icon_label("grip", TEXT_SUBTLE, 14))
        nums = [e.number for e in entries]
        num = label(nums[0] if len(nums) == 1 else (f"{nums[0]}–{nums[-1]}" if nums else "–"), "chapterNo")
        num.setFixedWidth(40)
        num.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(num)
        row.addWidget(badge(icon_name, color, 28, 15, radius=7))
        col = QVBoxLayout()
        col.setSpacing(1)
        title = ElidedLabel(module.label(lang), "tileTitle")
        col.addWidget(title)
        subs = sum(len(e.children) for e in entries)
        slot = ws.win.lib.slot(module.slot)
        bits = [slot.label("de") if slot else module.slot]
        if len(entries) > 1:
            bits.append(f"{len(entries)} Kapitel")
        if subs:
            bits.append(f"{subs} Abschnitte")
        sub = ElidedLabel(" · ".join(bits), "hint")
        col.addWidget(sub)
        row.addLayout(col, 1)
        if (dm := draft_marker(module, 15)) is not None:
            row.addWidget(dm)
        if module.has_text() and lang not in module.languages():
            w = icon_label("globe", WARN, 15)
            w.setToolTip(f"Kein Text auf {LANG_LABELS.get(lang, lang)} – deutscher Text wird verwendet")
            row.addWidget(w)
        expanded = module.id in ws.expanded
        self.expand_btn = icon_button("chevron-down" if expanded else "chevron-right",
                                      "Gliederung anzeigen", self.toggle, MUTED, size=14, box=24)
        self.expand_btn.setEnabled(bool(entries))
        row.addWidget(self.expand_btn)
        self._remove_btn = icon_button("x", "Aus der Anleitung entfernen",
                                       lambda: ws.remove_index(self.index), TEXT_SECONDARY, size=14, box=THEME.space_xl)
        self._set_hover_action(self._remove_btn)
        row.addWidget(self._remove_btn)
        outer.addLayout(row)
        self.details = label("", "outlineText", wrap=True)
        lines = []
        for e in entries:
            if len(entries) > 1:
                lines.append(f"<b>{e.number}&nbsp;&nbsp;{e.text}</b>")
            lines += [f"<span style='color:{MUTED}'>{c.number}</span>&nbsp;&nbsp;{c.text}" for c in e.children]
        self.details.setText("<br>".join(lines) or f"<span style='color:{MUTED}'>keine Unterkapitel</span>")
        self.details.setContentsMargins(72, 0, 8, 6)
        self.details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.details.setVisible(expanded)
        outer.addWidget(self.details)

    def toggle(self) -> None:
        vis = not self.details.isVisible()
        self.details.setVisible(vis)
        self.expand_btn.setIcon(icon("chevron-down" if vis else "chevron-right", MUTED, 14))
        (self.ws.expanded.add if vis else self.ws.expanded.discard)(self.module.id)

    def drag_payload(self) -> str:
        return str(self.index)

    def mouseDoubleClickEvent(self, e):
        self.toggle()

    def contextMenuEvent(self, e):
        self.ws.library.module_menu(self.module, self).exec(e.globalPos())


class ChapterList(QWidget):
    """Vertical list of chapter tiles; drop target for library tiles and for reordering."""

    def __init__(self, ws: "Workspace"):
        super().__init__()
        self.ws = ws
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 4, 0)
        self.lay.setSpacing(6)
        self.tiles: list[ChapterTile] = []
        self.indicator = QFrame()
        self.indicator.setObjectName("dropIndicator")
        self.indicator.setFixedHeight(3)
        self.indicator.hide()
        self.empty = QLabel("Bausteine aus der Bibliothek hierher ziehen")
        self.empty.setObjectName("emptyDrop")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(140)

    def set_tiles(self, tiles: list[ChapterTile]) -> None:
        self.indicator.setParent(None)
        self.empty.setParent(None)
        clear_layout(self.lay)
        self.tiles = tiles
        for t in tiles:
            self.lay.addWidget(t)
        if not tiles:
            self.lay.addWidget(self.empty)
            self.empty.show()
        self.lay.addStretch()

    def index_at(self, y: int) -> int:
        for i, t in enumerate(self.tiles):
            if y < t.geometry().center().y():
                return i
        return len(self.tiles)

    def show_indicator(self, idx: int) -> None:
        if self.indicator.isVisible() and self.lay.indexOf(self.indicator) == idx:
            return
        self.lay.removeWidget(self.indicator)
        self.lay.insertWidget(idx, self.indicator)
        self.indicator.show()

    def hide_indicator(self) -> None:
        self.lay.removeWidget(self.indicator)
        self.indicator.hide()


class VariablesPanel(QFrame):
    """In-app machine variables form embedded inside `manual_stack` (zero popup window)."""

    back_requested = Signal()
    applied = Signal(dict)

    def __init__(self, ws: "Workspace", *, embedded: bool = True):
        super().__init__()
        self.ws = ws
        self._embedded = embedded
        self.edits: dict[str, QLineEdit] = {}
        if embedded:
            self.setObjectName("panel")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16 if embedded else 0, 12 if embedded else 0,
                               16 if embedded else 0, 14 if embedded else 0)
        lay.setSpacing(10)

        if embedded:
            head = QHBoxLayout()
            head.setSpacing(8)
            head.addWidget(
                action_button("Zurück", variant="ghost", size="sm",
                              icon_name="chevron-left", slot=self.back_requested.emit),
                0, Qt.AlignmentFlag.AlignVCenter,
            )
            head.addWidget(HairlineDivider(Qt.Orientation.Vertical, length=16),
                           0, Qt.AlignmentFlag.AlignVCenter)
            head.addWidget(label("Maschinendaten", "panelTitle"), 0, Qt.AlignmentFlag.AlignVCenter)
            head.addStretch()
            lay.addLayout(head)
            lay.addWidget(label(
                "Diese Angaben ersetzen {{Name}} in Titelseite, Kopfzeile und Texten. "
                "Leere Felder verwenden den grauen Vorschlag.",
                "hint", wrap=True,
            ))

        host = QWidget()
        body = QVBoxLayout(host)
        body.setContentsMargins(0, 0, 6 if embedded else 0, 0)
        body.setSpacing(10)
        self.form = QFormLayout()
        self.form.setVerticalSpacing(10)
        self.form.setHorizontalSpacing(14)
        if embedded:
            self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
            self.form.setVerticalSpacing(6)
        body.addLayout(self.form)

        # Inline add-custom-field bar
        self._custom_row = QFrame()
        self._custom_row.setObjectName("inlineCreateRow")
        cr = QHBoxLayout(self._custom_row)
        cr.setContentsMargins(6, 4, 4, 4)
        cr.setSpacing(4)
        self._custom_edit = QLineEdit()
        self._custom_edit.setPlaceholderText("Feldname (z. B. Spannung) …")
        self._custom_edit.returnPressed.connect(self._commit_custom)
        cr.addWidget(self._custom_edit, 1)
        cr.addWidget(icon_button("check", "Feld anlegen", self._commit_custom, ACCENT, size=14, box=24))
        cr.addWidget(icon_button("x", "Abbrechen", self._cancel_custom, TEXT_SUBTLE, size=14, box=24))
        self._custom_row.hide()
        body.addWidget(self._custom_row)

        body.addWidget(
            action_button("Eigenes Feld hinzufügen", variant="ghost", size="sm",
                          icon_name="plus", slot=self._start_custom),
            0, Qt.AlignmentFlag.AlignLeft,
        )
        body.addStretch()

        sc = self._scroll = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setWidget(host)
        lay.addWidget(sc, 1)

        if embedded:
            lay.addWidget(HairlineDivider())
            footer = QHBoxLayout()
            footer.setSpacing(8)
            footer.addStretch()
            footer.addWidget(action_button("Abbrechen", variant="secondary", size="md",
                                           slot=self.back_requested.emit))
            footer.addWidget(action_button("Übernehmen", variant="primary", size="md",
                                           slot=self._apply))
            lay.addLayout(footer)

    def load_machine(self) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)
        self.edits.clear()
        self._cancel_custom()
        m = self.ws.machine
        if m is None:
            return
        lib = self.ws.win.lib
        defaults = lib.default_variables(m.language)
        labels = {v["key"]: v.get("label", v["key"]) for v in lib.variables}
        for key in [v["key"] for v in lib.variables] + [k for k in m.variables if k not in labels]:
            e = QLineEdit(m.variables.get(key, ""))
            e.setPlaceholderText(defaults.get(key, ""))
            e.setCursorPosition(0)
            row_lbl = label(labels.get(key, key), "fieldLabel") if self._embedded else labels.get(key, key)
            self.form.addRow(row_lbl, e)
            self.edits[key] = e
        self._scroll.verticalScrollBar().setValue(0)

    def _start_custom(self) -> None:
        self._custom_edit.clear()
        self._custom_row.show()
        self._custom_edit.setFocus()

    def _cancel_custom(self) -> None:
        self._custom_edit.clear()
        self._custom_row.hide()

    def _commit_custom(self) -> None:
        key = self._custom_edit.text().strip()
        self._cancel_custom()
        if key and key not in self.edits:
            e = QLineEdit()
            row_lbl = label(key, "fieldLabel") if self._embedded else key
            self.form.addRow(row_lbl, e)
            self.edits[key] = e
            e.setFocus()

    def values(self) -> dict[str, str]:
        return {k: e.text() for k, e in self.edits.items() if e.text()}

    def _apply(self) -> None:
        self.applied.emit(self.values())


class VariablesDialog(BaseDialog):
    """Standalone modal wrapper around `VariablesPanel` for compatibility."""

    def __init__(self, ws: "Workspace"):
        super().__init__(
            ws,
            title="Maschinendaten",
            subtitle=("Diese Angaben ersetzen die Platzhalter {{Name}} in Titelseite, Kopfzeile und "
                      "Texten. Leere Felder verwenden den grauen Vorschlag."),
            icon_name="edit",
        )
        self.setMinimumWidth(560)
        self.panel = VariablesPanel(ws, embedded=False)
        self.panel.load_machine()
        self.edits = self.panel.edits
        self.body.addWidget(self.panel, 1)
        self.add_footer_button("Abbrechen", variant="secondary", slot=self.reject)
        self.add_footer_button("Übernehmen", variant="primary", slot=self.accept)

    def values(self) -> dict[str, str]:
        return self.panel.values()


class ManualPanel(QFrame):
    def __init__(self, ws: "Workspace"):
        super().__init__()
        self.ws = ws
        self.setObjectName("panel")
        self.setMinimumWidth(360)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(icon_label("file", ACCENT, 17), 0, Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(label("Anleitung", "panelTitle"), 0, Qt.AlignmentFlag.AlignVCenter)
        self.count_label = label("", "hint")
        head.addWidget(self.count_label, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addStretch()
        head.addWidget(icon_button("sort", "Standard-Reihenfolge herstellen", ws.sort_standard, size=15, box=28),
                       0, Qt.AlignmentFlag.AlignVCenter)
        self.undo_btn = icon_button("undo", shortcut_tip("Rückgängig", "Ctrl+Z"), ws.undo, size=15, box=28)
        head.addWidget(self.undo_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(head)

        # Compact machine metadata card (cleanly grouped label + control pairs)
        data = QFrame()
        data.setObjectName("subCard")
        data_outer = QVBoxLayout(data)
        data_outer.setContentsMargins(12, 10, 12, 8)
        data_outer.setSpacing(8)
        dl = QGridLayout()
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setHorizontalSpacing(10)
        dl.setVerticalSpacing(8)
        self.var_edits: dict[str, QLineEdit] = {}
        for i, (key, text) in enumerate(MAIN_VARIABLES):
            r, c = divmod(i, 2)
            cell = QVBoxLayout()
            cell.setContentsMargins(0, 0, 0, 0)
            cell.setSpacing(3)
            cell.addWidget(label(text, "fieldLabel"))
            if key == "Maschinentyp":
                field = Dropdown()
                field.setEditable(True)
                field.setInsertPolicy(Dropdown.InsertPolicy.NoInsert)
                field.addItems(ws.win.lib.config.get("machine_types") or [])
                field.setCurrentIndex(-1)
                field.textActivated.connect(ws.vars_changed)
                e = field.lineEdit()
            else:
                field = e = QLineEdit()
            e.textEdited.connect(ws.vars_changed)
            self.var_edits[key] = e
            cell.addWidget(field)
            dl.addLayout(cell, r, c)
        data_outer.addLayout(dl)
        more = action_button("Alle Maschinendaten …", variant="ghost", size="sm",
                             icon_name="edit", slot=ws.edit_all_vars)
        data_outer.addWidget(more, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(data)

        self.chapters = ChapterList(ws)
        sc = self.chapter_scroll = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setWidget(self.chapters)
        lay.addWidget(sc, 1)

        # Status & build result actions
        self.issues = label("", None, wrap=True)
        self.issues.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.issues)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        lay.addWidget(self.progress)
        self.status = label("", "hint", wrap=True)
        self.status.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.status)
        res = QHBoxLayout()
        res.setSpacing(6)
        self.open_pdf = action_button("PDF-Vorschau", variant="primary", size="sm",
                                      icon_name="pdf", icon_color=TEXT_ON_ACCENT, slot=ws.preview_pdf)
        self.open_doc = action_button("Word", variant="secondary", size="sm",
                                      icon_name="word", icon_color=ACCENT,
                                      slot=lambda: ws.open_result("docx"), tip="In Word öffnen")
        self.open_html = action_button("Im Browser", variant="secondary", size="sm",
                                       icon_name="globe", icon_color=ACCENT,
                                       slot=lambda: ws.open_result("html"))
        self.open_dir = icon_button("folder", "Ausgabeordner öffnen", lambda: ws.open_result("dir"), size=15, box=28)
        self.log_btn = icon_button("info", "Protokoll ein- oder ausblenden", self._toggle_log, size=15, box=28)
        for b in (self.open_pdf, self.open_doc, self.open_html, self.open_dir, self.log_btn):
            b.hide()
            res.addWidget(b)
        res.addStretch()
        lay.addLayout(res)
        self.log = QPlainTextEdit()
        self.log.setObjectName("codeView")
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(140)
        self.log.hide()
        lay.addWidget(self.log)

    def _toggle_log(self) -> None:
        self.log.setVisible(not self.log.isVisible())


# ---------------------------------------------------------------- workspace

class BuildWorker(QObject):
    """Runs job(log) in a thread: the PDF build or the panel export."""
    log = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, job):
        super().__init__()
        self.job = job

    def run(self):
        try:
            self.done.emit(self.job(self.log.emit))
        except BuildError as e:
            self.failed.emit("<br>".join(i.message for i in e.issues))
        except Exception as e:  # pragma: no cover - shown to the user
            self.log.emit(traceback.format_exc())
            self.failed.emit(str(e))


class Workspace(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.machine: Machine | None = None
        self.history: list[list[str]] = []
        self.expanded: set[str] = set()
        self.thread: QThread | None = None
        self.last_result = None
        self.drag = DragController(self)
        self.save_timer = QTimer(self, singleShot=True, interval=400, timeout=self._autosave)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Clean unified 40px top bar with open draggable space in the middle
        self._sidebar_collapsed = False
        self.header_bar = WindowDragBar()
        self.header_bar.setObjectName("workspaceHeader")
        self.header_bar.setFixedHeight(THEME.topbar_height)
        self._header_layout = QHBoxLayout(self.header_bar)
        self._header_layout.setContentsMargins(14, 0, 12, 0)
        self._header_layout.setSpacing(8)

        self.sidebar_open_btn = icon_button(
            "sidebar", shortcut_tip("Seitenleiste einblenden", "Ctrl+\\"),
            win.toggle_sidebar, TEXT_SECONDARY, size=15, box=26,
        )
        self.sidebar_open_btn.hide()
        self._header_layout.addWidget(self.sidebar_open_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.head_badge = badge("machine", ACCENT, 24, 13, radius=6)
        self._header_layout.addWidget(self.head_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.name_edit = InlineTitleEdit(min_width=90, max_width=360)
        self.name_edit.setToolTip("Name der Maschine – zum Ändern klicken")
        self.name_edit.textEdited.connect(self._name_changed)
        self.name_edit.editingFinished.connect(lambda: self.name_edit.setCursorPosition(0))
        self._header_layout.addWidget(self.name_edit, 0, Qt.AlignmentFlag.AlignVCenter)

        self.type_pill = StatusPill("", tone="neutral")
        self.type_pill.hide()
        self._header_layout.addWidget(self.type_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        # Open center drag handle for moving/maximizing the window
        self._header_layout.addStretch(1)

        self.lang_control = SegmentedControl(size="sm")
        self.lang_control.changed.connect(self.set_language)
        self._header_layout.addWidget(self.lang_control, 0, Qt.AlignmentFlag.AlignVCenter)

        self._header_layout.addWidget(HairlineDivider(Qt.Orientation.Vertical, length=16),
                                      0, Qt.AlignmentFlag.AlignVCenter)

        self.panel_btn = action_button(
            "Panel", size="sm", icon_name="monitor",
            tip="Panel-Designer öffnen oder die gespeicherte Anleitung direkt als HTML exportieren",
        )
        self.panel_menu = PopupMenu(self.panel_btn)
        self.design_action = self.panel_menu.add_item("edit", "Im Panel-Designer bearbeiten …", self.design_panel)
        self.export_action = self.panel_menu.add_item("monitor", "Direkt als HTML exportieren", self.build_panel)
        self.panel_btn.setMenu(self.panel_menu)
        self._header_layout.addWidget(self.panel_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.build_btn = action_button(
            "PDF erstellen", variant="primary", size="sm",
            icon_name="play", icon_color=TEXT_ON_ACCENT, slot=self.build,
            tip=shortcut_tip("Anleitung als Word & PDF erzeugen", "Ctrl+B"),
        )
        self._header_layout.addWidget(self.build_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(self.header_bar)

        # Update notification banner sits flush beneath the top bar (never colliding with traffic lights)
        self.update_banner = UpdateBanner(win)
        outer.addWidget(self.update_banner)

        # Main workspace canvas
        body_host = QWidget()
        body_host.setObjectName("workspaceBody")
        lay = QVBoxLayout(body_host)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(10)

        self.body = PanelSplitter(Qt.Orientation.Horizontal)
        self.body.setChildrenCollapsible(False)
        self.library = LibraryPanel(self)
        self.manual = ManualPanel(self)
        self.module_editor = ModuleEditor()
        self.module_editor.back_requested.connect(self.close_module_editor)
        self.module_editor.saved.connect(self.reload_library)
        self.module_editor.history_requested.connect(self.show_revision_history)
        self.import_panel = ImportPanel(win.lib, self, embedded=True)
        self.import_panel.back_requested.connect(self.close_import_panel)
        self.import_panel.imported.connect(self._on_imported)
        self.library_stack = ViewStack()
        self.library_stack.addWidget(self.library)
        self.library_stack.addWidget(self.module_editor)
        self.library_stack.addWidget(self.import_panel)

        self.variables_panel = VariablesPanel(self, embedded=True)
        self.variables_panel.back_requested.connect(self.close_variables_panel)
        self.variables_panel.applied.connect(self._apply_variables)
        self.manual_stack = ViewStack()
        self.manual_stack.addWidget(self.manual)
        self.manual_stack.addWidget(self.variables_panel)

        self.body.addWidget(self.library_stack)
        self.body.addWidget(self.manual_stack)
        self.body.setStretchFactor(0, 3)
        self.body.setStretchFactor(1, 2)
        lay.addWidget(self.body, 1)
        outer.addWidget(body_host, 1)

        undo = QAction(self)
        undo.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        undo.setShortcut(QKeySequence.StandardKey.Undo)
        undo.triggered.connect(self.undo)
        self.addAction(undo)
        build = QAction(self)
        build.setShortcut(QKeySequence("Ctrl+B"))
        build.triggered.connect(self.build)
        self.addAction(build)

    def _handle_escape(self) -> None:
        if self.drag.active:
            self.drag.end(None)
        elif self.library_stack.currentWidget() is self.import_panel:
            self.close_import_panel()
        elif self.manual_stack.currentWidget() is self.variables_panel:
            self.close_variables_panel()

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        self._sidebar_collapsed = collapsed
        self.sidebar_open_btn.setVisible(collapsed)
        self.sync_chrome_inset()

    def sync_chrome_inset(self) -> None:
        inset = mac_left_inset(self.win) if self._sidebar_collapsed else 0
        self._header_layout.setContentsMargins(inset or 14, 0, 12, 0)

    @property
    def lang(self) -> str:
        return self.machine.language if self.machine else self.win.lib.default_language

    # ---------------------------------------------------------------- load / save
    def load(self, machine: Machine | None) -> None:
        if self.machine is not None:
            self.save_timer.stop()
            self.save()
        self.machine = machine
        self.history = []
        self.last_result = None
        enabled = machine is not None
        for w in (self.name_edit, self.build_btn, self.panel_btn, self.manual, self.library, self.lang_control):
            w.setEnabled(enabled)
        self.name_edit.setText(machine.name if machine else "Keine Maschine gewählt")
        self.name_edit.setCursorPosition(0)
        self.name_edit.setToolTip(machine.name if machine else "")
        self._build_lang_buttons()
        for key, e in self.manual.var_edits.items():
            e.setText(machine.variables.get(key, "") if machine else "")
            e.setCursorPosition(0)
            e.setPlaceholderText(self.win.lib.default_variables(self.lang).get(key, ""))
        for b in (self.manual.open_pdf, self.manual.open_doc, self.manual.open_html, self.manual.open_dir,
                  self.manual.log_btn):
            b.hide()
        self.manual.log.clear()
        self.manual.log.hide()
        self.manual.status.setText(f"Zuletzt erstellt am {fmt_date(machine.last_built)}"
                                   if machine and machine.last_built else "")
        if machine and machine.path:
            self.win.settings.setValue("last_machine", str(machine.path))
        self.refresh()

    def save(self) -> None:
        if self.machine is not None and self.machine.path is not None:
            self.machine.save()

    def _autosave(self) -> None:
        self.save()
        self.win.machines.refresh()

    def _changed(self) -> None:
        self.save_timer.start()

    def reload_library(self) -> None:
        self.win.lib.reload_modules()
        self.refresh()

    # ---------------------------------------------------------------- views
    def open_module_editor(self, module_id: str) -> None:
        if not self.close_module_editor():
            return
        self.close_import_panel()
        self.module_editor.open(self.win.lib.modules[module_id], self.lang)
        self.library_stack.setCurrentWidget(self.module_editor)

    def open_import_panel(self, module_id: str | None = None) -> None:
        if not self.close_module_editor():
            return
        self.import_panel.reset(self.win.lib, module_id=module_id)
        self.library_stack.setCurrentWidget(self.import_panel)

    def close_import_panel(self) -> None:
        if self.library_stack.currentWidget() is self.import_panel:
            self.library_stack.setCurrentWidget(self.library)

    def _on_imported(self, _module_id: str) -> None:
        self.close_import_panel()
        self.reload_library()

    def show_revision_history(self, module_id: str, language: str) -> None:
        editor = self.module_editor
        editing_module = self.library_stack.currentWidget() is editor and editor.module.id == module_id
        if editing_module and editor.dirty:
            choice = QMessageBox.question(
                self, "Ungespeicherte Änderungen", "Baustein speichern und Versionsverlauf öffnen?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if choice != QMessageBox.StandardButton.Save or not editor.save():
                return
        module = Module.load(self.win.lib.modules[module_id].path)
        try:
            for code in module.languages():
                ModuleRevision(module.docx_path(code)).capture()
        except Exception as error:
            QMessageBox.warning(self, "Versionsverlauf", f"Die aktuelle Fassung konnte nicht gesichert werden.\n\n{error}")
        self.reload_library()
        self.win.open_revision_view(self.win.lib.modules[module_id], language, editing_module=editing_module)

    def close_module_editor(self) -> bool:
        if self.library_stack.currentWidget() is self.module_editor:
            if not self.module_editor.confirm_leave():
                return False
            self.module_editor.unload()
            self.library_stack.setCurrentWidget(self.library)
        return True

    def close_variables_panel(self) -> None:
        if self.manual_stack.currentWidget() is self.variables_panel:
            self.manual_stack.setCurrentWidget(self.manual)

    def _build_lang_buttons(self) -> None:
        langs = self.win.lib.languages
        items = [(code.upper(), code, LANG_LABELS.get(code, code)) for code in langs]
        current = self.machine.language if self.machine is not None else None
        self.lang_control.set_items(items, current)
        self.lang_control.setEnabled(self.machine is not None)

    def refresh(self) -> None:
        """Re-render library tiles, chapter tiles and the status line."""
        self.library.refresh()
        lib = self.win.lib
        m = self.machine
        tiles = []
        n_chapters = 0
        if m is not None:
            entries = outline(lib, m)
            by_module: dict[str, list[Entry]] = {}
            for e in entries:
                by_module.setdefault(e.module_id, []).append(e)
            n_chapters = len(entries)
            for i, mid in enumerate(m.modules):
                mod = lib.modules.get(mid)
                if mod is not None:
                    tiles.append(ChapterTile(self, i, mod, by_module.get(mid, [])))
        self.manual.chapters.set_tiles(tiles)
        self.manual.count_label.setText(f"· {n_chapters} Kapitel" if n_chapters else "")
        self.manual.undo_btn.setEnabled(bool(self.history))
        self._update_header_meta()
        self._update_issues()

    def _update_header_meta(self) -> None:
        m = self.machine
        lib = self.win.lib
        typ = (m.variables.get("Maschinentyp") or lib.default_variables(self.lang).get("Maschinentyp", "")) if m else ""
        out = Path(self.win.settings.value("output_dir", str(Path.home() / "Documents" / "Anleitungen")))
        try:
            out_txt = "~/" + out.relative_to(Path.home()).as_posix()
        except ValueError:
            out_txt = str(out)
        if m and typ:
            self.type_pill.setText(typ)
            self.type_pill.setToolTip(f"{typ} · {LANG_LABELS.get(self.lang, self.lang)} · Ausgabe nach {out_txt}")
            self.type_pill.show()
        else:
            self.type_pill.hide()
        self.build_btn.setToolTip(shortcut_tip(f"PDF & Word erstellen → {out_txt}", "Ctrl+B"))

    def _update_issues(self) -> None:
        m = self.machine
        if m is None:
            self.manual.issues.setText("")
            return
        issues = [i for i in self.win.lib.validate(m) if i.level != "info" and "Variable" not in i.message]
        errors = [i for i in issues if i.level == "error"]
        lines = []
        for i in issues[:4]:
            color, sym = (ERROR, "●") if i.level == "error" else (WARN, "▲")
            lines.append(f"<span style='color:{color}'>{sym}</span> {i.message}")
        if len(issues) > 4:
            lines.append(f"<span style='color:{MUTED}'>… und {len(issues) - 4} weitere</span>")
        if not issues:
            lines.append(f"<span style='color:{OK}'>✓</span> <span style='color:{MUTED}'>Bereit zum Erstellen</span>")
        self.manual.issues.setText("<br>".join(lines))
        self.build_btn.setEnabled(not errors and self.thread is None)
        self.panel_btn.setEnabled(not errors and self.thread is None)

    # ---------------------------------------------------------------- editing the module list
    def _snapshot(self) -> None:
        self.history.append(list(self.machine.modules))
        del self.history[:-50]

    def _flash(self, text: str) -> None:
        self.manual.status.setText(f"<span style='color:{MUTED}'>{text}</span>")

    def add_module(self, mid: str, idx: int | None = None) -> None:
        if self.machine is None:
            return
        lib = self.win.lib
        mods = self.machine.modules
        mod = lib.modules.get(mid)
        if mod is None:
            return
        if mid in mods:
            if idx is not None:
                self.move_index(mods.index(mid), idx)
            else:
                self._flash(f"„{mod.label(self.lang)}“ ist schon enthalten.")
            return
        self._snapshot()
        slot = lib.slot(mod.slot)
        if slot is not None and slot.max == 1:
            same = [x for x in mods if x in lib.modules and lib.modules[x].slot == mod.slot]
            if same:
                pos = mods.index(same[0])
                mods[pos] = mid
                self._flash(f"„{lib.modules[same[0]].label(self.lang)}“ durch „{mod.label(self.lang)}“ ersetzt.")
                self._changed()
                self.refresh()
                return
        if idx is None:
            si = lib.slot_index(mod.slot)
            idx = len([x for x in mods if x in lib.modules and lib.slot_index(lib.modules[x].slot) <= si])
        mods.insert(idx, mid)
        self._flash(f"„{mod.label(self.lang)}“ hinzugefügt.")
        self._changed()
        self.refresh()

    def move_index(self, src: int, dst: int) -> None:
        mods = self.machine.modules
        if not (0 <= src < len(mods)) or dst in (src, src + 1):
            return
        self._snapshot()
        mid = mods.pop(src)
        mods.insert(dst - 1 if dst > src else dst, mid)
        self._changed()
        self.refresh()

    def remove_index(self, i: int) -> None:
        mods = self.machine.modules
        if not (0 <= i < len(mods)):
            return
        self._snapshot()
        mid = mods.pop(i)
        mod = self.win.lib.modules.get(mid)
        self._flash(f"„{mod.label(self.lang) if mod else mid}“ entfernt. " + shortcut_tip("Rückgängig", "Ctrl+Z"))
        self._changed()
        self.refresh()

    def undo(self) -> None:
        if self.machine is None or not self.history:
            return
        self.machine.modules = self.history.pop()
        self._changed()
        self.refresh()

    def sort_standard(self) -> None:
        if self.machine is None:
            return
        self._snapshot()
        self.machine.modules = self.win.lib.sort_by_slot(self.machine.modules)
        self._changed()
        self.refresh()

    def set_language(self, code: str) -> None:
        if self.machine is None:
            return
        self.machine.language = code
        for key, e in self.manual.var_edits.items():
            e.setPlaceholderText(self.win.lib.default_variables(code).get(key, ""))
        self._changed()
        self.refresh()

    def vars_changed(self, *_):
        if self.machine is None:
            return
        for key, e in self.manual.var_edits.items():
            if e.text():
                self.machine.variables[key] = e.text()
            else:
                self.machine.variables.pop(key, None)
        self._update_header_meta()
        self._changed()

    def edit_all_vars(self) -> None:
        if self.machine is None:
            return
        self.variables_panel.load_machine()
        self.manual_stack.setCurrentWidget(self.variables_panel)

    def _apply_variables(self, values: dict[str, str]) -> None:
        if self.machine is None:
            return
        self.machine.variables = values
        for key, e in self.manual.var_edits.items():
            e.setText(self.machine.variables.get(key, ""))
        self.close_variables_panel()
        self._changed()
        self.refresh()

    def _name_changed(self, text: str) -> None:
        if self.machine is not None:
            self.machine.name = text.strip() or "Unbenannt"
            self._changed()

    # ---------------------------------------------------------------- build
    def build(self) -> None:
        settings = self.win.settings
        engine = settings.value("engine", "auto")
        self._start(lambda lib, machine, out_dir, log: build_manual(lib, machine, out_dir, pdf=engine != "none",
                                                                 engine=engine, log=log),
                    "Bausteine werden zusammengesetzt …")

    def design_panel(self) -> None:
        from .panel_designer import DesignerSession
        self._start(DesignerSession, "Panel-Vorschau wird erstellt …")

    def build_panel(self) -> None:
        from ..panel.export import build_panel
        self._start(build_panel, "Panel-Anleitung wird erstellt …")

    def _start(self, job, status: str) -> None:
        if self.thread is not None or self.machine is None or not self.build_btn.isEnabled():
            return
        if self.library_stack.currentWidget() is self.module_editor and self.module_editor.dirty:
            choice = QMessageBox.question(
                self, "Ungespeicherte Änderungen", "Baustein speichern und Anleitung erstellen?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if choice != QMessageBox.StandardButton.Save or not self.module_editor.save():
                return
        self.save()
        settings = self.win.settings
        out_dir = Path(settings.value("output_dir", str(Path.home() / "Documents" / "Anleitungen"))).expanduser()
        mp = self.manual
        self.last_result = None
        mp.log.clear()
        for b in (mp.open_pdf, mp.open_doc, mp.open_html, mp.open_dir):
            b.hide()
        self.build_btn.setEnabled(False)
        self.panel_btn.setEnabled(False)
        self.build_btn.setText("Wird erstellt …")
        mp.progress.show()
        mp.status.setText(status)
        m = self.machine
        snapshot = Machine(name=m.name, language=m.language, modules=list(m.modules), variables=dict(m.variables))
        lib = self.win.lib
        self.thread = QThread()
        self.worker = BuildWorker(lambda log: job(lib, snapshot, out_dir, log=log))
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.log.connect(self._log)
        self.worker.done.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.thread.start()

    def _log(self, text: str) -> None:
        self.manual.log.appendPlainText(text)
        if text.startswith("+ "):
            self.manual.status.setText(f"Füge ein: {text[2:]}")
        elif text.startswith("Panel: "):
            self.manual.status.setText(f"Panel: {text[7:]}")
        elif "Inhaltsverzeichnis" in text:
            self.manual.status.setText("Inhaltsverzeichnis und Seitenzahlen werden berechnet …")

    def _finish(self) -> None:
        if self.thread:
            self.thread.quit()
            self.thread.wait()
        self.thread = None
        self.manual.progress.hide()
        self.manual.log_btn.show()
        self.build_btn.setText("PDF erstellen")
        self._update_issues()

    def _done(self, res) -> None:
        self._finish()
        from .panel_designer import DesignerSession
        if isinstance(res, DesignerSession):
            m = self.machine
            if (res.lib is not self.win.lib or m is None or
                    (m.modules, m.language, m.name, m.variables) !=
                    (res.machine.modules, res.machine.language, res.machine.name, res.machine.variables)):
                self.manual.status.setText("Maschinendaten geändert. Bitte Panel-Vorschau erneut öffnen.")
                return
            self.manual.status.setText("Panel-Vorschau erstellt")
            for issue in res.issues:
                self.manual.log.appendPlainText(str(issue))
            self.win.open_designer(res)
            return
        self.last_result = res
        if hasattr(res, "folder"):
            for i in res.issues:
                self.manual.log.appendPlainText(str(i))
            warn = [i for i in res.issues if i.level == "warning"]
            self.manual.status.setText(f"<span style='color:{OK}'>✓ Panel-Anleitung:</span> {res.folder.name}"
                                       + (f" <span style='color:{MUTED}'>· {len(warn)} Hinweise im Protokoll</span>"
                                          if warn else ""))
            self.manual.open_html.show()
            self.manual.open_dir.show()

            def reviewed(messages):
                if self.last_result is not res:
                    return
                for message in messages:
                    self.manual.log.appendPlainText("Layout · " + message)
                if messages:
                    self.manual.status.setText(self.manual.status.text() + f" · {len(messages)} Layout-Hinweise")

            from .panel_designer import review_export
            review_export(self, res.folder, reviewed)
            return
        self.machine.last_built = _dt.datetime.now().isoformat(timespec="minutes")
        self.save()
        for i in res.issues:
            self.manual.log.appendPlainText(str(i))
        warn = [i for i in res.issues if i.level == "warning"]
        name = res.pdf.name if res.pdf else res.docx.name
        self.manual.status.setText(f"<span style='color:{OK}'>✓ Fertig:</span> {name}"
                                   + (f" <span style='color:{MUTED}'>· {len(warn)} Hinweise im Protokoll</span>"
                                      if warn else ""))
        self.manual.open_pdf.setVisible(res.pdf is not None)
        self.manual.open_doc.show()
        self.manual.open_dir.show()
        self.win.machines.refresh()
        if res.pdf is not None:
            self.preview_pdf()

    def _failed(self, msg: str) -> None:
        self._finish()
        self.manual.status.setText(f"<span style='color:{ERROR}'>Fehler:</span> {msg}")
        self.manual.log.show()

    def preview_pdf(self) -> None:
        path = getattr(self.last_result, "pdf", None)
        if path is None:
            return
        if not self.win.open_pdf_view(path):
            QMessageBox.warning(self, "PDF-Vorschau", f"Die PDF-Datei konnte nicht angezeigt werden.\n\n{path}")

    def open_result(self, what: str) -> None:
        r = self.last_result
        if r:
            if hasattr(r, "folder"):
                open_path(r.folder / "index.html" if what == "html" else r.folder)
            else:
                open_path(r.docx if what == "docx" else r.docx.parent)


# ---------------------------------------------------------------- settings

class SettingsView(QWidget):
    """In-app full-workspace settings view with a unified 40px top bar."""

    back_requested = Signal()
    saved = Signal()
    sidebar_toggle_requested = Signal()

    def __init__(self, win: "MainWindow", *, embedded_header: bool = True):
        super().__init__()
        self.win = win
        self.new_lib: Library | None = None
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
        self._hl.addWidget(label("Einstellungen", "panelTitle"), 0, Qt.AlignmentFlag.AlignVCenter)
        self._hl.addStretch(1)
        self._hl.addWidget(
            action_button("Abbrechen", variant="secondary", size="sm", slot=self.back_requested.emit),
            0, Qt.AlignmentFlag.AlignVCenter,
        )
        self._hl.addWidget(
            action_button("Speichern", variant="primary", size="sm", slot=self.save),
            0, Qt.AlignmentFlag.AlignVCenter,
        )

        if embedded_header:
            outer.addWidget(self.header_bar)
        else:
            self.header_bar.hide()

        scroll_host = QWidget()
        scroll_host.setObjectName("workspaceBody")
        center = QHBoxLayout(scroll_host)
        center.setContentsMargins(20 if embedded_header else 0, 18 if embedded_header else 0,
                                  20 if embedded_header else 0, 20 if embedded_header else 0)
        if embedded_header:
            center.addStretch(1)

        col_host = QWidget()
        if embedded_header:
            col_host.setMaximumWidth(740)
            col_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        col = QVBoxLayout(col_host)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)

        # Library & PDF card
        c_lib, ll = card(padding=(18, 16, 18, 16), spacing=12)
        ll.addWidget(label("Bibliothek & Ausgabe", "sectionTitle"))
        form = QFormLayout()
        form.setVerticalSpacing(10)
        form.setHorizontalSpacing(16)
        self.lib_edit = QLineEdit()
        self.lib_edit.setReadOnly(True)
        r1 = QHBoxLayout()
        r1.setSpacing(6)
        r1.addWidget(self.lib_edit)
        r1.addWidget(action_button("Ändern …", variant="secondary", size="md",
                                   icon_name="folder", slot=self._choose_lib))
        form.addRow("Bibliothek:", r1)
        form.addRow("", label("Ordner mit allen Bausteinen und Maschinen. Für mehrere Benutzer auf ein "
                              "Netzlaufwerk legen.", "hint", wrap=True))
        self.out_edit = QLineEdit()
        r2 = QHBoxLayout()
        r2.setSpacing(6)
        r2.addWidget(self.out_edit)
        r2.addWidget(action_button("Ändern …", variant="secondary", size="md",
                                   icon_name="folder", slot=self._choose_out))
        form.addRow("Fertige Anleitungen:", r2)
        self.engine = Dropdown()
        form.addRow("Seitenzahlen && PDF mit:", self.engine)
        form.addRow("", label("Inhaltsverzeichnis, Seitenzahlen und PDF erzeugt Microsoft Word oder LibreOffice. "
                              "„Automatisch“ nimmt Word, falls vorhanden.", "hint", wrap=True))
        ll.addLayout(form)
        col.addWidget(c_lib)

        # Updates card
        c_upd, ul = card(padding=(18, 16, 18, 16), spacing=10)
        row = QHBoxLayout()
        row.addWidget(label("Updates", "sectionTitle"), 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(8)
        row.addWidget(StatusPill(f"v{__version__}", tone="accent"), 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch()
        self.check_btn = action_button("Nach Updates suchen", variant="secondary", size="sm",
                                       icon_name="upload", slot=self._check_now)
        row.addWidget(self.check_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        ul.addLayout(row)
        ul.addWidget(action_button("Was ist neu?", variant="link", size="sm",
                                   slot=lambda: self.win.updates.show_whats_new()))
        self.update_result = label("", None, wrap=True)
        self.update_result.setTextFormat(Qt.TextFormat.RichText)
        self.update_result.hide()
        ul.addWidget(self.update_result)
        self.auto_check = QCheckBox("Beim Start automatisch nach Updates suchen")
        ul.addWidget(self.auto_check)
        ul.addSpacing(2)
        ul.addWidget(label("Update-Quelle (nur ändern, wenn nötig):", "fieldLabel"))
        self.feed_edit = QLineEdit()
        self.feed_edit.setPlaceholderText("Standard: Bibliothek/updates, danach GitHub")
        ul.addWidget(self.feed_edit)
        ul.addWidget(label("Ein Ordner (z. B. auf dem Netzlaufwerk) oder eine Web-Adresse, unter der "
                           "latest.json liegt.", "hint", wrap=True))
        ok, reason = updater.can_self_update()
        if not ok:
            ul.addWidget(label(reason, "hint", wrap=True))
        col.addWidget(c_upd)
        col.addStretch()

        center.addWidget(col_host, 1 if not embedded_header else 10)
        if embedded_header:
            center.addStretch(1)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setWidget(scroll_host)
        outer.addWidget(sc, 1)
        self.load()

    def load(self) -> None:
        self.new_lib = None
        self.lib_edit.setText(str(self.win.lib.root))
        self.out_edit.setText(self.win.settings.value("output_dir", str(Path.home() / "Documents" / "Anleitungen")))
        self.engine.clear()
        for e in ["auto"] + available_engines():
            self.engine.addItem(ENGINE_NAMES[e], e)
        self.engine.setCurrentIndex(max(0, self.engine.findData(self.win.settings.value("engine", "auto"))))
        self.auto_check.setChecked(str(self.win.settings.value("auto_update_check", "true")) == "true")
        self.feed_edit.setText(self.win.settings.value("update_feed", "") or "")
        self.update_result.hide()

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        self._sidebar_collapsed = collapsed
        self.sidebar_open_btn.setVisible(collapsed)
        self.sync_chrome_inset()

    def sync_chrome_inset(self) -> None:
        inset = mac_left_inset(self.window()) if self._sidebar_collapsed else 0
        self._hl.setContentsMargins(inset or 14, 0, 12, 0)

    def _choose_lib(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Bibliothek wählen", self.lib_edit.text())
        if not d:
            return
        try:
            self.new_lib = Library(Path(d))
            self.lib_edit.setText(d)
        except FileNotFoundError:
            QMessageBox.warning(self, "Keine Bibliothek", "In diesem Ordner gibt es keine library.yaml.")

    def _choose_out(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Ordner für fertige Anleitungen", self.out_edit.text())
        if d:
            self.out_edit.setText(d)

    def _check_now(self) -> None:
        s = self.win.settings
        s.setValue("update_feed", self.feed_edit.text().strip())
        s.remove("skipped_version")
        self.check_btn.setEnabled(False)
        self.update_result.show()
        self.update_result.setText("Suche …")
        mgr = self.win.updates

        def done(res):
            mgr.checked.disconnect(done)
            self.check_btn.setEnabled(True)
            self.update_result.setText(describe(res))
        mgr.checked.connect(done)
        mgr.check(silent=False)

    def save(self) -> bool:
        if self.new_lib is not None and not self.win.workspace.close_module_editor():
            return False
        s = self.win.settings
        s.setValue("update_feed", self.feed_edit.text().strip())
        s.setValue("auto_update_check", "true" if self.auto_check.isChecked() else "false")
        s.setValue("output_dir", self.out_edit.text())
        s.setValue("engine", self.engine.currentData())
        if self.new_lib is not None:
            s.setValue("library", str(self.new_lib.root))
            self.win.set_library(self.new_lib)
        else:
            self.win.workspace.refresh()
        self.saved.emit()
        return True


class SettingsDialog(BaseDialog):
    """Standalone modal wrapper around `SettingsView` for compatibility."""

    def __init__(self, win: "MainWindow"):
        super().__init__(
            win,
            title="Einstellungen",
            subtitle="Bibliothek, Ausgabeordner und automatische Updates konfigurieren.",
            icon_name="settings",
        )
        self.setMinimumWidth(680)
        self.view = SettingsView(win, embedded_header=False)
        self.body.addWidget(self.view, 1)
        self.add_footer_button("Abbrechen", variant="secondary", slot=self.reject)
        self.add_footer_button("Speichern", variant="primary", slot=self._ok)

    def _ok(self) -> None:
        if self.view.save():
            self.accept()


# ---------------------------------------------------------------- window

class MainWindow(QMainWindow):
    def __init__(self, lib: Library):
        super().__init__()
        self.settings = app_settings()
        self.lib = lib
        self.setWindowTitle("Clipbook")
        self.resize(1480, 900)
        self.setMinimumSize(980, 640)
        install_window_chrome_hook(self, on_chrome_changed=self._sync_chrome_insets)

        root = QWidget()
        root.setObjectName("page")
        rl = QHBoxLayout(root)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)

        self.workspace = Workspace(self)
        self.update_banner = self.workspace.update_banner
        self.pdf_view = PdfPreviewView(self)
        self.pdf_view.back_requested.connect(self.show_workspace)
        self.pdf_view.sidebar_toggle_requested.connect(self.toggle_sidebar)

        self._revision_editing_module = False
        self.revision_view = RevisionPanel(self, embedded_header=True)
        self.revision_view.back_requested.connect(self.show_workspace)
        self.revision_view.restored_changed.connect(self._on_revision_restored)
        self.revision_view.sidebar_toggle_requested.connect(self.toggle_sidebar)

        self.settings_view = SettingsView(self, embedded_header=True)
        self.settings_view.back_requested.connect(self.show_workspace)
        self.settings_view.saved.connect(self.show_workspace)
        self.settings_view.sidebar_toggle_requested.connect(self.toggle_sidebar)

        self.view_stack = ViewStack()
        self.view_stack.addWidget(self.workspace)
        self.view_stack.addWidget(self.pdf_view)
        self.view_stack.addWidget(self.revision_view)
        self.view_stack.addWidget(self.settings_view)
        self._stacked_views = (self.workspace, self.pdf_view, self.revision_view, self.settings_view)

        self.machines = MachinesPanel(self)
        self.machines.selected.connect(self.open_machine)

        self.split = HairlineSplitter(
            Qt.Orientation.Horizontal,
            left_bg=BG_SIDEBAR,
            right_bg=BG_CANVAS,
            top_right_bg=BG_SURFACE,
            topbar_height=THEME.topbar_height,
        )
        self.split.setObjectName("mainSplit")
        self.split.setChildrenCollapsible(False)
        self.sidebar = SidebarViewport(self.machines)
        self.split.addWidget(self.sidebar)
        self.split.addWidget(self.view_stack)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([THEME.sidebar_default_width, 1220])
        self.designer = None
        self.pages = ViewStack()
        self.pages.addWidget(self.split)
        rl.addWidget(self.pages)
        self.setCentralWidget(root)

        self._saved_sidebar_width = THEME.sidebar_default_width
        self._sidebar_collapsed = False
        self._slide = QVariantAnimation(self)
        self._slide.setDuration(THEME.sidebar_transition_ms)
        self._slide.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._slide.setStartValue(0.0)
        self._slide.setEndValue(1.0)
        self._slide.valueChanged.connect(self._slide_frame)
        self._slide.finished.connect(self._finish_sidebar_slide)
        toggle_action = QAction(self)
        toggle_action.setShortcut(QKeySequence("Ctrl+\\"))
        toggle_action.triggered.connect(self.toggle_sidebar)
        self.addAction(toggle_action)

        esc_action = QAction(self)
        esc_action.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        esc_action.triggered.connect(self._handle_window_escape)
        self.addAction(esc_action)

        # Remember panel widths
        for key, sp in (("split_main", self.split), ("split_body", self.workspace.body)):
            state = self.settings.value(key)
            if state is not None:
                sp.restoreState(state)
            sp.splitterMoved.connect(lambda *_, k=key, sp=sp: self.settings.setValue(k, sp.saveState()))

        self._open_initial()
        self.workspace.setFocus()
        self._word_files: dict[Path, tuple[int, int, int]] = {}
        self._word_timer = QTimer(self, interval=2000, timeout=self._capture_word_versions)
        self._capture_word_versions()
        self._word_timer.start()
        self.updates = UpdateManager(self)
        self.updates.available.connect(self.update_banner.show_release)
        if updater.is_frozen():
            self.updates.start()

    def open_designer(self, session):
        from .panel_designer import PanelDesigner
        self.designer = PanelDesigner(self, session)
        self.designer.leave.connect(self.close_designer)
        self.pages.addWidget(self.designer)
        self.pages.setCurrentWidget(self.designer)

    def close_designer(self, export):
        self.pages.setCurrentWidget(self.split)
        self.pages.removeWidget(self.designer)
        self.designer.deleteLater()
        self.designer = None
        if export:
            self.workspace.build_panel()

    def _handle_window_escape(self) -> None:
        if self.designer:
            designer = self.designer

            def escaped(handled):
                if not handled and self.designer is designer:
                    designer.back()

            designer.web.page().runJavaScript("window.designer?.escape()", escaped)
            return
        if self.machines.create_row.isVisible():
            self.machines._cancel_new_machine()
        elif self.view_stack.currentWidget() is not self.workspace:
            self.show_workspace()
        else:
            self.workspace._handle_escape()

    def show_workspace(self) -> None:
        if self.view_stack.currentWidget() is self.pdf_view:
            self.pdf_view.unload()
        self.view_stack.setCurrentWidget(self.workspace)
        self.machines.set_settings_active(False)

    def toggle_settings(self) -> None:
        if self.view_stack.currentWidget() is self.settings_view:
            self.show_workspace()
        else:
            self.open_settings()

    def open_settings(self) -> None:
        self.settings_view.load()
        self.view_stack.setCurrentWidget(self.settings_view)
        self.machines.set_settings_active(True)

    def open_pdf_view(self, path: Path) -> bool:
        if not self.pdf_view.load_pdf(path):
            return False
        self.view_stack.setCurrentWidget(self.pdf_view)
        self.machines.set_settings_active(False)
        return True

    def open_revision_view(self, module: Module, language: str, *, editing_module: bool = False) -> None:
        self._revision_editing_module = editing_module
        self.revision_view.open(module, language)
        self.view_stack.setCurrentWidget(self.revision_view)
        self.machines.set_settings_active(False)

    def _on_revision_restored(self, module_id: str, language: str) -> None:
        self.workspace.reload_library()
        if self._revision_editing_module and module_id in self.lib.modules:
            self.workspace.module_editor.open(self.lib.modules[module_id], language)

    def _sync_chrome_insets(self) -> None:
        self.machines.sync_chrome_inset()
        for view in self._stacked_views:
            view.sync_chrome_inset()

    def toggle_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        direction = (QAbstractAnimation.Direction.Forward if self._sidebar_collapsed
                     else QAbstractAnimation.Direction.Backward)
        self._slide.setDirection(direction)
        if self._slide.state() == QAbstractAnimation.State.Running:
            return  # Reverse in place, keeping the current position and easing.
        if self._sidebar_collapsed:
            self._saved_sidebar_width = max(self.sidebar.width(), THEME.sidebar_min_width)
        self.sidebar.slide_width = self._saved_sidebar_width
        self.sidebar.setMinimumWidth(0)
        if not self.isVisible() or not motion_enabled():
            self._finish_sidebar_slide()
            return
        self._slide.start()
        self._slide_frame(self._slide.currentValue())

    def _slide_frame(self, progress: float) -> None:
        handle = self.split.handleWidth()
        span = round((self._saved_sidebar_width + handle) * (1 - progress))
        self.sidebar.setVisible(span > 0)
        if span:
            self._set_sidebar_width(span - handle)
        # Keep the title clear of the traffic lights without jumping when
        # the sidebar toggle transfers from the sidebar to the workspace.
        view = self.view_stack.currentWidget()
        layout = view.header_bar.layout()
        offset = self.view_stack.x()
        inset = mac_left_inset(self) or THEME.header_padding
        button = view.sidebar_open_btn
        show_button = offset <= inset
        button.setVisible(show_button)
        remaining = inset - offset
        if not show_button:
            remaining += button.width() + layout.spacing()
        left = remaining if show_button else max(THEME.header_padding, remaining)
        layout.setContentsMargins(left, 0, THEME.space_md, 0)
        layout.activate()

    def _set_sidebar_width(self, width: int) -> None:
        available = self.split.width() - self.split.handleWidth()
        self.split.setSizes([max(1, width), max(1, available - width)])

    def _finish_sidebar_slide(self) -> None:
        self.sidebar.setVisible(not self._sidebar_collapsed)
        self.sidebar.slide_width = 0
        self.sidebar.setMinimumWidth(THEME.sidebar_min_width)
        if not self._sidebar_collapsed:
            self._set_sidebar_width(self._saved_sidebar_width)
            self.sidebar.layout_panel()
        for view in self._stacked_views:
            view.set_sidebar_collapsed(self._sidebar_collapsed)

    def _capture_word_versions(self) -> None:
        if self.workspace.thread is not None or QApplication.activeModalWidget() is not None:
            return
        changed_paths = set()
        signatures = {}
        for module in self.lib.modules.values():
            for language in module.languages():
                path = module.docx_path(language)
                try:
                    stat = path.stat()
                    signature = stat.st_ino, stat.st_size, stat.st_mtime_ns
                    if self._word_files.get(path) != signature and ModuleRevision(path).capture():
                        changed_paths.add(path)
                    signatures[path] = signature
                except Exception:
                    logging.getLogger(__name__).debug("Word-Version konnte nicht erfasst werden: %s", path, exc_info=True)
        self._word_files = signatures
        if changed_paths:
            self.workspace.reload_library()
            editor = self.workspace.module_editor
            if (self.workspace.library_stack.currentWidget() is editor and editor.revision is not None
                    and editor.revision.path in changed_paths):
                editor.refresh_external_change()

    def _open_initial(self) -> None:
        last = self.settings.value("last_machine", "")
        paths = self.lib.machines()
        target = Path(last) if last and Path(last) in paths else (paths[0] if paths else None)
        self.open_machine(Machine.load(target) if target else None)

    def open_machine(self, machine: Machine | None) -> None:
        self.show_workspace()
        self.workspace.close_import_panel()
        self.workspace.close_variables_panel()
        self.lib.reload_modules()
        self.workspace.load(machine)
        self.machines.refresh(machine.path if machine else None)

    def set_library(self, lib: Library) -> None:
        self.workspace.load(None)
        self.lib = lib
        self._word_files.clear()
        self._open_initial()

    def closeEvent(self, e):
        if self.designer and not self.designer.confirm_leave():
            e.ignore()
            return
        if self.workspace.thread is not None:
            QMessageBox.information(self, "Bitte warten", "Die Anleitung wird gerade erstellt.")
            e.ignore()
            return
        if not self.workspace.close_module_editor():
            e.ignore()
            return
        self._word_timer.stop()
        self.workspace.save_timer.stop()
        self.workspace.save()
        e.accept()
