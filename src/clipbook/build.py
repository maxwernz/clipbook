"""Assemble a manual: master template + modules -> DOCX/PDF."""

from __future__ import annotations

import datetime as _dt
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docxcompose.composer import Composer

from . import ooxml
from .engines import finalize
from .library import Issue, Library, Machine, Module, tr
from .normalize import normalize_document
from .template import heading_style_ids

Log = Callable[[str], None]

MARKER = re.compile(r"\{\{\s*(ABSCHNITT_WARTUNG|ABSCHNITT_ERSATZTEILE|"
                    r"AUTO_ABSCHNITTE|GESAMT_WARTUNGSPLAN|GESAMT_ERSATZTEILE)"
                    r"(?::([A-Za-z0-9_\-]+))?\s*\}\}")
OWN_MARKER = {"ABSCHNITT_WARTUNG": "maintenance", "ABSCHNITT_ERSATZTEILE": "spare_parts"}
class BuildError(RuntimeError):
    def __init__(self, issues: list[Issue]):
        super().__init__("\n".join(str(i) for i in issues))
        self.issues = issues


@dataclass
class BuildResult:
    docx: Path
    pdf: Path | None
    engine: str
    issues: list[Issue] = field(default_factory=list)


def output_basename(machine: Machine) -> str:
    safe = re.sub(r"[^\w\-]+", "_", machine.name).strip("_") or "Anleitung"
    return f"{safe}_{machine.language}"


# ---------------------------------------------------------------- data rendering

class _Renderer:
    def __init__(self, lib: Library, machine: Machine, doc):
        self.lib = lib
        self.lang = machine.language
        self.doc = doc
        self.modules = [lib.modules[m] for m in machine.modules if m in lib.modules]
        self.heading_ids = heading_style_ids(doc)
        self.untranslated: set[str] = set()

    def L(self, key: str) -> str:
        return self.lib.label(key, self.lang)

    def t(self, value, module: Module) -> str:
        text, fallback = tr(value, self.lang, self.lib.default_language)
        if fallback:
            self.untranslated.add(module.label(self.lang))
        return text

# ---------------------------------------------------------------- build

def _tag_module_markers(doc, module: Module) -> bool:
    """{{ABSCHNITT_X}} -> {{ABSCHNITT_X:<module id>}}; returns True if any was found."""
    found = [False]

    def repl(m):
        if m.group(1) in OWN_MARKER and not m.group(2):
            found[0] = True
            return "{{%s:%s}}" % (m.group(1), module.id)
        return None

    for p in ooxml.iter_paragraphs(doc.element.body):
        ooxml.replace_in_paragraph(p, func=repl, pattern=MARKER)
    return found[0]


def _body_append(doc, el) -> None:
    body = doc.element.body
    sect = body.find(qn("w:sectPr"))
    if sect is not None:
        sect.addprevious(el)
    else:
        body.append(el)


def _empty_doc_like(template: Path):
    doc = Document(str(template))
    body = doc.element.body
    for el in list(body):
        if el.tag != qn("w:sectPr"):
            body.remove(el)
    return doc


def _replace_markers(doc, renderer: _Renderer, issues: list[Issue]) -> None:
    body = doc.element.body
    for p in list(body.iter(qn("w:p"))):
        text = ooxml.para_text(p).strip()
        m = MARKER.fullmatch(text) if text else None
        if not m:
            continue
        kind, mid = m.group(1), m.group(2)
        is_overview = kind.startswith("GESAMT_")
        if is_overview:
            new = []
        else:
            module = renderer.lib.modules.get(mid or "")
            if module is None:
                issues.append(Issue("warning", f"Platzhalter {text} ohne Modul"))
                new = []
            elif kind == "AUTO_ABSCHNITTE":
                new = []
            else:
                new = []
        for el in new:
            p.addprevious(el)
        p.getparent().remove(p)


