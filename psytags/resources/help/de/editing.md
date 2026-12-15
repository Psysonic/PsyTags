# Tags von Hand ändern

## Die Dateiliste

- **Ordner öffnen** (Strg+D) ersetzt die Liste, **Ordner hinzufügen** (Strg+H) ergänzt sie, **Aktualisieren** (F5) liest neu ein.
- Das Suchfeld (Strg+F) filtert in allen Spalten.
- Ein Klick auf die Zeile über einem Album markiert das ganze Album. Mit gedrückter Strg-Taste kommt es zur Auswahl dazu, ein zweiter Strg-Klick nimmt es wieder heraus. Ein Rechtsklick dort markiert das Album und öffnet gleich das Menü; schon markierte Alben bleiben markiert.
- Ein Rechtsklick auf die Spaltenköpfe blendet Spalten ein und aus. **Spalten anpassen…** im selben Menü legt sie genauer fest.
- **Abspielen** (F4) startet die markierten Dateien.
- **Entf** nimmt Dateien nur aus der Liste. Auf der Festplatte bleiben sie.

## Mit der Tastatur durch die Liste

- **Pfeil runter** und **Pfeil hoch** springen von Album zu Album und markieren jeweils das ganze Album. Rechts sehen Sie sofort Cover und Felder, etwa um vor dem Umbenennen jedes Cover zu prüfen. Ist ein einzelner Track markiert, geht es zum nächsten Album bzw. zurück zum Kopf des eigenen.
- **Strg+Pfeil runter** und **Strg+Pfeil hoch** gehen Track für Track, auch über die Grenze zum nächsten Album. Von einem markierten Album aus führt Strg+Pfeil runter zu seinem ersten Track, Strg+Pfeil hoch zum letzten Track des Albums davor.
- Mit **Umschalt** und den Pfeilen erweitern Sie die Markierung wie gewohnt.

## Alben zusammenlegen

Liegen die CDs eines Albums in eigenen Ordnern, zeigt die Liste sie als getrennte Alben. So legen Sie sie zusammen:

1. Ziehen Sie das zweite Album an seiner Kopfzeile auf das erste. Oder markieren Sie beide und wählen **Zu einem Album zusammenlegen** (Strg+J) im Rechtsklick-Menü.
2. Das gezogene Album wird die nächste CD und übernimmt Albumname, Albuminterpret und Jahr. Über jeder CD steht eine Zeile mit ihrer Nummer und ihrem Ordner.
3. Taggen Sie das Album danach wie gewohnt, etwa über MusicBrainz. Beim Umbenennen landen alle CDs in einem Ordner.

Einzelne Dateien lassen sich genauso auf ein Album ziehen. Dann fragt PsyTags, ob sie eine eigene CD werden oder an die letzte CD angehängt werden. **Album trennen** im Rechtsklick-Menü hebt das Zusammenlegen auf, Strg+Z nimmt es zurück.

## Bibliothek aufräumen

Manche Tagger legen die Ordner nach dem Interpreten jedes einzelnen Titels an. Dann liegt ein Album verteilt unter „Band“, „Band feat. Gast“ und „Band with Gast“, obwohl die Tags stimmen. **Bibliothek aufräumen…** im App-Menü findet solche Alben und führt sie zusammen, ohne eine Tag-Quelle zu fragen:

1. Wählen Sie den Bibliotheksordner und dann **Suchen**. PsyTags liest nur die Tags.
2. Unter **Tags gleich, nur verteilt** stehen die Alben, die sich gefahrlos zusammenführen lassen. Aufgeklappt zeigt jedes seine Ordner und das Ziel: den Ordner mit den meisten Titeln.
3. **Zusammenführen** verschiebt die Titel dorthin. Die alten Ordner gehen mit allem, was noch darin liegt, in den Papierkorb, leere Interpreten-Ordner darüber werden entfernt.
4. Die zusammengeführten Alben stehen danach markiert in der Dateiliste. Prüfen Sie sie dort; Strg+Z schiebt die Titel zurück.

Unter **Ähnlich, Tags weichen ab** stehen Alben, deren Teile sich etwa im Jahr oder in einem Zusatz wie „(Deluxe)“ unterscheiden, und doppelte Kopien. Sie werden nie von selbst verschoben. **In die Liste laden** legt die Teile in der Dateiliste als ein Album zusammen; taggen Sie es dann wie gewohnt und benennen es um.

## Das Tag-Panel

Rechts stehen die Felder der markierten Dateien. Sind mehrere Dateien markiert und die Werte verschieden, steht das im Feld, und eine Änderung gilt für alle markierten. Ein Klick in ein Feld markiert seinen ganzen Inhalt, sodass Sie ihn gleich überschreiben. **Tag speichern** (Strg+S) schreibt sie. Das Panel blenden Sie mit Strg+Q aus und ein.

Die Felder richten Sie im Panel selbst ein: der Knopf oben rechts, **Tag-Panel anpassen…** im Menü ≡ oder ein Rechtsklick auf einen Feldnamen. Dort ziehen Sie die Felder in eine neue Reihenfolge, schalten sie mit dem Schalter ein und aus und holen unter **Feld hinzufügen** weitere aus einer Liste mit verständlichen Namen, etwa **MusicBrainz-Ausgabe** oder **Discogs-Ausgabe**. **Fertig** übernimmt alles. Ein Rechtsklick auf einen Feldnamen blendet das Feld auch sofort aus. Bei den Kennungen von MusicBrainz und Discogs öffnet der Knopf neben dem Feld die Seite im Browser. Eigene Namen, Breiten und Formeln wie in Mp3tag gibt es unter **Erweitert …**.

Den **Albumtyp** wählen Sie aus einer Liste: einen Haupttyp wie Album oder EP und beliebig viele Zusätze wie Compilation oder Live. Jeder Typ steht als Baustein im Feld, das × entfernt ihn. Die Liste enthält die Typen von MusicBrainz; in der Datei stehen sie mit Komma getrennt, etwa „Album, Compilation“. Ein gelber Baustein ist kein Typ von MusicBrainz, meist ein Tippfehler. Mit der Tastatur öffnet ↓ die Liste, ←/→ wechseln zwischen den Bausteinen, Entf entfernt einen.

Unten im Panel zeigt der Kasten **Aktivität**, was gerade läuft, mit Fortschritt und den letzten drei Meldungen. Unter **Erweitert …** lässt er sich abschalten; dann stehen die Meldungen wie früher unten in der Statusleiste.

**Alle Felder** (Alt+T) zeigt alle Felder einer Datei, auch seltene.

## Kopieren und Rückgängig

Strg+C und Strg+V kopieren den Tag einer Datei oder markierten Text. **Tag entfernen** (Strg+R) löscht den Tag der markierten Dateien.

**Rückgängig** (Strg+Z) und **Wiederholen** (Strg+Y) gelten für Tags und Umbenennungen, solange das Programm läuft.
