# MusicBrainz und Discogs

Von hier kommen Titel, Album, Künstler, Jahr, Label und Katalognummer.

## Automatisch

**Tags automatisch** (Strg+Shift+B) taggt das markierte Album, wenn es sicher erkannt wird. Sonst öffnet sich die Trefferliste der ersten Quelle. **Alle Alben automatisch** (Strg+Alt+B) macht das für die ganze Liste ohne Rückfragen.

Ein Release wird nur genommen, wenn:

- jeder Track des Releases seine eigene Datei findet, und zwar über den Titel, unabhängig von der Reihenfolge,
- höchstens drei Dateien übrig bleiben, und höchstens ein Viertel aller Dateien,
- die Längen nicht stark abweichen. Dateien dürfen um einige Sekunden abweichen und bleiben trotzdem derselbe Song.

Gibt es digitale Ausgaben, werden sie bevorzugt, solange **Optionen → Automatik → Tags → Digitale Ausgaben bevorzugen** eingeschaltet ist. Zusätze wie „(Deluxe Edition)“ im Album-Tag werden bei einer zweiten Suche weggelassen.

Fehlt genau der letzte Track, wird das Release genommen, wenn alles andere exakt passt. Die [Übersicht](help:summary) nennt dann den fehlenden Track. Fehlt ein Track mitten im Album, bleibt es offen.

## Reihenfolge der Quellen

Die Automatik fragt die Quellen der Reihe nach. Findet die erste ein Album nicht sicher, fragt sie die nächste. Ab Werk steht MusicBrainz oben und Discogs dahinter.

Die Reihenfolge stellen Sie unter **Optionen → Konten und Quellen → Tag-Quellen** ein: Quelle ziehen, mit den Pfeilknöpfen verschieben oder mit Alt+↑/↓. Der Schalter in der Zeile nimmt eine Quelle aus der Automatik. Schneller geht es im Schritt **Tags** oben: Das Auswahlfeld setzt die gewählte Quelle an die erste Stelle, die anderen bleiben in ihrer Reihenfolge dahinter. Die Wahl bleibt nach einem Neustart erhalten. Auch der Assistent beim ersten Start fragt danach.

