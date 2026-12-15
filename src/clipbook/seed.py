"""Create a new library, and import the existing (legacy) manuals once.

Service tables stay in their Word documents.
"""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

import yaml
from docx import Document

from . import ooxml
from .library import Library, Machine, slugify
from .template import create_master_template

DEFAULT_LIBRARY = {
    "name": "Profil-Clip Betriebsanleitungen",
    "languages": ["de", "en", "it"],
    "default_language": "de",
    "slots": [
        {"id": "general", "title": {"de": "Allgemeines", "en": "General", "it": "Generale"},
         "max": 1, "required": True},
        {"id": "dosing", "title": {"de": "Dosierung", "en": "Dosing", "it": "Dosaggio"}, "max": 1},
        {"id": "film", "title": {"de": "Folie & Siegelung", "en": "Film & sealing",
                                 "it": "Film e saldatura"}, "max": 1},
        {"id": "clipper", "title": {"de": "Clipper", "en": "Clipper", "it": "Clipper"}, "max": 1},
        {"id": "control", "title": {"de": "Bedienung", "en": "Operation", "it": "Comando"}, "max": 1},
        {"id": "options", "title": {"de": "Optionen", "en": "Options", "it": "Opzioni"}, "max": None},
        {"id": "service", "title": {"de": "Wartung & Störungen", "en": "Maintenance & faults",
                                    "it": "Manutenzione e guasti"}, "max": 1, "required": True},
        {"id": "consumables", "title": {"de": "Verbrauchsmaterial", "en": "Consumables",
                                        "it": "Materiali di consumo"}, "max": 1},
        {"id": "ce", "title": {"de": "CE-Erklärung", "en": "CE declaration",
                               "it": "Dichiarazione CE"}, "max": 1},
    ],
    "variables": [
        {"key": "Dokumentart", "label": "Dokumentart (Kopfzeile, Titelseite)",
         "default": {"de": "Originalbetriebsanleitung",
                     "en": "Translation of the original operating instructions",
                     "it": "Traduzione delle istruzioni originali"}},
        {"key": "Maschinenbezeichnung", "label": "Maschinenbezeichnung",
         "default": {"de": "Schlauchbeutel-Abfüllautomat", "en": "Tubular bag filling machine",
                     "it": "Insaccatrice automatica"}},
        {"key": "Maschinentyp", "label": "Maschinentyp", "default": "SKT H10"},
        {"key": "Dokumentnummer", "label": "Dokumentnummer", "default": "03810000"},
        {"key": "Kunde", "label": "Kunde", "default": ""},
        {"key": "Seriennummer", "label": "Seriennummer", "default": ""},
        {"key": "Baujahr", "label": "Baujahr", "default": ""},
        {"key": "Ausgabe", "label": "Ausgabedatum (leer = heute)", "default": ""},
        # manufacturer (title page) – from www.profil-clip.de
        {"key": "Hersteller", "label": "Hersteller", "default": "Profi L-Clip GmbH"},
        {"key": "Herstelleranschrift", "label": "Anschrift",
         "default": {"de": "An der Gumme 3, D-79348 Freiamt, Deutschland",
                     "en": "An der Gumme 3, D-79348 Freiamt, Germany",
                     "it": "An der Gumme 3, D-79348 Freiamt, Germania"}},
        {"key": "Telefon", "label": "Telefon", "default": "+49 (7645) 916499"},
        {"key": "Fax", "label": "Fax", "default": "+49 (7645) 916536"},
        {"key": "E-Mail", "label": "E-Mail", "default": "info@profil-clip.de"},
        {"key": "Web", "label": "Web", "default": "www.profil-clip.de"},
    ],
    # suggestions for "Maschinentyp" (product range on www.profil-clip.de)
    "machine_types": ["SKT H10", "Spouted Pouch SP1", "Stick Pack SKT V", "Stick Pack SP40"],
    # text that should usually be a variable – reported when importing
    "watch_terms": ["SKT H10", "SKT-H10", "SKT-10"],
    "labels": {
        "de": {"printed": "Gedruckt", "contents": "Inhalt",
               "toc_hint": "Inhaltsverzeichnis wird beim Erstellen aktualisiert",
               "machine_data": "Maschinendaten", "customer": "Kunde", "serial": "Seriennummer",
               "year": "Baujahr", "document_no": "Dokumentnummer", "issue": "Ausgabe",
               "maintenance": "Wartung", "spare_parts": "Verschleiß- und Ersatzteile",
               "interval": "Intervall", "task": "Tätigkeit",
               "parts": "Teile / Ort", "part_no": "Teilenummer", "description": "Bezeichnung",
               "module": "Baugruppe", "page": "Seite", "no": "Nr.", "manufacturer": "Hersteller"},
        "en": {"printed": "Printed", "contents": "Contents",
               "toc_hint": "Table of contents is updated when the manual is built",
               "machine_data": "Machine data", "customer": "Customer", "serial": "Serial number",
               "year": "Year of manufacture", "document_no": "Document number", "issue": "Issue",
               "maintenance": "Maintenance", "spare_parts": "Wear and spare parts",
               "interval": "Interval", "task": "Task",
               "parts": "Parts / location", "part_no": "Part number", "description": "Description",
               "module": "Assembly", "page": "Page", "no": "No.", "manufacturer": "Manufacturer"},
        "it": {"printed": "Stampato", "contents": "Indice",
               "toc_hint": "L'indice viene aggiornato durante la creazione",
               "machine_data": "Dati macchina", "customer": "Cliente", "serial": "Numero di serie",
               "year": "Anno di costruzione", "document_no": "Numero documento", "issue": "Edizione",
               "maintenance": "Manutenzione", "spare_parts": "Parti di usura e ricambi",
               "interval": "Intervallo", "task": "Attività",
               "parts": "Parti / posizione", "part_no": "Codice", "description": "Descrizione",
               "module": "Gruppo", "page": "Pagina", "no": "N.", "manufacturer": "Fabbricante"},
    },
}


