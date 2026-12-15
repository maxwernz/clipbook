"""Update user interface: background check, banner, download & install dialog."""

from __future__ import annotations

import logging
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QTextBrowser,
)

from .. import __version__, updater
from ..changelog import installed_releases
from .components import BaseDialog, label
from .icons import pixmap
from .theme import ERROR, MUTED, TEXT_ON_ACCENT, THEME

log = logging.getLogger("clipbook.update")
CHECK_INTERVAL_MS = 6 * 60 * 60 * 1000      # every 6 hours while the app is open


class _CheckWorker(QObject):
    done = Signal(object)          # CheckResult

    def __init__(self, feeds):
        super().__init__()
        self.feeds = feeds

    def run(self):
        try:
            self.done.emit(updater.check(self.feeds))
        except Exception as e:   # pragma: no cover - never crash because of an update check
            log.exception("Update-Prüfung fehlgeschlagen")
            self.done.emit(updater.CheckResult(None, None, None, [str(e)]))


class UpdateManager(QObject):
    """Owns the checks. Emits `available` when a newer version for this computer exists."""
    available = Signal(object)        # Release
    checked = Signal(object)          # CheckResult (every check)

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self._thread: QThread | None = None
        self.last = None
        self.timer = QTimer(self, interval=CHECK_INTERVAL_MS, timeout=lambda: self.check(silent=True))

    def feeds(self) -> list[str]:
        return updater.feed_candidates(self.win.settings.value("update_feed", "") or "", self.win.lib)

    def start(self) -> None:
        QTimer.singleShot(800, self.show_whats_new_if_needed)
        if str(self.win.settings.value("auto_update_check", "true")) == "true":
            QTimer.singleShot(2500, lambda: self.check(silent=True))
            self.timer.start()

    def show_whats_new_if_needed(self) -> None:
        previous = str(self.win.settings.value("release_notes_seen", "") or "")
        if updater.is_newer(__version__, previous):
            self.show_whats_new(previous=previous)

    def show_whats_new(self, *, previous: str = "") -> None:
        if getattr(self, "_notes_dialog", None) is not None:
            self._notes_dialog.raise_()
            self._notes_dialog.activateWindow()
            return
        try:
            entries = installed_releases(previous)
        except OSError:
            log.exception("Änderungsprotokoll konnte nicht geladen werden")
            return
        if not entries:
            return
        dialog = WhatsNewDialog(self.win, entries)
        self._notes_dialog = dialog
        dialog.finished.connect(self._notes_closed)
        dialog.open()

    def _notes_closed(self, _result: int) -> None:
        previous = str(self.win.settings.value("release_notes_seen", "") or "")
        if updater.is_newer(__version__, previous):
            self.win.settings.setValue("release_notes_seen", __version__)
            self.win.settings.sync()
        self._notes_dialog.deleteLater()
        self._notes_dialog = None

    def check(self, silent: bool = True) -> None:
        if self._thread is not None:
            return
        self._thread = QThread()
        self._worker = _CheckWorker(self.feeds())
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.done.connect(self._done)
        self._thread.start()

    def _done(self, res) -> None:
        self._thread.quit()
        self._thread.wait()
        self._thread = None
        self.last = res
        self.checked.emit(res)
        skipped = self.win.settings.value("skipped_version", "")
        if res.release and res.release.version != skipped:
            self.available.emit(res.release)


class WhatsNewDialog(BaseDialog):
    """Bundled release notes, available offline after installation."""

    def __init__(self, win, entries):
        super().__init__(
            win, title="Was ist neu?", subtitle=f"Neu in Clipbook {__version__}",
            window_title="Was ist neu in Clipbook?", icon_name="upload",
        )
        self.resize(THEME.release_notes_width, THEME.release_notes_height)
        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(True)
        self.notes.setMarkdown("\n\n".join(entry.markdown() for entry in entries))
        self.body.addWidget(self.notes, 1)
        self.add_footer_button("Los geht’s", variant="primary", slot=self.accept)


