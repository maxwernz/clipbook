"""Track Word document snapshots, including saves made outside Clipbook."""

import re
from dataclasses import dataclass, replace
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document

from . import ooxml
from .library import Module

_ARCHIVED_NAME = re.compile(r"v(\d+)_(.+)_[A-Za-z0-9-]+\.docx")


@dataclass(frozen=True)
class WordRevision:
    version: int
    path: Path
    date: str
    note: str
    current: bool = False


def word_history(module: Module, lang: str) -> list[WordRevision]:
    current_name = module.word_revisions.get(lang)
    entries = []
    for path in (module.path / "archive").glob(f"v*_{lang}_*.docx"):
        match = _ARCHIVED_NAME.fullmatch(path.name)
        if not match or match[2] != lang:
            continue
        version = int(match[1])
        record = next((h for h in reversed(module.history)
                       if h.get("word_file") == path.name or (
                           h.get("version") == version and h.get("language") == lang and not h.get("word_file")
                       )), {})
        date = (record.get("timestamp") or record.get("date")
                or datetime.fromtimestamp(path.stat().st_mtime).isoformat(sep=" ", timespec="seconds"))
        entries.append(WordRevision(version, path, date, record.get("note", ""), path.name == current_name))
    return sorted(entries, key=lambda entry: (entry.version, entry.current), reverse=True)


def word_text(path: Path) -> list[str]:
    document = Document(str(path))
    return [ooxml.para_text(p) for p in ooxml.iter_paragraphs(document.element.body)]


class ModuleRevision:
    def __init__(self, path: Path):
        self.path = path
        self.original = path.read_bytes()

    def capture(self) -> bool:
        """Publish the current disk contents if Word changed them. Return whether metadata changed."""
        metadata = self.path.parent / "module.yaml"
        previous_metadata = metadata.read_bytes()
        module = Module.load(self.path.parent)
        lang = self.path.stem
        saved_name = module.word_revisions.get(lang)
        archive = module.path / "archive"
        if saved_name:
            saved_path = archive / Path(saved_name).name
            if saved_path.is_file() and saved_path.read_bytes() == self.original:
                return False
            if not saved_path.is_file():
                raise FileNotFoundError(f"Archivierte Word-Fassung fehlt: {saved_path.name}")
            version = module.version + 1
            note = "Außerhalb von Clipbook bearbeitet"
        else:
            version = next((h["version"] for h in reversed(module.history)
                            if h.get("language") == lang and isinstance(h.get("version"), int)), module.version)
            note = None
        self._publish(module, previous_metadata, self.original, version, note, replace_active=False)
        return True

    def save(self, content: bytes, note: str = "Text in Clipbook bearbeitet") -> int:
        if self.path.read_bytes() != self.original:
            raise ValueError("Die Bibliotheksdatei wurde geändert. Bitte den Baustein neu laden.")
        self.capture()
        metadata = self.path.parent / "module.yaml"
        previous_metadata = metadata.read_bytes()
        module = Module.load(self.path.parent)
        version = module.version + 1
        self._publish(module, previous_metadata, content, version, note, replace_active=True)
        self.original = content
        return version

    def _publish(self, module: Module, previous_metadata: bytes, content: bytes, version: int,
                 note: str | None, *, replace_active: bool) -> None:
        Document(BytesIO(content))  # Validate the DOCX before updating history or the active file.
        lang = self.path.stem
        archive = module.path / "archive"
        snapshot = archive / f"v{version}_{lang}_{sha256(content).hexdigest()[:16]}.docx"
        metadata = module.path / "module.yaml"
        with TemporaryDirectory(prefix=".clipbook-", dir=module.path) as tmp:
            staging = Path(tmp)
            updated = replace(module, path=staging, version=max(module.version, version),
                              history=list(module.history), word_revisions={**module.word_revisions, lang: snapshot.name})
            if note:
                updated.add_history(note, language=lang)
                updated.history[-1]["word_file"] = snapshot.name
                updated.history[-1]["timestamp"] = datetime.now().isoformat(sep=" ", timespec="seconds")
            updated.save_meta()

            staged_snapshot = staging / snapshot.name
            staged_snapshot.write_bytes(content)
            output = staging / self.path.name
            if replace_active:
                output.write_bytes(content)
            if self.path.read_bytes() != self.original or metadata.read_bytes() != previous_metadata:
                raise ValueError("Die Bibliotheksdatei wurde geändert. Bitte den Baustein neu laden.")

            archive.mkdir(exist_ok=True)
            new_snapshot = not snapshot.exists()
            if new_snapshot:
                staged_snapshot.replace(snapshot)
            try:
                if replace_active:
                    output.replace(self.path)
                try:
                    (staging / metadata.name).replace(metadata)
                except OSError:
                    if replace_active:
                        output.write_bytes(self.original)
                        output.replace(self.path)
                    raise
            except OSError:
                if new_snapshot:
                    snapshot.unlink(missing_ok=True)
                raise