def create_library(root: Path, template_source: Path) -> Library:
    root.mkdir(parents=True, exist_ok=True)
    with (root / "library.yaml").open("w", encoding="utf-8") as fh:
        yaml.safe_dump(DEFAULT_LIBRARY, fh, allow_unicode=True, sort_keys=False, width=100)
    create_master_template(template_source, root / "templates" / "master.docx")
    (root / "modules").mkdir(exist_ok=True)
    (root / "machines").mkdir(exist_ok=True)
    return Library(root)


# ---------------------------------------------------------------- legacy import

# module id -> (folder/file relative to the legacy root per language, title, slot, kind, component)
LEGACY_MODULES = [
    ("allgemein", {"de": "Deutsch/Allgemeine Anleitung/Allgemein_Deutsch_Muss angepasst werden.docx"},
     {"de": "Allgemeines"}, "general", "chapters", {"de": "Grundmaschine"}),
    ("dosierung-servo-2k", {"de": "Deutsch/Dosierung/Servo 2k Dosierung (Fischer).docx"},
     {"de": "2K-Servodosierung"}, "dosing", "component", {}),
    ("dosierung-elektromechanisch", {"de": "Deutsch/Dosierung/Dosierung Elektromechanisch.docx"},
     {"de": "Dosierung elektromechanisch"}, "dosing", "component", {}),
    ("folie-siegelung-2k", {"de": "Deutsch/Folie/Folie und Siegelung 2K (Fischer).docx"},
     {"de": "Folie und Siegelung"}, "film", "component", {}),
    ("clipper-dcx5s", {"de": "Deutsch/Clipper/Draht-Deutsch.docx"},
     {"de": "Clipper DCX5S"}, "clipper", "component", {}),
    ("clipper-dcx5fc", {"de": "Deutsch/Clipper/FC-Detusch.docx", "en": "Englisch/Clipper/FC-Englisch.docx"},
     {"de": "Clipper DCX5FC", "en": "Clipping system DCX5FC"}, "clipper", "component", {}),
    ("touchscreen", {"de": "Deutsch/Touchscreen/Touchscreen Deutsch.docx"},
     {"de": "Touchscreen"}, "control", "component", {}),
    ("touch-panel", {"de": "Deutsch/Touchscreen/10 Bedienung Touch.docx"},
     {"de": "Bedienung Touch-Panel"}, "control", "component", {}),
    ("wartung-stoerungen", {"de": "Deutsch/Wartung_Störungen/Wartung und Störungen.docx"},
     {"de": "Wartung und Störungen"}, "service", "chapters", {"de": "Grundmaschine", "en": "Base machine"}),
    ("verbrauchsmaterial", {"de": "Deutsch/Allgemeine Anleitung/Verbrauchsgüter_Deutsch_muss angepasst werden.docx"},
     {"de": "Verbrauchsmaterial"}, "consumables", "component", {}),
    ("ce-erklaerung", {"de": "Deutsch/CE-Vordruck/CE-H10 Deutsch.docx"},
     {"de": "CE-Konformitätserklärung"}, "ce", "component", {}),
]

