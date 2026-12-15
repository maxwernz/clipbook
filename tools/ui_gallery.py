"""Visual gallery of all Clipbook UI components and design tokens.

Run interactively:
    uv run python tools/ui_gallery.py

Or export a PNG snapshot headlessly:
    QT_QPA_PLATFORM=offscreen uv run python tools/ui_gallery.py --screenshot /tmp/gallery.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QHBoxLayout, QLineEdit, QMainWindow, QPlainTextEdit,
    QProgressBar, QRadioButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from clipbook.gui import style
from clipbook.gui.chrome import WindowDragBar, install_window_chrome_hook, mac_left_inset
from clipbook.gui.components import (
    BaseDialog, BrandMark, DiffHighlighter, DropZone, Dropdown, EmptyState,
    HairlineDivider, SearchField, SegmentedControl, StatusPill, action_button,
    badge, card, icon_button, label, monospace_font, step_header, sub_card,
)
from clipbook.gui.icons import SLOT_STYLE
from clipbook.gui.theme import ACCENT, ERROR, OK, THEME, WARN


def _sample_dialog(parent: QWidget) -> None:
    dlg = BaseDialog(
        parent,
        title="Beispiel-Dialog",
        subtitle="Alle Dialoge erben von BaseDialog und teilen dieselbe Struktur.",
        icon_name="layers",
    )
    dlg.setMinimumWidth(520)
    c, cl = sub_card()
    cl.addWidget(label("Feldname", "fieldLabel"))
    cl.addWidget(QLineEdit("SKT H10 Beispiel"))
    dlg.body.addWidget(c)
    dlg.add_footer_button("Abbrechen", variant="secondary", slot=dlg.reject)
    dlg.add_footer_button("Speichern", variant="primary", slot=dlg.accept)
    dlg.exec()


class GalleryWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Clipbook UI-Galerie")
        self.resize(980, 820)
        install_window_chrome_hook(self)

        root = QWidget()
        root.setObjectName("page")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        topbar = WindowDragBar()
        topbar.setObjectName("workspaceHeader")
        topbar.setFixedHeight(THEME.topbar_height)
        th = QHBoxLayout(topbar)
        left = mac_left_inset(self) or 14
        th.setContentsMargins(left, 0, 12, 0)
        th.setSpacing(8)
        th.addWidget(BrandMark("Clipbook UI-Galerie"), 0, Qt.AlignmentFlag.AlignVCenter)
        th.addStretch(1)
        seg = SegmentedControl(size="sm")
        seg.set_items([("DE", "de", "Deutsch"), ("EN", "en", "English"), ("IT", "it", "Italiano")], "de")
        th.addWidget(seg, 0, Qt.AlignmentFlag.AlignVCenter)
        th.addWidget(HairlineDivider(Qt.Orientation.Vertical, length=16), 0, Qt.AlignmentFlag.AlignVCenter)
        th.addWidget(action_button("Dialog testen", variant="secondary", size="sm",
                                   slot=lambda: _sample_dialog(self)), 0, Qt.AlignmentFlag.AlignVCenter)
        th.addWidget(action_button("PDF erstellen", variant="primary", size="sm", icon_name="play"),
                     0, Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(topbar)

        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(20, 18, 20, 20)
        lay.setSpacing(14)

        # Buttons
        c_btn, l_btn = card()
        l_btn.addLayout(step_header("1", "Buttons & Varianten (einheitliche Höhen)"))
        row_md = QHBoxLayout()
        row_md.setSpacing(8)
        row_md.addWidget(action_button("Primary", variant="primary", icon_name="play"))
        row_md.addWidget(action_button("Secondary", variant="secondary", icon_name="monitor"))
        row_md.addWidget(action_button("Ghost", variant="ghost", icon_name="settings"))
        row_md.addWidget(action_button("Danger", variant="danger", icon_name="trash"))
        row_md.addWidget(action_button("Link-Aktion", variant="link"))
        row_md.addWidget(action_button("Deaktiviert", variant="primary"))
        row_md.itemAt(row_md.count() - 1).widget().setEnabled(False)
        row_md.addWidget(icon_button("sliders", "Filter"))
        row_md.addWidget(icon_button("plus", "Neu", color=ACCENT))
        row_md.addStretch()
        l_btn.addLayout(row_md)

        row_sm = QHBoxLayout()
        row_sm.setSpacing(8)
        for sz in ("sm", "md", "lg"):
            row_sm.addWidget(action_button(f"Size {sz}", variant="secondary", size=sz))
        row_sm.addStretch()
        l_btn.addLayout(row_sm)
        lay.addWidget(c_btn)

        # Inputs, Pills & Badges
        c_inp, l_inp = card()
        l_inp.addLayout(step_header("2", "Eingaben, Status-Pills & Baugruppen-Badges"))
        r_inp = QHBoxLayout()
        r_inp.setSpacing(10)
        r_inp.addWidget(SearchField("Suche …"), 1)
        dd = Dropdown()
        dd.addItems(["Automatisch (empfohlen)", "Microsoft Word", "LibreOffice"])
        r_inp.addWidget(dd)
        sp = QSpinBox()
        sp.setRange(1, 99)
        sp.setValue(4)
        r_inp.addWidget(sp)
        r_inp.addWidget(QCheckBox("Automatisch prüfen"))
        r_inp.addWidget(QRadioButton("Option A"))
        l_inp.addLayout(r_inp)

        r_pills = QHBoxLayout()
        r_pills.setSpacing(8)
        for text, tone in (("SKT H10", "neutral"), ("v0.3.0", "accent"), ("Bereit", "ok"),
                           ("Entwurf", "warn"), ("Fehler", "error")):
            r_pills.addWidget(StatusPill(text, tone=tone))
        r_pills.addSpacing(12)
        for slot_id, (ic_name, color) in SLOT_STYLE.items():
            b = badge(ic_name, color, box=28, size=15, radius=7)
            b.setToolTip(slot_id)
            r_pills.addWidget(b)
        r_pills.addStretch()
        l_inp.addLayout(r_pills)

        bar = QProgressBar()
        bar.setValue(64)
        bar.setTextVisible(False)
        l_inp.addWidget(bar)
        lay.addWidget(c_inp)

        # DropZone, Diff & Empty State
        bottom = QHBoxLayout()
        bottom.setSpacing(14)

        c_drop, l_drop = card()
        l_drop.addLayout(step_header("3", "DropZone & Diff-Ansicht"))
        l_drop.addWidget(DropZone())
        diff = QPlainTextEdit()
        diff.setObjectName("codeView")
        diff.setReadOnly(True)
        diff.setFont(monospace_font())
        DiffHighlighter(diff.document())
        diff.setPlainText(
            "--- Version 1\n+++ Version 2\n@@ -1,3 +1,3 @@\n"
            " 1. Sicherheitshinweise\n-Alte Druckangabe: 5 bar\n+Neue Druckangabe: 6 bar\n"
        )
        diff.setFixedHeight(130)
        l_drop.addWidget(diff)
        bottom.addWidget(c_drop, 3)

        c_empty, l_empty = card()
        l_empty.addLayout(step_header("4", "Empty State"))
        l_empty.addWidget(EmptyState("machine", "Keine Einträge", "Mit + einen neuen Eintrag anlegen.",
                                     "Neu anlegen", lambda: None))
        bottom.addWidget(c_empty, 2)
        lay.addLayout(bottom)
        lay.addStretch()

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(host)
        outer.addWidget(sc, 1)
        self.setCentralWidget(root)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshot", type=Path, default=None)
    args = parser.parse_args()

    app = QApplication(sys.argv)
    style.apply(app)
    win = GalleryWindow()
    win.show()
    if args.screenshot:
        def snap():
            app.processEvents()
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            win.grab().save(str(args.screenshot))
            app.quit()
        QTimer.singleShot(150, snap)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
