# Fehlersuche

Warum einzelne Alben offen bleiben, steht unter [Die Übersicht](help:summary).

## Ablauf

| Problem | Was hilft |
|---|---|
| Etwas sieht nach dem Lauf falsch aus | **Rückgängig** (Strg+Z), solange das Programm läuft. Arbeiten Sie zuerst an [Kopien](help:start). |
| Der Lauf ist langsam | musicbrainz.org erlaubt nur eine Anfrage pro Sekunde (ein [eigener Server](help:sources) nicht), die Mood-Analyse hört jeden Song an. Bei vielen Alben dauert das. |
| „Alle Alben dieser Liste sind schon erledigt“ | Erledigte Alben laufen in dieser Sitzung nicht noch einmal. Laden Sie den Ordner neu oder arbeiten Sie einzelne Schritte von Hand ab. |
| Die Übersicht ist leer | Sie zeigt den letzten automatischen Lauf dieser Sitzung. Nach einem Neustart gibt es noch keinen. |

## Dateien

| Problem | Was hilft |
|---|---|
| Schreibfehler | Die Datei ist schreibgeschützt oder von einem Player geöffnet. Schließen Sie den Player und versuchen Sie es erneut. |
| „Das Laufwerk antwortet nicht“ in der Statusleiste | Ein Netzlaufwerk lässt eine Datei warten. PsyTags bleibt bedienbar: Nur die Songs, die gerade geschrieben werden, warten; andere Alben lassen sich bearbeiten und speichern. **Abbrechen** in der Statusleiste hört nach den Dateien auf, die gerade bearbeitet werden; die wartende Datei wird vielleicht später noch geschrieben. |
| Eine Datei lässt sich nicht lesen oder taggen | Sie ist wahrscheinlich beschädigt. Prüfen Sie, ob sie sich abspielen lässt. |
| „Die Datei enthält keinen Ton“ | Sie ist leer oder besteht nur aus Tags, meist nach einem abgebrochenen Kopiervorgang. In der Liste steht sie rot, und PsyTags schreibt nichts hinein. Holen Sie den Song neu. |
| Songs fehlen im Album | Das kann PsyTags nicht ergänzen. Das Album bleibt offen, außer es fehlt nur der letzte Track. |
| Nach dem Umbenennen fehlen Bilder oder Cue-Dateien | Sie liegen im Papierkorb, wenn das Aufräumen alter Ordner eingeschaltet war. Hat das Laufwerk keinen Papierkorb, wie viele Netzlaufwerke, liegen sie im Ordner `_psytags_trash` oben auf diesem Laufwerk. |

## Moods

| Problem | Was hilft |
|---|---|
| ffmpeg wird nicht gefunden | In den Paketen für Windows und macOS und im AppImage ist es dabei, laden Sie PsyTags dann neu herunter. Läuft PsyTags unter Linux anders, installieren Sie es über die Paketverwaltung und starten PsyTags neu. |
| Die Modelle laden nicht | Internetverbindung prüfen und den **Einrichtungs-Assistenten** im Menü ≡ erneut öffnen. |
| Die Moods wirken falsch | Unter **Optionen → Automatik → Moods** eine andere Menge wählen und neu analysieren. |

## Dienste

| Problem | Was hilft |
|---|---|
| Rotes Kreuz hinter einem Schlüssel | Schlüssel prüfen, auch auf Leerzeichen. Tritt es plötzlich auf, ist vielleicht nur der Dienst nicht erreichbar. |
| „Discogs lehnt den Token ab“ | Unter discogs.com/settings/developers einen neuen Token erzeugen und unter **Optionen → Konten und Quellen → Discogs** eintragen. |
| Discogs steht ausgegraut im Menü | Es ist noch kein Token eingetragen. |
| MusicBrainz ist ausgelastet | PsyTags versucht es selbst noch einmal. Bleibt es dabei, später erneut starten. |
| Kein Cover | Das Cover Art Archive braucht eine MusicBrainz-ID. Fügen Sie weitere Quellen mit [Cover-Plugins](help:plugins) hinzu. |
| Cover zu klein | Die [Mindestgröße](help:covers) senken oder eine andere Quelle verwenden. |
| Keine Genres | Last.fm kennt das Album nicht, oder der Schritt Genres ist unter **Optionen → Automatik** aus. Ein selbst gebautes PsyTags braucht einen eigenen API-Key. |

## Protokoll

PsyTags schreibt Fehler und Abstürze in den Einstellungsordner: `psytags.log` (wird bei 1 MB weitergeschoben, drei ältere bleiben) und `psytags-crash.log`. Der Ordner ist unter Windows `%LOCALAPPDATA%\psytags`, unter Linux `~/.config/psytags` und unter macOS `~/Library/Preferences/psytags`. Hängen Sie die Dateien an, wenn Sie einen Fehler melden. Sie nennen Ordner, Dateien und Alben; sehen Sie sie vorher durch. PsyTags verschickt sie nicht. Einträge in `psytags-crash.log` bedeuten unter Windows nicht immer einen Absturz. Adressen stehen darin ohne ihren Teil nach dem `?`, denn dort kann ein Schlüssel stehen.
