from io import BytesIO

import pytest
from docx import Document

from clipbook.library import Module
from clipbook.module_revision import ModuleRevision, word_history


def _word_bytes(text: str) -> bytes:
    doc = Document()
    doc.add_paragraph(text)
    output = BytesIO()
    doc.save(output)
    return output.getvalue()


@pytest.fixture
def module_file(tmp_path):
    module_dir = tmp_path / "module"
    module_dir.mkdir()
    (module_dir / "module.yaml").write_text("id: sample\nversion: 1\n", encoding="utf-8")
    path = module_dir / "de.docx"
    path.write_bytes(_word_bytes("Original"))
    return path


def test_save_word_revision_archives_the_original_and_updates_history(module_file):
    revision = ModuleRevision(module_file)
    edited = _word_bytes("Bearbeitet")
    assert revision.save(edited) == 2

    assert module_file.read_bytes() == edited
    module = Module.load(module_file.parent)
    current, previous = word_history(module, "de")
    assert current.current and current.version == 2
    assert previous.version == 1
    assert Document(previous.path).paragraphs[0].text == "Original"
    assert module.version == 2
    assert module.history[-1]["language"] == "de"


def test_save_word_revision_refuses_to_overwrite_an_external_edit(module_file):
    revision = ModuleRevision(module_file)
    external = _word_bytes("In Word bearbeitet")
    module_file.write_bytes(external)

    with pytest.raises(ValueError, match="neu laden"):
        revision.save(_word_bytes("In Clipbook bearbeitet"))

    assert module_file.read_bytes() == external
    assert Module.load(module_file.parent).version == 1
    assert not (module_file.parent / "archive").exists()


def test_capture_external_word_save_and_restore_as_a_new_revision(module_file):
    assert ModuleRevision(module_file).capture()
    assert Module.load(module_file.parent).version == 1
    assert not ModuleRevision(module_file).capture()

    external = _word_bytes("In Word bearbeitet")
    module_file.write_bytes(external)
    assert ModuleRevision(module_file).capture()
    assert not ModuleRevision(module_file).capture()
    module = Module.load(module_file.parent)
    assert module.version == 2
    current, previous = word_history(module, "de")
    assert current.path.read_bytes() == external
    assert current.note == "Außerhalb von Clipbook bearbeitet"

    assert ModuleRevision(module_file).save(previous.path.read_bytes(), "Version 1 wiederhergestellt") == 3
    assert Document(module_file).paragraphs[0].text == "Original"
    assert not ModuleRevision(module_file).capture()
    history = word_history(Module.load(module_file.parent), "de")
    assert [entry.version for entry in history] == [3, 2, 1]
    assert history[0].current and history[0].note == "Version 1 wiederhergestellt"
    assert history[1].path.read_bytes() == external


def test_history_includes_existing_archives(module_file):
    archive = module_file.parent / "archive"
    archive.mkdir()
    legacy = archive / "v1_de_20261210-142000.docx"
    legacy.write_bytes(_word_bytes("Alte Fassung"))
    module = Module.load(module_file.parent)
    module.version = 2
    module.add_history("Neue Fassung", language="de")
    module.save_meta()

    ModuleRevision(module_file).capture()
    current, previous = word_history(Module.load(module_file.parent), "de")
    assert current.current and current.version == 2
    assert previous.path == legacy
