# Fernsteuerung (MCP)

PsyTags lässt sich von einem anderen Programm auf Ihrem Rechner bedienen, das das Model Context Protocol (MCP) spricht, etwa ein Assistent, mit dem Sie schreiben. Dieses Programm kann Ihre Alben ansehen, Fehler in den Tags suchen und ausprobieren, was die Automatik mit einem Album machen würde. Mit der Live-Steuerung arbeitet es außerdem direkt im offenen PsyTags-Fenster, und Sie sehen jeden Schritt.

| Probieren Sie die Live-Steuerung zuerst an Kopien einiger Alben aus. Sie schreibt in Ihre Dateien wie ein Klick auf den jeweiligen Knopf. |
|---|

## Zwei Arten

**Nur lesen** (`--read`): Das Programm sieht sich die Dateien auf der Festplatte an. Es ändert keine Datei, auch nicht ihr Änderungsdatum. PsyTags muss dafür nicht laufen.

**Live** (`--live`): Zusätzlich bedient das Programm das offene PsyTags-Fenster. Es öffnet Ordner, wählt Alben aus und startet Schritte wie **Alle Alben automatisch**. PsyTags muss dafür laufen.

## Einrichten

Das MCP-Programm startet PsyTags' Kommandozeile `psytags-cli` selbst. Tragen Sie dort einen MCP-Server mit diesem Befehl ein:

```
psytags-cli mcp --read <Ordner> [--read <weiterer Ordner>] [--live]
```

`psytags-cli` liegt neben der App:

| System | Pfad |
|---|---|
| Windows | `%LOCALAPPDATA%\Programs\PsyTags\psytags-cli.exe` (bei einer Installation für alle Benutzer `C:\Program Files\PsyTags\psytags-cli.exe`) |
| macOS | `/Applications/PsyTags.app/Contents/MacOS/psytags-cli` |
| Linux (.deb, .rpm) | `/usr/bin/psytags-cli` |

Viele MCP-Programme nehmen die Einstellung als JSON an. Ein Beispiel für Windows, mit dem Ordner `C:\Users\Name\Music`:

```json
{
  "mcpServers": {
    "psytags": {
      "command": "C:\\Users\\Name\\AppData\\Local\\Programs\\PsyTags\\psytags-cli.exe",
      "args": ["mcp", "--read", "C:\\Users\\Name\\Music", "--live"]
    }
  }
}
```

Ohne `--live` bleibt es beim Lesen. `--read` geben Sie für jeden Ordner an, den das Programm sehen darf. Alles außerhalb dieser Ordner lehnt PsyTags ab, auch bei der Live-Steuerung.

## Was das Programm lesen kann

| Werkzeug | Was es tut |
|---|---|
| `allowed_folders` | Nennt die freigegebenen Ordner. |
| `list_albums` | Listet die Alben eines Ordners mit Titel, Anzahl der Dateien und ob jede Datei eine MusicBrainz-Album-ID hat. |
| `read_tags` | Zeigt alle Felder, Länge, Bitrate, Format und Cover einzelner Dateien. |
| `find_issues` | Sucht ohne Internet nach Fehlern: Datum statt Jahr, kein Cover, keine Genres, keine Album-ID, fehlende oder doppelte Tracknummern, unlesbare Dateien. |
| `check_album` | Fragt MusicBrainz und, wenn ein Token eingetragen ist, Discogs wie die Automatik und sagt, welche Ausgabe sie nehmen würde, welche Titel und Nummern jede Datei bekäme und was übrig bliebe. Schreibt nichts. |
| `check_folder` | Dasselbe für alle Alben eines Ordners, mit den Zahlen der [Übersicht](help:summary): fertig, zu prüfen, offen. |
| `search_musicbrainz` | Sucht bei MusicBrainz mit frei gewählten Wörtern für Album und Band und listet die Ausgaben wie die Trefferliste der App. |
| `musicbrainz_release` | Zeigt eine Ausgabe mit allen Werten und jedem Track mit Länge, zum Vergleich mit den Dateien. |

`check_album` und `check_folder` fragen mit `source: "musicbrainz"` nur MusicBrainz, ohne Discogs.

musicbrainz.org beantwortet nur eine Anfrage pro Sekunde. Für viele Alben dauert `check_folder` deshalb länger, außer mit einem [eigenen Server](help:sources).

## Live-Steuerung

Mit `--live` kommen diese Werkzeuge dazu:

