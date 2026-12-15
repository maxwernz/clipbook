"""Release history shared by the app and publication tools (no GUI dependencies)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from pathlib import Path

from . import __version__
from .updater import parse_version


@dataclass(frozen=True)
class ReleaseNotes:
    version: str
    title: str
    notes: str

    def markdown(self) -> str:
        return f"## {self.title}\n\n{self.notes}"


def read_changelog() -> str:
    # PyInstaller bundles the same source file alongside this module.
    bundled = Path(__file__).with_name("CHANGELOG.md")
    source = Path(__file__).resolve().parents[2] / "CHANGELOG.md"
    return (bundled if bundled.exists() else source).read_text(encoding="utf-8")


def releases(text: str | None = None) -> list[ReleaseNotes]:
    text = read_changelog() if text is None else text
    result = []
    for section in re.split(r"^## +", text, flags=re.M)[1:]:
        title, _, notes = section.partition("\n")
        match = re.match(r"\[?v?(\d+\.\d+\.\d+)\]?(?=\s|$)", title)
        if match and notes.strip():
            result.append(ReleaseNotes(match[1], title.strip(), notes.strip()))
    return sorted(result, key=lambda release: parse_version(release.version), reverse=True)


def notes_for(version: str) -> str:
    return next((release.notes for release in releases() if release.version == version), "")


def installed_releases(previous: str = "", current: str = __version__) -> list[ReleaseNotes]:
    """Include skipped releases, but never future or unreleased changes."""
    return [release for release in releases()
            if parse_version(previous) < parse_version(release.version) <= parse_version(current)]


def export_changelog(destination: Path, current: str = __version__) -> None:
    """Write portable Markdown and a standalone page suitable for a website."""
    entries = installed_releases(current=current)
    markdown = "# Änderungen in Clipbook\n\n" + "\n\n".join(entry.markdown() for entry in entries) + "\n"
    articles = []
    for entry in entries:
        # Changelog bullets may wrap onto multiple lines. Escape all input before
        # adding the small subset of Markdown used in our release notes.
        paragraphs = re.split(r"\n(?=- |### |\n)", entry.notes)
        body = []
        for paragraph in paragraphs:
            content = escape(" ".join(paragraph.strip().splitlines()))
            content = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", content)
            content = re.sub(r"`([^`]+)`", r"<code>\1</code>", content)
            if content.startswith("- "):
                body.append(f"<ul><li>{content[2:]}</li></ul>")
            elif content.startswith("### "):
                body.append(f"<h3>{content[4:]}</h3>")
            elif content:
                body.append(f"<p>{content}</p>")
        articles.append(f'<article id="v{escape(entry.version)}"><h2>{escape(entry.title)}</h2>'
                        + "\n".join(body).replace("</ul>\n<ul>", "") + "</article>")
    page = """<!doctype html>
<html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Clipbook – Änderungen</title>
<style>
body { margin: 0; background: #f8f9fb; color: #181c24; font: 16px/1.65 system-ui, sans-serif; }
main { max-width: 760px; margin: auto; padding: 32px 20px; }
article { background: white; border: 1px solid #e6e9ef; border-radius: 12px; padding: 24px; margin: 24px 0; }
h1, h2, h3 { line-height: 1.3; } h2 { font-size: 21px; margin-top: 0; }
li { margin: 8px 0; } code { overflow-wrap: anywhere; }
</style>
<main><h1>Was ist neu in Clipbook?</h1><p>Neue Funktionen, Verbesserungen und Fehlerbehebungen.</p>
""" + "\n".join(articles) + "\n</main></html>\n"
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "CHANGELOG.md").write_text(markdown, encoding="utf-8")
    (destination / "changelog.html").write_text(page, encoding="utf-8")
