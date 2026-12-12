# Die Übersicht

| Hier landen alle Korrekturen nach einem automatischen Lauf. |
|---|

Die Übersicht öffnet sich am Ende des Laufs von selbst. Mit dem Knopf **Übersicht** oben holen Sie sie jederzeit zurück, solange das Programm läuft. Sie zeigt immer den letzten Lauf.

Alles, was noch Arbeit braucht, steht oben: zuerst offene Alben, dann Alben mit übrigen Dateien, dann Alben von Discogs, dann Alben mit fehlendem Cover oder fehlenden Genres. Fertige Alben folgen darunter.

Ein Klick auf den Albumnamen führt zu diesem Album in der Liste des Hauptfensters, ein Klick auf eine übrige Datei zu genau dieser Datei. Die Übersicht schließt sich dabei; der Knopf **Übersicht** holt sie zurück.

## Was die Spalten bedeuten

| Spalte | Bedeutung |
|---|---|
| Album | Künstler und Album |
| Ergebnis | **Erledigt** oder **Offen**; **Prüfen · 2 übrig**, gelb hinterlegt, wenn noch Dateien ohne Track im Album liegen; **Erledigt · Discogs**, gelb hinterlegt, wenn Discogs eingesprungen ist; **· Fingerabdruck**, wenn das Album am Klang erkannt wurde ([AcoustID](help:sources)) |
| Cover, Genres | ☒ hat geklappt, ☐ hat nicht geklappt, – ist nicht gelaufen. Der Tooltip nennt den Grund. |
| Details | Das gewählte Release und Hinweise, etwa „Von Discogs“ oder „Letzter Track fehlt“, bei offenen Alben der Grund |

## Was Sie hier korrigieren

**Offene Alben:** Der Knopf **Bearbeiten** öffnet die Trefferliste von MusicBrainz, darüber steht, warum das Album offen blieb. Sie wählen selbst und passen die Zuordnung an. Danach steht dort „Manuell getaggt“.

Findet MusicBrainz nichts, lohnt es sich, im Suchformular mit dem Albumtitel zu spielen: das letzte Wort oder einen Zusatz wie „Remastered“ weglassen und prüfen, ob Titel und Interpret richtig geschrieben sind. Ein einziger Tippfehler im Album-Tag reicht, dass die Datenbank nichts findet.

Hilft das nicht, markieren Sie das Album in der Liste und suchen über **Manuell suchen → Discogs …** im Rechtsklick-Menü von Hand.

Hat die zweite Quelle ein Album getaggt, weil die erste nichts Sicheres fand, bietet die Zeile **… erneut versuchen** mit dem Namen der ersten Quelle an, etwa **MusicBrainz erneut versuchen**. Das öffnet die Suche bei der ersten Quelle; nach dem Speichern zeigt die Zeile das neue Ergebnis. Das gilt für jede manuelle Suche: Ein Album aus dem letzten Lauf, das Sie von Hand taggen, steht danach als erledigt in der Übersicht, egal wo Sie die Suche gestartet haben.

**Cover oder Genres fehlen:** Der Knopf **Nachholen** fragt noch einmal nach. Beim Cover können Sie dabei aus der Trefferliste wählen, wenn kein Treffer sicher ist. Ein Cover, das Sie auf anderem Weg gesetzt haben, erkennt die Übersicht beim nächsten Öffnen.

**Offene Alben am Klang erkennen:** Ist AcoustID verbunden, erkennt **Offene per Fingerabdruck erkennen** alle offenen Alben am Klang ([AcoustID](help:sources)). Die Zahl im Knopf nennt, wie viele es sind; Alben, die schon am Klang versucht wurden, zählen nicht mit.

**Dateien ohne Track:** Hat das Release zu einer Datei keinen Track, etwa bei einem Bonus-Track oder einer doppelten Datei, gilt das Album noch nicht als erledigt: Es steht als **Prüfen** oben, die Dateien hängen darunter und sind schon angehakt. **Alle anhaken** hakt alle Dateien des Albums an oder ab. Nehmen Sie den Haken bei allem heraus, was bleiben soll, und drücken Sie **In den Papierkorb**; danach ist das Album erledigt. Dazu kommen bis zu drei Dateien im Ordner eines erledigten Albums, die keinen Treffer bekamen, etwa ein Bonus-Track mit anderem Album-Tag: Sie gehören zu diesem Album und bleiben nicht unbemerkt neben dem umbenannten Ordner stehen.

## Warum ein Album offen bleibt

| Meldung | Bedeutung | Was hilft |
|---|---|---|
| Titel passt nicht: „A“ statt „B“ | Ein Titel Ihrer Datei findet keinen Track im Release. | Prüfen, ob es wirklich dasselbe Album ist, dann von Hand wählen. |
| 12 Tracks / 10 Dateien | Das Release hat eine andere Trackzahl als der Ordner. | Oft fehlen Songs. Von Hand zuordnen oder das Album offen lassen. |
| Länge weicht 45 s ab: Titel | Ein Song ist deutlich länger oder kürzer. | Kann eine andere Version sein. Von Hand prüfen. |
| Keine Länge in der Quelle: Titel | Eine Live-Ausgabe, deren Albumtag nicht „Live“ sagt, hat in der Datenbank keine Länge, und es liegen mehr Dateien im Ordner als Tracks. Ohne Längen übernimmt PsyTags eine solche Ausgabe nur, wenn jeder Titel passt und keine Datei übrig bleibt. | Von Hand prüfen und mit „Bearbeiten“ übernehmen. |
| Titel nicht eindeutig: Titel | Ein Titel kommt doppelt vor und die Längen helfen nicht. | Von Hand zuordnen. |
| Mehrere Ausgaben mit verschiedenen Tracklisten | Mehrere Editionen passen gleich gut. | Die gewünschte Edition von Hand wählen. |
| Keine passende Ausgabe gefunden | Die Datenbank kennt das Album nicht. | Album-Tag prüfen, Discogs versuchen, sonst von Hand taggen. |
| Kein Album-Tag | Die Dateien haben keinen Album-Namen. | Album im Tag-Panel eintragen und erneut starten. |

Offene Alben sind kein Fehler. Selbst getaggte Downloads, Promos und seltene Pressungen stehen oft in keiner Datenbank.

## Danach

Sind die offenen Alben erledigt, geht es mit [Umbenennen](help:rename) weiter.