Discogs braucht einen Token. Sie bekommen ihn kostenlos unter [discogs.com/settings/developers](https://www.discogs.com/settings/developers) und tragen ihn unter **Optionen → Konten und Quellen → Tag-Quellen** ein. Ein grüner Haken zeigt, dass er funktioniert. Ohne Token fragt die Automatik Discogs nicht.

Bei Discogs gelten dieselben Regeln, zusätzlich müssen alle Tracklängen bekannt sein. Von dort kommen nur Texte und nie Bilder, denn Cover sind dort meist Fotos von Nutzern. Das Cover holen die übrigen Quellen.

## Am Klang erkennen (AcoustID)

Hat ein Album keine brauchbaren Tags, etwa „Track01.flac“ in „Neuer Ordner“, oder findet die Automatik nichts Sicheres, kann PsyTags sich die Titel anhören. Aus jeder Datei entsteht auf Ihrem Rechner ein Fingerabdruck. Nur dieser geht an AcoustID, nie das Audio. AcoustID nennt die passenden Aufnahmen bei MusicBrainz und die Releases, auf denen sie stehen. Das Release mit den meisten Ihrer Titel wird dann wie jeder andere Treffer geprüft: Jede Datei muss ihren Track finden, die Längen müssen stimmen.

So erkannte Alben tragen danach dieselben Tags und MusicBrainz-IDs, als wären sie über die Tags gefunden worden. In der [Übersicht](help:summary) steht beim Ergebnis **Fingerabdruck**.

Passt kein Release, etwa bei einem Mixtape, bekommt jeder erkannte Titel einzeln Titel, Interpret und Jahr. Das Album bleibt offen; Albumname und Nummern setzen Sie selbst.

AcoustID läuft nur auf Abruf, nie von selbst in der Automatik: Ein Fingerabdruck dauert, und fehlt auf der Platte ein Titel, bleibt das Album trotzdem offen. Nach einem Lauf erkennt **Offene per Fingerabdruck erkennen** in der [Übersicht](help:summary) alle offenen Alben am Klang. Über den Rechtsklick **Per Fingerabdruck erkennen** erkennen Sie markierte Alben gezielt, egal was ihre Tags sagen.

AcoustID braucht ein kostenloses Konto. **Mit AcoustID verbinden** in den Optionen öffnet den Browser; dort melden Sie sich an und bestätigen. Danach steht dort **Verbunden mit AcoustID**.

## Von Hand

**MusicBrainz durchsuchen** (Strg+I) oder **Manuell suchen → Discogs …** im Rechtsklick-Menü öffnen das Suchformular. Danach wählen Sie aus der Trefferliste.

**Manuell suchen → Apple Music …** hilft bei Alben, die weder MusicBrainz noch Discogs kennt. Findet der Albumtitel nichts Passendes, sucht PsyTags nach einzelnen Songs und vergleicht deren Längen mit Ihren Dateien. Sie können auch die Adresse einer Albumseite von Apple Music einfügen. Von Apple kommen nur Texte, keine Cover, und die Automatik fragt Apple nie. Apple erlaubt etwa 20 Anfragen pro Minute; darüber macht PsyTags eine Pause.

**Manuell suchen → Titelliste einfügen …** ist für Alben, die keine Quelle kennt, etwa manche auf Bandcamp. Markieren Sie im Browser alles vom Titel des Albums bis zur Zeile „released …“ und fügen Sie es ein; das geht auch bei Seiten mit nur einem Song, die keine Titelliste haben. Rechts sehen Sie sofort, was PsyTags daraus liest. Nummern, Spielzeiten und Beschriftungen wie „buy track“ erkennt es selbst. Preis und Beschreibung lässt es weg. Titel, Interpret und Datum kommen von der Seite; was sie nicht nennt, ist aus den Tags vorausgefüllt. Alles lässt sich ändern. Die Titelliste allein oder eine selbst getippte Zeile wie „1. Titel 06:45“ geht auch. PsyTags ruft die Seite nicht selbst ab.

Im Fenster **Zuordnung prüfen** stehen links die Tracks der Quelle und rechts Ihre Dateien. Dateien lassen sich per Drag & Drop oder Alt+↑/↓ in die passende Zeile schieben; mehrere markierte Dateien wandern zusammen und bleiben markiert. Gelb markierte Zeilen weichen um mehr als 3 Sekunden ab. Findet jede Datei einen Track ihrer Länge, ordnet das Fenster sie gleich nach Spieldauer. Passen die Dateinamen nicht zum Inhalt, ordnet **Nach Länge zuordnen** die Dateien nach ihrer Spieldauer zu. Eine Datei, deren Titel passt, verlässt ihren Track dabei nur, wenn ein anderer deutlich besser zur Länge passt. **Nach Titel zuordnen** stellt die Zuordnung nach Titeln wieder her. Darunter steht, wie viele Dateien passen. Dateien ohne passenden Titel stehen unter den Tracks und bleiben beim Speichern unverändert; gehört eine doch zu einem Track, ziehen Sie sie in dessen Zeile oder schieben sie mit Alt+↑ in die nächste freie. Stehen dieselben Songs auf mehreren Datenträgern, etwa auf CD und DVD, bleiben die Dateien zusammen auf dem Datenträger, zu dem die meisten passen. Links wählen Sie, welche Felder geschrieben werden.

**MusicBrainz durchsuchen (Schnell)** (Strg+Shift+I) überspringt das Suchformular.

Kommentare werden beim Import gelöscht, wenn **Optionen → Automatik → Tags → Kommentare standardmäßig löschen** eingeschaltet ist (Standard: aus). Einen Kommentar, den Sie selbst ins Tag-Panel schreiben, lässt PsyTags stehen. Beim Jahr und Original-Jahr wird nur die Jahreszahl geschrieben (2026 statt 2026-10-11). Wer das volle Datum will, stellt **Optionen → Automatik → Tags → Erscheinungsdatum** auf **Volles Datum**; das gilt auch für Discogs.

## Ausgaben mit DVD

Hat eine Ausgabe neben den CDs eine DVD oder Blu-ray, zählen nur die Tracks der CDs, automatisch wie von Hand: Die Dateien eines Rips sind die CDs. Die Discnummern zählen dann ohne die DVD. Gibt es für jeden Track der Ausgabe eine Datei, bleibt die ganze Ausgabe stehen.

Sind nach den CD-Tracks noch Dateien übrig, deren Titel zu Tracks der DVD passen, werden diese DVD-Tracks mit zugeordnet; ihre Track- und Discnummern sind die der ganzen Ausgabe. Im Fenster **Zuordnung prüfen** gibt es dann **DVD-Spuren anzeigen**: Es zeigt alle Tracks der DVD, damit Sie übrige Dateien von Hand zuordnen können. Der Schalter erscheint nur, wenn mehr Dateien da sind als Tracks auf den CDs.

## Eigener MusicBrainz-Server

Wer einen eigenen MusicBrainz-Server betreibt, etwa mit [musicbrainz-docker](https://github.com/metabrainz/musicbrainz-docker), trägt seine Adresse unter **Optionen → Automatik → Tags → MusicBrainz-Server** ein, zum Beispiel `http://musicbrainz.local:5000`. Leer bleibt es bei musicbrainz.org. PsyTags fragt dann diesen Server statt musicbrainz.org, auch für die Releases nach einem Fingerabdruck.

Die Grenze von einer Anfrage pro Sekunde gilt nur für musicbrainz.org. Den eigenen Server fragt PsyTags ohne Pause und holt mehrere Ausgaben eines Albums gleichzeitig. Damit die Suche funktioniert, braucht der Server den Suchindex. Cover kommen weiter aus dem Cover Art Archive, Fingerabdrücke weiter von AcoustID.

## Wenn MusicBrainz überlastet ist

Antwortet MusicBrainz mit „HTTP 503“, fragt PsyTags erneut. Wie oft und mit welcher Pause, steht unter **Optionen → Automatik → Tags**: **Neue Versuche bei ausgelastetem Server** (Standard 6) und **Pause vor dem ersten neuen Versuch** (Standard 5 s). Die Pause wächst mit jedem Versuch um ihren Wert und wird nie länger als 60 s. Das Fortschrittsfenster zeigt den laufenden Versuch.
