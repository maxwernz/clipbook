"""Chapter layouts live beside the Word source. Only references and edits are stored."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..library import Issue

FILE = "panel-layout.json"
MODES = {"left", "right", "top", "bottom", "full", "pair", "free"}


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def validate(screens):
    if not isinstance(screens, list) or not screens:
        raise ValueError("Keine Seiten")
    for screen in screens:
        if not isinstance(screen, dict) or screen.get("mode") not in MODES or not isinstance(screen.get("items"), list):
            raise ValueError("Unbekanntes Seitenlayout")
        for field in ("split", "gap"):
            number(screen.get(field, 30))
        for item in screen["items"]:
            if not isinstance(item, dict):
                raise ValueError("Ungültiges Element")
            if "ref" in item:
                if type(item["ref"]) is not int or item["ref"] < 0:
                    raise ValueError("Ungültiger Verweis")
            elif item.get("kind") not in ("text", "label", "arrow", "line"):
                raise ValueError("Unbekanntes Element")
            for field in ("x", "y", "w", "h", "size", "angle", "zoom", "cx", "cy"):
                if field in item:
                    number(item[field])
            if "origin" in item:
                for key in ("x", "y", "w", "h", "angle"):
                    number(item["origin"][key])
            if not isinstance(item.get("text", ""), str):
                raise ValueError("Ungültiger Text")
            if not isinstance(item.get("parts", {}), dict):
                raise ValueError("Ungültige Zeichnung")
            for part in item.get("parts", {}).values():
                for field in ("angle", "cx", "cy", "size", "x1", "x2", "y1", "y2"):
                    if field in part:
                        number(part[field])
                if part.get("angle") and not {"cx", "cy"} <= part.keys():
                    raise ValueError("Drehpunkt fehlt")
                number(part["x"])
                number(part["y"])
                if not isinstance(part.get("text", ""), str):
                    raise ValueError("Ungültige Beschriftung")


def number(value):
    if type(value) not in (int, float) or abs(value) > 100000 or not math.isfinite(value):
        raise ValueError("Ungültige Maßangabe")


def read(path: Path):
    raw = path.read_text("utf-8") if path.exists() else ""
    data = json.loads(raw) if raw else {"version": 1, "languages": {}}
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("languages"), dict):
        raise ValueError("Unbekanntes Dateiformat")
    return data["languages"], digest(raw)


def attach(module, comp, issues: list[Issue]):
    path = module.path / FILE
    try:
        layouts, comp["layoutVersion"] = read(path)
        for lang, pages in comp["pages"].items():
            saved = layouts.get(lang, {})
            if not isinstance(saved, dict):
                raise ValueError("Ungültige Kapitelliste")
            seen = set()
            for page in pages:
                key = page["key"]
                seen.add(key)
                if key not in saved:
                    continue
                entry = saved[key]
                if entry["source"] != page["source"]:
                    page["stale"] = True
                    issues.append(Issue("warning", f"Panel · {module.label()} ({lang}): "
                                        f"{page['title']} geändert, automatisches Layout prüfen"))
                    continue
                validate(entry["screens"])
                page["layout"] = entry["screens"]
            if saved.keys() - seen:
                issues.append(Issue("warning", f"Panel · {module.label()} ({lang}): "
                                    "Gespeichertes Kapitel fehlt oder wurde umbenannt"))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        comp.pop("layoutVersion", None)
        issues.append(Issue("warning", f"{path} kann nicht vollständig geladen werden: {exc}"))


def save_changes(lib, manual, changes):
    """Check all revisions before writing. Retain unrelated chapters and translations."""
    pending = []
    for comp in manual["components"]:
        mid = comp["id"]
        if mid not in changes:
            continue
        path = lib.modules[mid].path / FILE
        layouts, revision = read(path)
        if revision != comp.get("layoutVersion"):
            raise ValueError(f"{path} wurde extern geändert. Designer neu öffnen.")
        for lang, edits in changes[mid].items():
            pages = {p["key"]: p for p in comp["pages"][lang]}
            saved = layouts.setdefault(lang, {})
            for key, screens in edits.items():
                source = pages[key]["source"]
                if screens is None:
                    saved.pop(key, None)
                else:
                    validate(screens)
                    saved[key] = {"source": source, "screens": screens}
        raw = json.dumps({"version": 1, "languages": layouts}, ensure_ascii=False, indent=2) + "\n"
        pending.append((path, raw, comp))
    for path, raw, comp in pending:
        f = NamedTemporaryFile(dir=path.parent, delete=False)
        tmp = Path(f.name)
        try:
            with f:
                f.write(raw.encode())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        comp["layoutVersion"] = digest(raw)
