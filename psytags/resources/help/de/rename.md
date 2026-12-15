# Umbenennen

Im Schritt 6 nimmt **Auswahl** die markierten Dateien und **Alle** die ganze Liste.

**Umbenennen** (Alt+1) benennt die markierten Dateien nach einem Schema, das Sie aus Bausteinen zusammenklicken. Es gibt nichts zu tippen und keine Formatsprache.

## Das Schema bauen

- **+ Baustein** öffnet die Auswahl: unter **Daten** die Werte wie Album oder Titel, unter **Trenner** Zeichen wie `–`, Klammern oder Abstand und **Neuer Ordner**.
- Ein Klick auf einen Baustein entfernt ihn, Ziehen ändert die Reihenfolge. Mit der Tastatur verschiebt Alt+Pfeiltaste den Baustein, Entf entfernt ihn.
- **Neuer Ordner** trennt den Ordnernamen vom Dateinamen.
- **Vorgabe** stellt das mitgelieferte Schema wieder her.
- **Alben mit einer CD anders benennen** gibt Alben mit einer CD eigene Bausteine, etwa ohne Disc-Nummer. Der Umschalter **Mehrere CDs** / **Eine CD** daneben wählt, welche Bausteine Sie gerade bearbeiten. Mehrere CDs hat ein Album, dessen Dateien mehrere Disc-Nummern haben oder eine Angabe wie `1/2`. Ohne Haken gilt ein Schema für alle Alben.
- Dieselben Bausteine und Ordner stellen Sie auch unter **Optionen → Automatik → Umbenennen** ein, mit erfundenen Beispielen in der Vorschau.

**So wird gespeichert** zeigt den ganzen Pfad der ersten Datei, der Dateiname ist hervorgehoben.

Fehlt ein Wert, etwa das Jahr, verschwinden auch die Klammern und Trenner darum.

Vorgegeben ist `Albuminterpret - (Jahr) - Album / Track-Disc - Interpret - Titel`, für Alben mit einer CD `Albuminterpret - (Jahr) - Album / Track - Interpret - Titel`.

## Alte Ordner

Ist **Alte Ordner und Reste wie Bilder in den Papierkorb verschieben** eingeschaltet, legt PsyTags die neuen Alben neben die alten Ordner und räumt die alten danach in den Papierkorb, sobald keine Audiodatei mehr darin liegt. Liegt ein Album in einem gleichnamigen Ordner, der sonst nichts enthält (so entpacken viele Programme ein Archiv), gilt dieser äußere Ordner als der alte Ordner. Lassen Sie das bei den ersten Versuchen aus.

Viele Netzlaufwerke haben keinen Papierkorb. Dort legt PsyTags die Reste in den Ordner `_psytags_trash` oben auf demselben Laufwerk, mit ihrem bisherigen Pfad darunter; diesen Ordner leeren Sie selbst. Dateien, die das System von sich aus anlegt, wie `.DS_Store`, `._*` und `Thumbs.db`, werden gleich gelöscht.

**CUE-Sheets an die neuen Namen anpassen und mit den Logs mitnehmen** (bei neuen Installationen an) trägt in jedem CUE-Sheet die neuen Dateinamen ein und legt es mit den Log-Dateien des Rips zu den umbenannten Dateien. Sonst ändert sich am CUE-Sheet nichts, auch nicht seine Zeichenkodierung. Logs bleiben unverändert, denn Ripper wie EAC versehen sie mit einer Prüfsumme. Haben zwei CDs gleich benannte Dateien, bekommt die zweite eine Nummer, etwa „album (2).cue“. Ist der Haken aus, gehen beide mit den übrigen Resten in den Papierkorb, wenn der Haken dafür gesetzt ist.

**Fehlende CUE-Sheets aus den Tags anlegen** (aus) schreibt für jedes umbenannte Album ohne CUE-Sheet eins, bei mehreren CDs eins je CD. Es nennt Album, Interpreten und Titel und eignet sich zum Abspielen und Brennen der Tracks. Die Pausen zwischen den Tracks der Original-CD kennt es nicht.

## Eigener Zielordner

Mit **Fertige Alben in einen eigenen Ordner verschieben** landen die umbenannten Alben nicht neben den alten Ordnern, sondern im gewählten Ordner, etwa in Ihrer Sammlung. **So wird gespeichert** zeigt dann den Zielordner. PsyTags merkt sich den Ordner, auch wenn der Haken aus ist. Die alten Ordner räumt **Alte Ordner und Reste …** genauso weg wie sonst.

## Cover als Bilddatei

Mit **Cover als Bilddatei in den Albumordner legen (cover.jpg)** legt PsyTags nach dem Umbenennen das Frontcover aus den Tags als `cover.jpg` (bei PNG-Covern `cover.png`) in jeden Albumordner. Player und Server, die Ordnerbilder lesen, finden es dort. Liegt im Ordner schon ein Bild wie `cover.jpg` oder `folder.jpg`, bleibt es unverändert. Das Cover in den Tags bleibt, wie es ist.

## Gut zu wissen

Zeichen, die in Dateinamen nicht erlaubt sind, werden ersetzt. Wird ein Pfad unter Windows zu lang, wird der Dateiname gekürzt. Unter Linux und macOS gilt die Grenze für jeden einzelnen Namen, 255 Bytes.

**Rückgängig** (Strg+Z) nimmt eine Umbenennung zurück. Was im Papierkorb liegt, holen Sie dort zurück.