| Werkzeug | Was es tut |
|---|---|
| `live_status` | Der Stand im Fenster: offener Ordner, Anzahl der Dateien und der ausgewählten, ob PsyTags beschäftigt ist, die Statusmeldung, der nächste Schritt für Rückgängig und das Ergebnis des letzten automatischen Laufs. |
| `live_files` | Die Dateien der Liste mit Album, Titel, Tracknummer und ob sie ausgewählt sind. |
| `live_open` | Öffnet einen Ordner wie **Ordner öffnen**, oder fügt ihn hinzu wie **Ordner hinzufügen**. |
| `live_select` | Wählt ein Album, einzelne Dateien oder alles aus. |
| `live_run` | Startet einen Schritt wie ein Klick auf seinen Knopf: Alle Alben automatisch, MusicBrainz, Nummern, Cover, Genres, Moods und Umbenennen, jeweils für die Auswahl oder für alle, dazu Rückgängig, Wiederholen und die Übersicht. |
| `live_set_tags` | Schreibt Felder in die Dateien eines Albums, zum Beispiel einen richtigen Albumtitel. Ein leerer Wert entfernt das Feld. |
| `live_apply_release` | Taggt ein Album aus einer bestimmten MusicBrainz-Ausgabe, wie die Automatik: Dateien nach Titel und Länge zugeordnet, danach Nummern, Cover und Genres nach den Optionen. Geschrieben wird nur, wenn die Zuordnung sicher ist. |
| `live_cancel` | Bricht einen laufenden Schritt mit Fortschrittsfenster ab, wie dessen Knopf **Abbrechen**. |

## Wenn ein Album nicht gefunden wird

Mit diesen Werkzeugen kann ein Agent herausfinden, warum, so wie Sie es von Hand täten. Was er tun soll, sagen Sie ihm im Auftrag, zum Beispiel: „Tagge alles nach MusicBrainz. Was nicht gefunden wird, untersuche: Stimmen Band und Albumtitel?“

1. `check_album` mit `source: "musicbrainz"` zeigt, ob MusicBrainz allein das Album findet und warum nicht.
2. `search_musicbrainz` sucht mit anderen Schreibweisen, oder mit dem echten Albumtitel, den der Agent selbst nachgeschlagen hat. Oft steht im Album-Tag etwas anderes, etwa ein Songtitel.
3. `musicbrainz_release` vergleicht Tracks und Längen einer Ausgabe mit den Dateien.
4. `live_set_tags` korrigiert falsche Tags, `live_apply_release` taggt das Album aus der passenden Ausgabe.

Jeder dieser Schritte ist ein eigener Schritt für **Rückgängig**.

So sehen Sie, was passiert:

- Solange ein Programm verbunden ist, steht oben neben **Rückgängig** der Hinweis **Ferngesteuert**.
- Der Knopf eines gestarteten Schritts leuchtet kurz auf, und die Statuszeile nennt den Schritt.
- Fenster, die sich öffnen, beantworten Sie: die Vorschau beim Umbenennen, die Trefferliste, die Übersicht am Ende eines Laufs. Solange eins offen ist, startet das Programm keinen neuen Schritt.
- Jede Änderung nimmt **Rückgängig** (Strg+Z) zurück, genau wie bei einem eigenen Klick.

**Trennen** im Hinweis beendet die Verbindung. Danach nimmt PsyTags bis zum nächsten Start keine Fernsteuerung mehr an.

## Sicherheit

- Nur Programme auf diesem Rechner und unter Ihrem Benutzerkonto kommen herein. Über das Netzwerk geht nichts.
- PsyTags legt bei jedem Start einen neuen Schlüssel in seinem Einstellungsordner ab. Ohne diesen Schlüssel lehnt es jede Verbindung ab.
- Es ist immer nur ein Programm gleichzeitig verbunden.
- Die Fernsteuerung kann nur, was Sie auch im Fenster tun: Schritte starten, Tags ändern, eine Ausgabe übernehmen. Dateien löschen, Optionen ändern oder Ordner außerhalb von `--read` öffnen kann sie nicht.
- Hat das Tag-Panel ungespeicherte Eingaben, schreibt die Fernsteuerung nichts, bis Sie sie gespeichert oder verworfen haben.

## Wenn es hakt

**„PsyTags is not running“:** PsyTags starten und es erneut versuchen. Die Live-Steuerung braucht das offene Fenster.

**„PsyTags is busy“:** Ein Schritt läuft noch, die Dateien werden noch geladen, oder ein Fenster wartet auf Sie. Schließen Sie das Fenster, dann geht es weiter.

**„The user ended the remote control“:** Sie haben **Trennen** gedrückt. Nach einem Neustart von PsyTags geht es wieder.

**„Outside the allowed folders“:** Der Ordner fehlt in den `--read`-Angaben. Tragen Sie ihn im MCP-Programm nach.
