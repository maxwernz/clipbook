"""Release notes remain consistent across offline UI and published artifacts."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from clipbook import __version__, changelog

ROOT = Path(__file__).resolve().parents[1]
HISTORY = """# Änderungen
## Unveröffentlicht
- Noch nicht fertig
## 0.30.0 – später
- Zukünftig
## [0.3.0] – heute
- **Neu** und <script>alert('x')</script>
  mit einer Fortsetzung
### Behoben
- Zweiter Eintrag
## 0.2.0 – gestern
- Vorheriges Update
## 0.1.0 – früher
- Erster Stand
"""


def test_version_sections_and_skipped_updates(monkeypatch):
    monkeypatch.setattr(changelog, "read_changelog", lambda: HISTORY)
    assert changelog.notes_for("0.3.0").startswith("- **Neu**")
    assert changelog.notes_for("0.3") == ""
    assert [r.version for r in changelog.installed_releases("0.1.0", "0.3.0")] == ["0.3.0", "0.2.0"]
    assert changelog.installed_releases("0.3.0", "0.2.0") == []


def test_export_excludes_unreleased_and_future_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(changelog, "read_changelog", lambda: HISTORY)
    changelog.export_changelog(tmp_path, "0.3.0")
    html = (tmp_path / "changelog.html").read_text(encoding="utf-8")
    markdown = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "<strong>Neu</strong>" in html
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "mit einer Fortsetzung" in html and "<h3>Behoben</h3>" in html
    assert "**Neu**" in markdown
    for text in (html, markdown):
        assert "Noch nicht fertig" not in text and "Zukünftig" not in text
        assert "Vorheriges Update" in text


def test_bundled_history_is_used_without_checkout(tmp_path, monkeypatch):
    module = tmp_path / "clipbook" / "changelog.py"
    module.parent.mkdir()
    module.with_name("CHANGELOG.md").write_text(HISTORY, encoding="utf-8")
    monkeypatch.setattr(changelog, "__file__", str(module))
    assert changelog.read_changelog() == HISTORY


def test_publish_writes_release_notes_and_web_page(tmp_path):
    import hashlib

    package = tmp_path / "build"
    package.mkdir()
    payload = b"test installer"
    (package / "test.zip").write_bytes(payload)
    asset = {"version": __version__, "platform": "macos-arm64", "file": "test.zip",
             "sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload)}
    metadata = package / "asset-macos-arm64.json"
    metadata.write_text(json.dumps(asset), encoding="utf-8")
    feed = tmp_path / "feed"
    command = [sys.executable, str(ROOT / "tools/publish_update.py"), str(package), "--to", str(feed)]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((feed / "latest.json").read_text(encoding="utf-8"))
    assert manifest["notes"] == changelog.notes_for(__version__)
    assert (feed / "changelog.html").exists() and (feed / "CHANGELOG.md").exists()

    asset["version"] = "99.0.0"
    metadata.write_text(json.dumps(asset), encoding="utf-8")
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode != 0 and "Release-Notizen" in result.stderr
    assert json.loads((feed / "latest.json").read_text(encoding="utf-8")) == manifest


@pytest.fixture
def notes_manager(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QWidget
    from clipbook.gui.update_ui import UpdateManager

    app = QApplication.instance() or QApplication([])
    win = QWidget()
    win.settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(changelog, "read_changelog", lambda: HISTORY)
    manager = UpdateManager(win)
    yield manager, win.settings
    if getattr(manager, "_notes_dialog", None) is not None:
        manager._notes_dialog.close()
    win.close()
    app.processEvents()


def test_whats_new_once_and_manual_reopen(notes_manager):
    from PySide6.QtTest import QTest

    manager, settings = notes_manager
    # First launch works offline even when automatic checks are disabled.
    settings.setValue("auto_update_check", "false")
    manager.start()
    QTest.qWait(950)
    dialog = manager._notes_dialog
    assert "Neu" in dialog.notes.toPlainText()
    assert "Zukünftig" not in dialog.notes.toPlainText()
    assert not settings.value("release_notes_seen")
    manager.show_whats_new_if_needed()
    assert manager._notes_dialog is dialog
    dialog.accept()
    assert settings.value("release_notes_seen") == __version__
    manager.show_whats_new_if_needed()
    assert manager._notes_dialog is None
    manager.show_whats_new()
    assert manager._notes_dialog is not None


def test_upgrade_shows_skipped_versions_and_downgrade_stays_quiet(notes_manager):
    manager, settings = notes_manager
    settings.setValue("release_notes_seen", "0.1.0")
    manager.show_whats_new_if_needed()
    text = manager._notes_dialog.notes.toPlainText()
    assert "Vorheriges Update" in text and "Erster Stand" not in text
    manager._notes_dialog.reject()
    settings.setValue("release_notes_seen", "9.0.0")
    manager.show_whats_new_if_needed()
    assert manager._notes_dialog is None
    manager.show_whats_new()
    manager._notes_dialog.accept()
    assert settings.value("release_notes_seen") == "9.0.0"