class UpdateBanner(QFrame):
    """Slim bar beneath the top bar: 'Version x is available'."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.release = None
        self.setObjectName("updateBanner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 7, 10, 7)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(pixmap("upload", TEXT_ON_ACCENT, 16))
        lay.addWidget(ic)
        self.text = QLabel()
        self.text.setObjectName("bannerText")
        lay.addWidget(self.text, 1)
        self.notes_btn = QPushButton("Was ist neu?")
        self.notes_btn.setObjectName("bannerLink")
        self.notes_btn.clicked.connect(self.show_dialog)
        self.install_btn = QPushButton("Jetzt aktualisieren")
        self.install_btn.setObjectName("bannerPrimary")
        self.install_btn.clicked.connect(self.show_dialog)
        later = QPushButton("Später")
        later.setObjectName("bannerLink")
        later.clicked.connect(self.hide)
        skip = QPushButton("Diese Version überspringen")
        skip.setObjectName("bannerLink")
        skip.clicked.connect(self.skip)
        for b in (self.notes_btn, self.install_btn, later, skip):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            lay.addWidget(b)
        self.hide()

    def show_release(self, rel) -> None:
        self.release = rel
        self.text.setText(f"<b>Version {rel.version}</b> ist verfügbar (installiert: {__version__}).")
        self.show()

    def skip(self) -> None:
        if self.release:
            self.win.settings.setValue("skipped_version", self.release.version)
        self.hide()

    def show_dialog(self) -> None:
        if self.release:
            UpdateDialog(self.win, self.release).exec()


class _DownloadWorker(QObject):
    progress = Signal(int, int)
    done = Signal(object)          # Path
    failed = Signal(str)

    def __init__(self, rel):
        super().__init__()
        self.rel = rel
        self.cancel = threading.Event()

    def run(self):
        try:
            target = Path(tempfile.mkdtemp(prefix="clipbook-update-dl-"))
            path = updater.download(self.rel, target, progress=lambda d, t: self.progress.emit(d, t),
                                    cancelled=self.cancel.is_set)
            self.done.emit(path)
        except updater.UpdateError as e:
            self.failed.emit(str(e))
        except Exception as e:  # pragma: no cover
            log.exception("Download fehlgeschlagen")
            self.failed.emit(f"Download fehlgeschlagen: {e}")


class UpdateDialog(BaseDialog):
    def __init__(self, win, rel):
        sub = f"Installiert ist {__version__}" + (f" · erschienen am {rel.released}" if rel.released else "")
        super().__init__(
            win,
            title=f"Version {rel.version}",
            subtitle=sub,
            window_title="Update",
            icon_name="upload",
        )
        self.win = win
        self.rel = rel
        self.thread: QThread | None = None
        self.setMinimumWidth(560)

        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(rel.notes or "_Keine Beschreibung vorhanden._")
        notes.setMinimumHeight(160)
        self.body.addWidget(notes, 1)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.body.addWidget(self.progress)

        self.status = label("", "hint", wrap=True)
        self.body.addWidget(self.status)

        ok, reason = updater.can_self_update()
        if not ok:
            self.status.setText(f"<span style='color:{ERROR}'>{reason}</span>")

        self.cancel_btn = self.add_footer_button("Später", variant="secondary", slot=self._cancel)
        self.go_btn = self.add_footer_button(
            "Herunterladen und installieren", variant="primary",
            icon_name="upload", slot=self._start, enabled=ok,
        )

    def _start(self) -> None:
        ws = self.win.workspace
        if ws.thread is not None:
            QMessageBox.information(self, "Bitte warten", "Es wird gerade eine Anleitung erstellt. "
                                    "Bitte danach aktualisieren.")
            return
        self.go_btn.setEnabled(False)
        self.cancel_btn.setText("Abbrechen")
        self.progress.show()
        self.progress.setRange(0, 0)
        self.status.setText("Update wird geladen …")
        self.thread = QThread()
        self.worker = _DownloadWorker(self.rel)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._progress)
        self.worker.done.connect(self._downloaded)
        self.worker.failed.connect(self._failed)
        self.thread.start()

    def _progress(self, done: int, total: int) -> None:
        if total > 0:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(done * 1000 / total))
            self.status.setText(f"Update wird geladen … {done / 1e6:.1f} von {total / 1e6:.1f} MB")

    def _stop_thread(self) -> None:
        if self.thread:
            self.thread.quit()
            self.thread.wait()
            self.thread = None

    def _downloaded(self, path) -> None:
        self._stop_thread()
        self.progress.setRange(0, 1000)
        self.progress.setValue(1000)
        self.status.setText("Geprüft ✓ – Installation wird gestartet. Die App startet gleich neu.")
        QApplication.processEvents()
        try:
            self.win.workspace.save_timer.stop()
            self.win.workspace.save()
            updater.install(path)
        except updater.UpdateError as e:
            self._failed(str(e))
            return
        except Exception as e:  # pragma: no cover
            log.exception("Installation fehlgeschlagen")
            self._failed(f"Installation fehlgeschlagen: {e}")
            return
        log.info("Beende App für das Update auf %s", self.rel.version)
        QTimer.singleShot(600, QApplication.quit)

    def _failed(self, msg: str) -> None:
        self._stop_thread()
        self.progress.hide()
        self.go_btn.setEnabled(True)
        self.go_btn.setText("Erneut versuchen")
        self.cancel_btn.setText("Schließen")
        self.status.setText(f"<span style='color:{ERROR}'>{msg}</span>")
        log.warning("Update fehlgeschlagen: %s", msg)

    def _cancel(self) -> None:
        if self.thread is not None:
            self.worker.cancel.set()
            self._stop_thread()
        self.reject()


def describe(res) -> str:
    """One line for the settings dialog."""
    if res is None:
        return ""
    if res.release:
        return f"Version {res.release.version} ist verfügbar."
    if res.latest:
        return f"<span style='color:{MUTED}'>Aktuell – neueste Version ist {res.latest}.</span>"
    return f"<span style='color:{ERROR}'>Keine Update-Quelle erreichbar.</span>"
