"""Guardrail tests ensuring GUI styling stays consistent across future changes."""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

GUI_DIR = Path(__file__).resolve().parents[1] / "src" / "clipbook" / "gui"
HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


def _gui_py_files() -> list[Path]:
    return sorted(p for p in GUI_DIR.glob("*.py") if p.name != "__init__.py")


def test_no_hardcoded_hex_colors_outside_theme():
    """All hex color literals must live in theme.py so palette updates stay centralized."""
    offenders: list[str] = []
    for path in _gui_py_files():
        if path.name == "theme.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                # Ignore Qt objectName selectors (like '#panel') by requiring a 3- or 6-digit hex color
                if HEX_COLOR_RE.search(node.value):
                    offenders.append(f"{path.name}:{node.lineno}: {node.value!r}")
    assert not offenders, "Hardcoded hex colors found outside theme.py:\n" + "\n".join(offenders)


def test_no_inline_stylesheets_outside_style():
    """Widgets must use dynamic properties + style.py rather than ad-hoc setStyleSheet()."""
    offenders: list[str] = []
    for path in _gui_py_files():
        if path.name == "style.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "setStyleSheet":
                    offenders.append(f"{path.name}:{node.lineno}")
    assert not offenders, "Inline setStyleSheet() calls found outside style.py:\n" + "\n".join(offenders)


def test_all_dialogs_inherit_base_dialog():
    """Every QDialog subclass in src/clipbook/gui/ should inherit BaseDialog for uniform chrome."""
    offenders: list[str] = []
    for path in _gui_py_files():
        if path.name == "components.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                base_names = [
                    b.id if isinstance(b, ast.Name) else (b.attr if isinstance(b, ast.Attribute) else "")
                    for b in node.bases
                ]
                if "QDialog" in base_names:
                    offenders.append(f"{path.name}:{node.lineno}: class {node.name}(QDialog)")
    assert not offenders, "Dialogs should inherit from BaseDialog instead of QDialog:\n" + "\n".join(offenders)


def test_theme_and_qss_build_cleanly():
    from clipbook.gui import style
    assert "{ICONS}" in style.QSS
    assert "font-weight: 650" not in style.QSS


