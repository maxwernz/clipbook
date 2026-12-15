# Clipbook – Entwickler- & Agent-Hinweise

## GUI-Konsistenz

Bei allen Änderungen unter `src/clipbook/gui/` sind die Regeln in `docs/UI-Styleguide.md` verbindlich:

- Farben, Abstände, Radien und Höhen ausschließlich aus `src/clipbook/gui/theme.py` beziehen (keine rohen `#hex`-Literale in anderen GUI-Modulen).
- Keine Inline-`setStyleSheet(...)`-Aufrufe in Widgets/Dialogen; Zustände über Dynamic Properties + `repolish()` in `style.py` stylen.
- Wiederverwendbare Primitives aus `src/clipbook/gui/components.py` nutzen (`BaseDialog`, `action_button`, `icon_button`, `SearchField`, `SegmentedControl`, `StatusPill`, `EmptyState`, `DropZone`, `Dropdown`, `PopupMenu`, `HairlineDivider`, `card`, `sub_card`).
- Nach GUI-Änderungen immer `uv run pytest tests/test_style_consistency.py` ausführen.

## Release-Notizen

- Nutzerrelevante neue Funktionen, Verbesserungen und Fehlerbehebungen in `CHANGELOG.md` unter `## Unveröffentlicht` ergänzen.
- Vor einem Release die Einträge in einen Abschnitt `## <Version> – <Datum>` übernehmen. Die Version muss mit `src/clipbook/__init__.py` und `pyproject.toml` übereinstimmen.
- `CHANGELOG.md` ist die gemeinsame Quelle für GitHub-Releases, das Offline-Fenster „Was ist neu?“ und die automatisch erzeugten Dateien `changelog.html` und `CHANGELOG.md` im Release-Ordner. Generierte Dateien nicht manuell pflegen.
