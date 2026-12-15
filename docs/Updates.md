# Verteilen und Aktualisieren

## Kurzfassung

1. Version erhöhen (`src/clipbook/__init__.py` und `pyproject.toml`), Abschnitt in `CHANGELOG.md` schreiben.
2. `git tag v0.3.0 && git push origin main v0.3.0`
3. GitHub baut automatisch Windows-Setup und Mac-Apps (Apple Silicon und Intel), testet sie und legt eine
   Version unter **Releases** an.
4. Version auf das Netzlaufwerk bringen:
   `uv run python tools/publish_update.py --github v0.3.0 --to "<Bibliothek>/updates"`
5. Fertig. Jede installierte App meldet beim nächsten Start „Version 0.3.0 ist verfügbar“ und
   installiert sie auf Knopfdruck selbst.

## Änderungsprotokoll und „Was ist neu?“

`CHANGELOG.md` ist die gemeinsame Quelle für GitHub-Release-Texte, den Update-Dialog und
das Fenster **Was ist neu?**. Neue Änderungen zunächst unter **Unveröffentlicht** sammeln;
vor einem Release in einen Abschnitt `## <Version> – <Datum>` verschieben.
Build und Veröffentlichung brechen ab, wenn für die Release-Version keine Notizen vorhanden sind.

Beim ersten Start einer neuen Version zeigt die installierte App die mitgelieferten Neuerungen
einmalig an, auch ohne Internet und bei deaktivierter Update-Suche. Bei einem Versionssprung
werden alle Änderungen seit der zuletzt angezeigten Version zusammengefasst. Auch bei einer
Erstinstallation erscheinen die bisherigen Neuerungen einmalig. Die Anzeige lässt sich unter
**Einstellungen → Updates → Was ist neu?** jederzeit erneut öffnen. Die Bestätigung gilt pro
Benutzer und Rechner, unabhängig von der ausgewählten Bibliothek.

Jeder Build und jede Veröffentlichung erzeugt außerdem `changelog.html` und `CHANGELOG.md`
im Ausgabeordner. Die Release-Pipeline hängt beide Dateien automatisch an den GitHub-Release an;
`changelog.html` lässt sich direkt im Browser öffnen oder auf eine Internetseite hochladen.
Eine separate Website wird von diesem Repository derzeit nicht veröffentlicht.
Unveröffentlichte Änderungen und Versionen oberhalb der veröffentlichten Version werden ausgelassen.

## Woher holt sich die App Updates?

### Testversion verteilen

Für eine Testversion ohne automatisches Update bestehender Installationen: Versionsnummer und
Änderungsprotokoll vorbereiten, den Branch pushen und den Workflow **Release** manuell für diesen
Branch starten. **prerelease = true** ist beim manuellen Start voreingestellt. Die Veröffentlichung
erhält das Kennzeichen „Pre-release“ und wird nicht als GitHub-„latest“ angeboten. Erst wenn alle
drei Plattformpakete erfolgreich gebaut wurden, wird sie veröffentlicht. Der Release-Tag zeigt auf
den tatsächlich gebauten Commit.

Die Testperson bekommt den Release-Link und separat das private Testpaket mit Bibliothek und
Panel-HTML. Die Bibliothek und erzeugte Anleitungen niemals als öffentliche Release-Assets hochladen.
Die [Kurzanleitung](Kurzanleitung.html) erklärt Installation, Bibliotheksauswahl und Panel-Tests.

Die App sucht in dieser Reihenfolge nach `latest.json` und nimmt die neueste Version, die sie findet:

| | Quelle | Wofür |
|---|---|---|
| 1 | Einstellungen → Update-Quelle | Ausnahme für einen einzelnen Rechner |
| 2 | `update_feed:` in `library.yaml` | zentral für alle, z. B. ein interner Webserver |
| 3 | Ordner `updates/` in der Bibliothek | **Standard**: das Netzlaufwerk mit der Bibliothek |
| 4 | GitHub-Release des Projekts | nur erreichbar, wenn das Repository öffentlich ist |

Ist eine Quelle nicht erreichbar, wird sie still übersprungen (steht im Protokoll).

## Sicherheit

- Jede Datei hat in `latest.json` eine **SHA-256-Prüfsumme** und eine Größe. Passt eine davon nicht,
  wird das Update verworfen, und es wird nichts installiert.
- `latest.json` wird als Letztes und in einem Schritt geschrieben. Eine App sieht also nie eine
  halb kopierte Version.
- Mac: Vor dem Austausch wird die Signatur der neuen App geprüft. Schlägt der Austausch fehl, bleibt die
  alte App erhalten.
- Windows: Installation pro Benutzer nach `%LOCALAPPDATA%\Programs\Clipbook`, ohne
  Administratorrechte. Das Update läuft still und startet die App danach neu.

## Erstinstallation

**Windows:** `Clipbook-<Version>-Setup.exe` ausführen. Das Programm ist (noch) nicht
signiert. Wurde die Datei aus dem Internet oder aus Teams geladen, zeigt Windows eventuell
„Der Computer wurde durch Windows geschützt“ → *Weitere Informationen* → *Trotzdem ausführen*.
Spätere Updates zeigen diese Meldung nicht.

**Mac:** `Clipbook-<Version>-macOS-arm64.dmg` (Apple Silicon) bzw. `-x86_64` (Intel) öffnen
und die App in „Programme“ ziehen. Die App ist nicht bei Apple notarisiert. Kommt sie aus dem Internet,
blockiert macOS den ersten Start: *Systemeinstellungen → Datenschutz & Sicherheit → Trotzdem öffnen*.
Vom Netzlaufwerk kopiert, startet sie normalerweise direkt. Spätere Updates zeigen die Meldung nicht.

Beim ersten Start fragt die App nach der Bibliothek (Ordner auf dem Netzlaufwerk).

## Empfehlung für später

Für eine Verteilung ganz ohne Warnungen: ein Code-Signing-Zertifikat für Windows und eine Apple
Developer ID (99 €/Jahr) für die Notarisierung. Beides lässt sich in `tools/build_release.py` ergänzen.

## Protokolle

- Mac: `~/Library/Logs/Clipbook/` (`app.log`, `update.log`)
- Windows: `%LOCALAPPDATA%\Clipbook\Logs\`, Setup-Protokoll: `%TEMP%\Clipbook-update.log`

## Lokal bauen

```bash
uv run python tools/build_release.py        # baut für diesen Rechner, inkl. Selbsttest
uv run python tools/publish_update.py release/0.3.0 --to "<Bibliothek>/updates"
```

Windows braucht dafür [Inno Setup 6](https://jrsoftware.org/isdl.php).