def test_offscreen_smoke_main_window_and_dialogs(tmp_path):
    """Instantiate MainWindow and core dialogs offscreen against a synthetic library."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["CLIPBOOK_SETTINGS"] = "ClipbookStyleTest"

    from PySide6.QtCore import Qt
    from PySide6.QtTest import QSignalSpy, QTest
    from PySide6.QtWidgets import QApplication, QLabel
    from docx import Document

    from clipbook.gui import style
    from clipbook.gui.import_dialog import ImportDialog
    from clipbook.gui.main_window import LibraryTile, MainWindow, SettingsDialog, VariablesDialog
    from clipbook.gui.module_dialog import ModuleDialog
    from clipbook.gui.revision_dialog import RevisionDialog
    from clipbook.library import Library, Machine

    app = QApplication.instance() or QApplication([])
    style.apply(app)

    # Create minimal synthetic library
    (tmp_path / "modules" / "allgemeines").mkdir(parents=True)
    (tmp_path / "machines").mkdir(parents=True)
    (tmp_path / "templates").mkdir(parents=True)
    (tmp_path / "library.yaml").write_text(
        "default_language: de\n"
        "languages: [de, en]\n"
        "machine_types: [SKT H10, SKT H8]\n"
        "slots:\n"
        "  - id: general\n"
        "    label: {de: Allgemeines}\n"
        "    required: true\n"
        "    max: 1\n"
        "variables:\n"
        "  - key: Maschinentyp\n"
        "    label: Maschinentyp\n"
        "    default: {de: SKT H10}\n",
        encoding="utf-8",
    )
    (tmp_path / "modules" / "allgemeines" / "module.yaml").write_text(
        "id: allgemeines\n"
        "slot: general\n"
        "kind: chapters\n"
        "title: {de: Allgemeines, en: General}\n",
        encoding="utf-8",
    )
    doc = Document()
    doc.add_heading("Sicherheit", level=1)
    doc.add_paragraph("Grundlegende Hinweise.")
    doc.save(tmp_path / "modules" / "allgemeines" / "de.docx")

    m = Machine(name="SKT H10 Demo", language="de", modules=["allgemeines"],
                variables={"Maschinentyp": "SKT H10", "Kunde": "Muster GmbH"})
    m.save(tmp_path / "machines" / "demo.yaml")

    lib = Library(tmp_path)
    win = MainWindow(lib)
    win.show()
    app.processEvents()

    title = win.machines.header_bar.findChild(QLabel, "brandTitle")
    assert title.text() == "Clipbook"
    assert all(item.pixmap().isNull() for item in win.machines.header_bar.findChildren(QLabel))

    # The first hover reveals the action. Its glyph survives the popup taking focus.
    tile = win.workspace.library.findChild(LibraryTile)
    more = tile._more
    QTest.mouseMove(win.machines)
    idle = more.grab().toImage()
    QTest.mouseMove(tile)
    app.processEvents()
    assert more.grab().toImage() != idle
    menu = more.menu()
    menu.popup(more.mapToGlobal(more.rect().bottomLeft()))
    app.processEvents()
    QTest.mouseMove(menu)
    assert menu.isVisible() and not more.icon().isNull()
    menu.hide()
    win.activateWindow()
    QTest.mouseMove(win.machines)
    app.processEvents()
    assert more.grab().toImage() == idle

    # Sidebar toggle works cleanly
    assert win.machines.isVisible()
    assert not win.workspace.sidebar_open_btn.isVisible()
    initial_width = win.machines.width()
    win.toggle_sidebar()
    if win.machines.isVisible():
        assert QSignalSpy(win._slide.finished).wait(1000)
    assert not win.machines.isVisible()
    assert win.workspace.sidebar_open_btn.isVisible()
    win.toggle_sidebar()
    if win.sidebar.slide_width:
        assert QSignalSpy(win._slide.finished).wait(1000)
    assert win.machines.isVisible() and win.sidebar.width() == initial_width
    assert not win.workspace.sidebar_open_btn.isVisible()

    # Top bar & panel header control heights stay aligned to the pixel
    assert win.workspace.lang_control.height() == win.workspace.panel_btn.height() == win.workspace.build_btn.height()
    assert win.workspace.library.search.height() == win.workspace.library.add_btn.height()
    assert win.machines.search.height() == win.machines.filter_button.height()

    # Changing Maschinentyp updates the top-bar status pill immediately
    assert win.workspace.type_pill.text() == "SKT H10"
    win.workspace.manual.var_edits["Maschinentyp"].setText("SKT H8")
    win.workspace.vars_changed()
    assert win.workspace.type_pill.text() == "SKT H8"

    # In-app stacked views open cleanly without spawning separate windows
    win.open_settings()
    app.processEvents()
    assert win.view_stack.currentWidget() is win.settings_view
    assert win.machines.settings_btn.property("active") is True
    win.show_workspace()
    assert win.view_stack.currentWidget() is win.workspace
    assert win.machines.settings_btn.property("active") is False

    win.workspace.open_import_panel()
    app.processEvents()
    assert win.workspace.library_stack.currentWidget() is win.workspace.import_panel
    win.machines.new_machine()
    app.processEvents()
    QTest.keyClick(win.machines.create_edit, Qt.Key.Key_Escape)
    assert not win.machines.create_row.isVisible()
    assert win.workspace.library_stack.currentWidget() is win.workspace.import_panel
    QTest.keyClick(win, Qt.Key.Key_Escape)
    assert win.workspace.library_stack.currentWidget() is win.workspace.library

    win.workspace.edit_all_vars()
    app.processEvents()
    assert win.workspace.manual_stack.currentWidget() is win.workspace.variables_panel
    win.workspace.close_variables_panel()
    assert win.workspace.manual_stack.currentWidget() is win.workspace.manual

    win.open_revision_view(lib.modules["allgemeines"], "de")
    app.processEvents()
    assert win.view_stack.currentWidget() is win.revision_view
    win.show_workspace()

    # Inline new-machine row works without QInputDialog
    win.machines.new_machine()
    assert win.machines.create_row.isVisible()
    win.machines.create_edit.setText("SKT H8 Inline")
    win.machines._commit_new_machine()
    app.processEvents()
    assert not win.machines.create_row.isVisible()
    assert win.workspace.machine.name == "SKT H8 Inline"

    # Instantiate each unified BaseDialog
    for dlg in (
        SettingsDialog(win),
        VariablesDialog(win.workspace),
        ImportDialog(lib, win),
        ModuleDialog(lib, lib.modules["allgemeines"], win),
        RevisionDialog(lib.modules["allgemeines"], "de", win),
    ):
        dlg.show()
        app.processEvents()
        dlg.close()

    win.close()