def _replace_placeholders(doc, values: dict[str, str], lib: Library, lang: str,
                          issues: list[Issue]) -> None:
    missing: set[str] = set()

    def repl(m):
        key = m.group(1)
        if key.startswith("L:"):
            return lib.label(key[2:], lang)
        if key in values:
            return values[key]
        if MARKER.fullmatch(m.group(0)):
            return None
        missing.add(key)
        return None

    roots = [doc.element.body]
    for section in doc.sections:
        for hf in (section.header, section.footer, section.first_page_header,
                   section.first_page_footer, section.even_page_header, section.even_page_footer):
            if hf is not None and not hf.is_linked_to_previous:
                roots.append(hf._element)
    for root in roots:
        for p in ooxml.iter_paragraphs(root):
            ooxml.replace_in_paragraph(p, func=repl)
    for key in sorted(missing):
        issues.append(Issue("warning", f"Platzhalter {{{{{key}}}}} hat keinen Wert"))


def _set_update_fields(doc) -> None:
    settings = doc.settings.element
    el = settings.find(qn("w:updateFields"))
    if el is None:
        el = OxmlElement("w:updateFields")
        settings.append(el)
    el.set(qn("w:val"), "true")


def compose(lib: Library, machine: Machine, out_docx: Path, log: Log = print) -> list[Issue]:
    """Write the merged .docx (fields not yet updated). Returns warnings."""
    issues = lib.validate(machine)
    errors = [i for i in issues if i.level == "error"]
    if errors:
        raise BuildError(errors)
    lang = machine.language
    template = lib.template_path(lang)
    master = Document(str(template))
    composer = Composer(master)
    watch = list(lib.config.get("watch_terms") or [])
    known = {v["key"] for v in lib.variables} | {"Ausgabe"}

    for mid in machine.modules:
        module = lib.modules[mid]
        title = module.label(lang)
        log(f"+ {title}")
        if module.has_text():
            src = module.docx_path(lang)
            if not src.exists():
                src = module.docx_path(lib.default_language)
                if not src.exists():
                    src = module.docx_path(module.languages()[0])
            doc = Document(str(src))
            rep = normalize_document(doc, kind=module.kind, title=title, watch_terms=watch,
                                     known_placeholders=known)
            for i in rep.issues:
                if i.level != "info" and "als Überschrift erkannt" not in i.message:
                    issues.append(Issue(i.level, f"{title}: {i.message}"))
        else:
            doc = _empty_doc_like(template)
            ids = heading_style_ids(doc)
            _body_append(doc, ooxml.make_paragraph(title, style_id=ids.get(1)))
        has_own = _tag_module_markers(doc, module)
        if module.data_sections and module.has_data() and not has_own:
            _body_append(doc, ooxml.make_paragraph("{{AUTO_ABSCHNITTE:%s}}" % module.id))
        composer.append(doc)

    final = composer.doc
    renderer = _Renderer(lib, machine, final)
    _replace_markers(final, renderer, issues)
    if renderer.untranslated:
        issues.append(Issue("warning", "Daten ohne Übersetzung (deutscher Text verwendet): "
                                       + ", ".join(sorted(renderer.untranslated))))

    values = lib.default_variables(lang)
    values.update({k: v for k, v in machine.variables.items() if v != ""})
    if not values.get("Ausgabe"):
        values["Ausgabe"] = _dt.date.today().strftime("%d.%m.%Y")
    _replace_placeholders(final, values, lib, lang, issues)
    _set_update_fields(final)
    out_docx.parent.mkdir(parents=True, exist_ok=True)
    final.save(str(out_docx))
    return issues


def build_manual(lib: Library, machine: Machine, out_dir: Path, *, pdf: bool = True,
                 engine: str = "auto", log: Log = print) -> BuildResult:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = output_basename(machine)
    out_docx = out_dir / f"{base}.docx"
    out_pdf = out_dir / f"{base}.pdf" if pdf else None
    with tempfile.TemporaryDirectory(prefix="clipbook-") as tmp:
        raw = Path(tmp) / f"{base}.docx"
        issues = compose(lib, machine, raw, log)
        log("Inhaltsverzeichnis und Seitenzahlen aktualisieren …")
        used = finalize(raw, out_docx, out_pdf, engine=engine, log=log)
    if out_pdf and (used == "none" or not out_pdf.exists()):
        out_pdf = None
    log(f"Fertig: {out_docx.name}" + (f" + {out_pdf.name}" if out_pdf else "") + f" (Engine: {used})")
    return BuildResult(out_docx, out_pdf, used, issues)