TEXT_FIXES = [
    (re.compile(r"(siehe\s+)?Kap\.?\s*4\.4"), "Kapitel „Abschaltprozeduren“"),
    (re.compile(r"SKT[ -]H?10"), "{{Maschinentyp}}"),
]


def _apply_text_fixes(doc) -> None:
    for pat, new in TEXT_FIXES:
        for p in ooxml.iter_paragraphs(doc.element.body):
            ooxml.replace_in_paragraph(p, func=lambda m, new=new: new, pattern=pat)


def seed_from_legacy(legacy_root: Path, library_root: Path, log=print) -> Library:
    from .importer import import_file

    template_src = legacy_root / LEGACY_MODULES[0][1]["de"]
    lib = create_library(library_root, template_src)
    report = ["# Erstimport der bestehenden Anleitungen\n"]
    with tempfile.TemporaryDirectory() as tmp:
        for mid, files, title, slot, kind, component in LEGACY_MODULES:
            module = lib.new_module(mid, title, slot, kind)
            module.component = component
            for lang, rel in files.items():
                src = legacy_root / rel
                doc = Document(str(src))
                if lang == "de":
                    _apply_text_fixes(doc)
                fixed = Path(tmp) / f"{mid}_{lang}.docx"
                doc.save(str(fixed))
                rep = import_file(lib, fixed, module, lang, note=f"Erstimport aus {rel}")
                log(f"{mid} [{lang}]: {len(rep.headings)} Überschriften, {rep.images} Bilder")
                for i in rep.issues:
                    if i.level != "info":
                        log(f"   {i}")
            module.save_meta()

    lib.reload_modules()
    report += ["\n## Nicht übernommen\n",
               "- `Englisch/Allgemeine Anleitung` und `Italienisch/…` enthalten deutschen Text "
               "(noch nicht übersetzt) und wurden nicht als Übersetzung importiert.",
               "- `Italienisch/Clipper/FC-Englisch.docx` ist englisch, identisch mit der englischen Fassung."]
    (library_root / "SEED_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    example = Machine(
        name="SKT H10 Beispiel",
        language="de",
        modules=["allgemein", "dosierung-servo-2k", "folie-siegelung-2k", "clipper-dcx5s",
                 "touchscreen", "wartung-stoerungen", "verbrauchsmaterial",
                 "ce-erklaerung"],
        variables={"Maschinentyp": "SKT H10", "Kunde": "", "Seriennummer": "", "Baujahr": ""},
    )
    example.save(lib.machines_dir / f"{slugify(example.name)}.yaml")
    lib.reload_modules()
    return lib
