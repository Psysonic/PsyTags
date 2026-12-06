# Optionen

**Optionen** (Strg+O) hat vier Seiten, oben wählen Sie sie als Karten. Der **Einrichtungs-Assistent** aus dem Menü ≡ führt Schritt für Schritt durch das Wichtigste und lässt sich jederzeit wieder öffnen.

**Automatik** zeigt die Schritte von **Alle Alben automatisch** in ihrer Reihenfolge. Jeder Schritt außer Tags hat einen Schalter; was ausgeschaltet ist, lässt der Lauf weg. Nummern und Cover gelten auch nach einer manuellen Suche.

| Schritt | Was Sie einstellen |
|---|---|
| 1 Moods | Ob der Lauf zuerst die Moods analysiert, wie viele ein Song bekommt |
| 2 Tags | Die Reihenfolge der Quellen mit Knopf zum Ändern; ob Kommentare beim Import gelöscht werden (Standard: aus), nur das Jahr oder das volle Erscheinungsdatum, ob digitale Ausgaben bevorzugt werden |
| 3 Nummern | Ob Track- und Discnummern geschrieben werden, ihr Format |
| 4 Cover | Ob Cover geholt werden, Quellen und ihre Reihenfolge, ob vorhandene Cover ersetzt werden, Mindestgröße |
| 5 Genres | Last.fm ein oder aus |

| Seite | Was Sie einstellen |
|---|---|
| Konten und Quellen | Reihenfolge der Tag-Quellen, Discogs-Token, Last.fm-API-Key, [Cover-Plugins](help:plugins) |
| Dateien | ID3-Version für MP3, zusätzliches ID3v1, Unterordner einlesen, automatisch speichern beim Wechsel der Auswahl, Änderungsdatum der Dateien nicht anfassen |
| Programm | Sprache und Design, sie gelten sofort; Updates |

Ist **Vorhandene Cover ersetzen** aus, behalten Alben, die schon ein Cover haben, ihr Cover. Ein Cover, das Sie von Hand holen, ersetzt das alte immer.

Hinter dem Last.fm- und dem Discogs-Feld zeigt ein grüner Haken, dass der Server den Schlüssel annimmt. Ein rotes Kreuz heißt: nicht angenommen, oder der Server ist gerade nicht erreichbar.

**Einstellungsordner öffnen** im Menü ≡ zeigt, wo PsyTags seine Einstellungen speichert.

## Updates

PsyTags fragt beim Start höchstens einmal am Tag bei GitHub nach einer neuen Version; Entwürfe und Vorabversionen zählen nicht. Gibt es eine, zeigt ein Fenster, was neu ist. **Jetzt aktualisieren** lädt die Datei, vergleicht sie mit der Prüfsumme, die GitHub zum Release nennt, und startet PsyTags danach neu; ungespeicherte Tags werden vorher abgefragt. Unter Windows installiert sich das Setup ohne Fenster, unter macOS ersetzt sich PsyTags an seinem Ort, ein AppImage ersetzt seine Datei. Pakete (deb, rpm) aktualisiert die Paketverwaltung, das Fenster zeigt dafür den Weg zum Release.

**Version überspringen** meldet genau diese Version nicht mehr, **Später** fragt am nächsten Tag wieder. Ohne Internet bleibt PsyTags still. Unter Optionen → Programm lässt sich die Suche beim Start abschalten; **Jetzt suchen** dort und **Nach Updates suchen…** im Menü ≡ fragen sofort.

Nach einem Update steht oben rechts der Hinweis **Neu in …**. Ein Klick öffnet **Was ist neu** mit zwei Reitern: **Highlights** erklärt in Alltagssprache, was die Version bringt, **Changelog** listet die technischen Änderungen auf Englisch. × blendet den Hinweis für diese Version aus. **Was ist neu…** im Menü ≡ öffnet das Fenster jederzeit, unter Optionen → Programm lässt sich der Hinweis abschalten.
