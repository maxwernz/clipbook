# Clipbook UI-Styleguide

Verbindliche Leitlinien für alle GUI-Änderungen in `src/clipbook/gui/`, damit neue Ansichten und Dialoge dauerhaft konsistent bleiben.

## 1. Architektur & Verantwortlichkeiten

| Datei | Zweck |
|---|---|
| `src/clipbook/gui/theme.py` | **Einzige Quelle** für alle Farben, Abstände, Radien, Schriftgrößen, Höhen und Baugruppenfarben (`THEME`). |
| `src/clipbook/gui/style.py` | Zentrales QSS-Stylesheet (aus `THEME` generiert), Font-Laden (Manrope) und `QPalette`. |
| `src/clipbook/gui/components.py` | Wiederverwendbare UI-Bausteine (`BaseDialog`, `action_button`, `icon_button`, `SearchField`, `SegmentedControl`, `StatusPill`, `EmptyState`, `DropZone`, `Dropdown`, `PopupMenu`, `HairlineDivider`, `HairlineSplitter`, `card`, `sub_card`, `step_header`). |
| `src/clipbook/gui/chrome.py` | Plattform-Fensterleiste (macOS Full-Size Transparent Titlebar, Windows 11 DWM Caption-Farbe) und `WindowDragBar`. |
| `src/clipbook/gui/icons.py` | 24×24-SVG-Line-Icons, Farben ausschließlich über `theme.py`. |

## 2. Verbindliche Regeln (werden in `tests/test_style_consistency.py` geprüft)

1. **Keine rohen Hex-Farben** (`#rrggbb`) in `src/clipbook/gui/*.py` außerhalb von `theme.py`. Immer Tokens importieren (`ACCENT`, `MUTED`, `BORDER`, `THEME`, …).
2. **Kein Inline-`setStyleSheet(...)`** in Views oder Dialogen. Styling gehört zentral in `style.py` und wird bei Zustandsänderungen über Qt Dynamic Properties + `repolish(widget)` gesteuert (z. B. `selected`, `used`, `dragActive`, `dropTarget`, `tone`, `variant`, `size`).
3. **Alle neuen Dialoge erben von `BaseDialog`** (`components.py`). Dadurch stimmen Außenabstände (`24px`), Kopfzeile (Icon-Badge + Titel + Untertitel + optionales rechtes Control) und Footer-Buttons automatisch.
4. **Standardisierte Buttons statt roher `QPushButton`:**
   - `action_button(text, variant=..., size=..., icon_name=..., slot=...)`
   - Varianten: `"primary"` (Hauptaktion, max. 1 pro Ansicht/Footer), `"secondary"` (Standard), `"ghost"` (sekundär/flach), `"danger"` (destruktiv), `"link"`.
   - Größen: `"sm"` (28 px, kompakte Panel-Header/Footer), `"md"` (32 px, Top-Bar & Dialog-Footer), `"lg"` (36 px).
   - Alle Buttons im selben Footer oder derselben Leiste nutzen dieselbe `size` → identische Höhe.
   - Reine Icon-Aktionen nutzen `icon_button(...)` (immer mit `tip`, der auch als `accessibleName` gesetzt wird).

## 3. Fenster-Chrome, Top-Bar & Seitenleiste

- **Top-Bar-Höhe:** einheitlich `THEME.topbar_height` (`40px`), links (`#sidebarHeader`, `BG_SIDEBAR`) und rechts (`#workspaceHeader`, `BG_SURFACE`) exakt auf derselben Höhe mit `1px` Bottom-Border (`BORDER`). Alle Controls in der Top-Bar nutzen `size="sm"` (`28px`).
- **Trennlinie:** Zwischen Sidebar und Workspace läuft ein `HairlineSplitter` (visuell `1px`, leicht greifbar) von oben bis unten durch.
- **macOS Traffic Lights:** Über `WA_ContentsMarginsRespectsSafeArea = False` + `UnifiedCompact` `NSToolbar` sitzen die Traffic-Lights vertikal zentriert in der `40px`-Top-Bar. Der linke Bereich hält `mac_left_inset(win)` (`76px`, im Vollbild `0`) frei; beim Einklappen der Sidebar übernimmt `#workspaceHeader` diesen Abstand automatisch.
- **Fenster-Drag:** Top-Bar-Container sind `WindowDragBar`; der mittlere Bereich zwischen Titel/Pill (`InlineTitleEdit`) und rechten Aktionen bleibt per `addStretch(1)` als freie Drag-Fläche offen.
- **Banner (z. B. Updates):** Nie über den `40px`-Top-Bars platzieren (kollidiert auf macOS mit Traffic Lights), sondern direkt unter `#workspaceHeader`.

## 4. In-App-Navigation vs. Modale Dialoge

- Für Ansichtswechsel `ViewStack` verwenden. Die ausgehende Ansicht blendet kurz aus, die neue Ansicht nimmt sofort Eingaben an. Bei aktivierter Systemoption „Bewegung reduzieren“ wechseln Ansichten und Seitenleiste ohne Animation.
- Bausteinaktionen wie das Drei-Punkte-Menü und „Entfernen“ bei Hover und Tastaturfokus einblenden. Den Platz dafür reservieren, damit die Beschriftung beim Einblenden stehen bleibt. Status und Gliederung bleiben sichtbar.
- **In-App-Views bevorzugen** statt neuer Fenster:
  - Vollflächige Workspace-Views (`MainWindow.view_stack` mit eigener `40px`-Top-Bar + `← Zurück`): **Einstellungen** (`SettingsView`), **PDF-Vorschau** (`PdfPreviewView`), **Versionsverlauf & Diff** (`RevisionPanel`).
  - Panel-interne Views: **Baustein-Editor** (`ModuleEditor`) & **Word-Import** (`ImportPanel`) in `Workspace.library_stack`; **Alle Maschinendaten** (`VariablesPanel`) in `Workspace.manual_stack`.
  - **Inline-Erstellung** statt `QInputDialog` (z. B. `#inlineCreateRow` für neue Maschine oder eigenes Feld).
- **Modale Dialoge (`BaseDialog`)** nur für kurze, unterbrechende oder globale Vorgänge (z. B. `UpdateDialog`, destruktive Rückfragen).
- **Popup-Menüs & Dropdowns:** Immer `PopupMenu` (mit `add_section()` / `add_item()`, 15 px Retina-Icons, nativer OS-Schatten ohne `QGraphicsDropShadowEffect`) und `Dropdown` nutzen.

## 5. Visuelle Prüfung

Mit der Komponenten-Galerie lassen sich alle Controls auf einen Blick prüfen:

```bash
uv run python tools/ui_gallery.py
```

Und die automatischen Stil-Guardrails + GUI-Tests laufen über:

```bash
uv run pytest tests/test_style_consistency.py
```
