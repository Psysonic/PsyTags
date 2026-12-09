"""Setting up the tag panel: the field catalog in plain words, switching fields on and off inside
the panel, the menu of a field label, the page of an ID, and the Discogs search by address."""
import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QToolButton

from psytags import config, fieldcatalog, i18n
from psytags.config import PanelField
from psytags.websources import discogs, http

MBID = "b84ee12a-09ef-421b-82de-0441a926375b"


class Song:
    def __init__(self, path, **values):
        self.path = path
        self.values = values
        self.data = mock.MagicMock(covers=[])

    @property
    def folder(self):
        return os.path.dirname(self.path)

    def get(self, name):
        v = self.values.get(name)
        return [v] if v else []


class CatalogTests(unittest.TestCase):
    def test_every_field_is_there_once(self):
        fields = [c.field for c in fieldcatalog.CATALOG]
        self.assertEqual(len(fields), len(set(fields)))

    def test_every_text_has_english(self):
        texts = [s for c in fieldcatalog.CATALOG for s in (c.name, c.hint)] + list(fieldcatalog.GROUPS)
        self.assertEqual([t for t in texts if t not in i18n.EN], [])

    def test_the_old_label_of_the_musicbrainz_id_becomes_the_plain_name(self):
        self.assertEqual(fieldcatalog.label("MusicBrainz Album-ID", "MUSICBRAINZ_ALBUMID"), "MusicBrainz-Ausgabe")

    def test_an_own_label_stays(self):
        self.assertEqual(fieldcatalog.label("Meine ID", "MUSICBRAINZ_ALBUMID"), "Meine ID")
        self.assertEqual(fieldcatalog.label("&Titel", "TITLE"), "&Titel")

    def test_ids_lead_to_their_page(self):
        self.assertEqual(fieldcatalog.link("MUSICBRAINZ_ALBUMID", MBID), f"https://musicbrainz.org/release/{MBID}")
        self.assertEqual(fieldcatalog.link("discogs_release_id", " 16058744 "),
                         "https://www.discogs.com/release/16058744")

    def test_no_page_without_a_single_plain_id(self):
        for value in ("", "(je Datei lassen)", f"{MBID}\\\\{MBID}", "../x"):
            with self.subTest(value):
                self.assertEqual(fieldcatalog.link("MUSICBRAINZ_ALBUMID", value), "")
        self.assertEqual(fieldcatalog.link("TITLE", "abc"), "")

    def test_the_search_finds_by_plain_word_and_leaves_out_what_is_there(self):
        found = fieldcatalog.grouped("discogs", hidden={"DISCOGS_RELEASE_ID"})
        self.assertEqual(found, [])
        found = fieldcatalog.grouped("platte")
        fields = [c.field for _group, items in found for c in items]
        self.assertIn("MUSICBRAINZ_ALBUMID", fields)
        self.assertIn("DISCOGS_RELEASE_ID", fields)
        self.assertNotIn("TITLE", fields)

    def test_the_search_also_finds_the_translated_name(self):
        fields = [c.field for _g, items in fieldcatalog.grouped("lyricist", translate=i18n.EN.get) for c in items]
        self.assertEqual(fields, ["LYRICIST"])

    def test_the_default_panel_has_both_ids(self):
        values = [f.value for f in config.DEFAULT_PANEL]
        self.assertIn("MUSICBRAINZ_ALBUMID", values)
        self.assertIn("DISCOGS_RELEASE_ID", values)


class DiscogsAddressTests(unittest.TestCase):
    RELEASE = {"id": 16058744, "title": "Album", "year": 2001, "country": "Germany",
               "artists": [{"name": "Band (2)", "join": ""}], "formats": [{"name": "CD"}],
               "labels": [{"name": "Label*", "catno": "LBL 001"}],
               "tracklist": [{"type_": "heading", "title": "A"}, {"type_": "track", "title": "One"},
                             {"type_": "track", "title": "Two"}]}

    def _search(self, values, *pages):
        http._cache.clear()
        answers = [json.dumps(p) for p in pages]
        with mock.patch.object(http, "fetch", side_effect=lambda *a, **k: answers.pop(0)) as fetch, \
                mock.patch.object(discogs, "_polite", lambda call: call()):
            rows = discogs.Source("t").search(values)
        return rows, [c[0][0] for c in fetch.call_args_list]

    def test_addresses_of_pages(self):
        cases = {"https://www.discogs.com/release/16058744-Band-Album": ("release", "16058744"),
                 "discogs.com/de/release/7": ("release", "7"),
                 "https://www.discogs.com/pt-BR/master/55-Band-Album": ("master", "55"),
                 "https://www.discogs.com/artist/1-Band": None, "Album": None, "": None}
        for address, page in cases.items():
            with self.subTest(address):
                self.assertEqual(discogs.page_of(address), page)

    def test_a_release_page_gives_that_release(self):
        rows, urls = self._search(["Wird", "ignoriert", "https://www.discogs.com/release/16058744"], self.RELEASE)
        self.assertEqual(urls, [f"{discogs.API}/releases/16058744"])
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["_url"], row["Artist"], row["Album"], row["Tracks"], row["Year"]),
                         ("16058744", "Band", "Album", "2", "2001"))
        self.assertEqual((row["Format"], row["Publisher"], row["CatNo"]), ("CD", "Label", "LBL 001"))

    def test_a_master_page_gives_its_releases(self):
        master = {"artists": [{"name": "Band", "join": ""}]}
        versions = {"versions": [{"id": 1, "title": "Album", "released": "1999-05-01", "country": "UK",
                                  "format": "CD, Album", "label": "Label", "catno": "A1"},
                                 {"id": 2, "title": "Album", "released": "2010", "format": "Vinyl"}]}
        rows, urls = self._search(["", "", "https://www.discogs.com/master/55"], master, versions)
        self.assertEqual(urls[0], f"{discogs.API}/masters/55")
        self.assertIn("/masters/55/versions", urls[1])
        self.assertEqual([(r["_url"], r["Artist"], r["Year"]) for r in rows], [("1", "Band", "1999"), ("2", "Band", "2010")])

    def test_another_address_finds_nothing_and_asks_nobody(self):
        rows, urls = self._search(["", "", "https://example.org/release/1"])
        self.assertEqual((rows, urls), ([], []))


class _App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])


class SearchFormTests(_App):
    def test_discogs_also_takes_an_address(self):
        from psytags.ui.dialogs.tagsources import SearchDialog
        d = SearchDialog(discogs.Source("t"), ["Album", "Band"])
        self.addCleanup(d.deleteLater)
        self.assertIsNotNone(d.address)
        with mock.patch.object(config, "settings", return_value=mock.MagicMock(value=lambda *a, **k: [])):
            self.assertEqual(d.values(), ["Album", "Band"])          # empty: as before
            d.address.setText(" https://www.discogs.com/release/7 ")
            self.assertEqual(d.values(), ["Album", "Band", "https://www.discogs.com/release/7"])

    def test_musicbrainz_has_no_address_field(self):
        from psytags.ui.dialogs.tagsources import SearchDialog
        from psytags.websources import musicbrainz
        d = SearchDialog(musicbrainz.Source(), ["Album", "Band"])
        self.addCleanup(d.deleteLater)
        self.assertIsNone(d.address)


class CustomizerTests(_App):
    def setUp(self):
        from psytags.ui.panelcustomize import PanelCustomizer
        self.fields = [PanelField("&Titel", "TITLE"), PanelField("Komponist", "COMPOSER"),
                       PanelField("MusicBrainz Album-ID", "MUSICBRAINZ_ALBUMID")]
        self.editor = PanelCustomizer(self.fields, [PanelField("&Titel", "TITLE")])
        self.addCleanup(self.editor.deleteLater)
        self.view = self.editor.sources.view

    def test_the_list_shows_plain_names(self):
        self.assertEqual([self.view.item(i).text() for i in range(self.view.count())],
                         ["Titel", "Komponist", "MusicBrainz-Ausgabe"])

    def test_a_switch_hides_a_field_and_keeps_it(self):
        self.view.item(2).setCheckState(Qt.CheckState.Unchecked)
        result = self.editor.result()
        self.assertEqual([(f.value, f.enabled) for f in result],
                         [("TITLE", True), ("COMPOSER", True), ("MUSICBRAINZ_ALBUMID", False)])

    def test_moving_changes_the_order(self):
        self.view.setCurrentRow(1)
        self.editor.sources.move(-1)
        self.assertEqual([f.value for f in self.editor.result()], ["COMPOSER", "TITLE", "MUSICBRAINZ_ALBUMID"])
        self.view.item(0).setCheckState(Qt.CheckState.Unchecked)       # the switch follows its field
        self.assertEqual([f.enabled for f in self.editor.result()], [False, True, True])

    def test_a_catalog_field_comes_at_the_end_with_its_plain_name(self):
        self.editor.add("DISCOGS_RELEASE_ID")
        last = self.editor.result()[-1]
        self.assertEqual((last.name, last.value, last.enabled, last.version), ("Discogs-Ausgabe", "DISCOGS_RELEASE_ID",
                                                                              True, 1))
        self.assertEqual(self.editor.announcement, "Discogs-Ausgabe hinzugefügt")
        self.editor.add("DISCOGS_RELEASE_ID")                         # twice is once
        self.assertEqual(len(self.editor.result()), 4)

    def test_the_catalog_offers_only_fields_not_in_the_panel(self):
        def offered():
            c = self.editor.catalog
            return [c.item(i).data(Qt.ItemDataRole.UserRole) for i in range(c.count())
                    if c.item(i).flags() & Qt.ItemFlag.ItemIsEnabled]
        self.assertNotIn("COMPOSER", offered())
        self.assertIn("LYRICIST", offered())
        self.editor.search.setText("discogs")
        self.assertEqual(offered(), ["DISCOGS_RELEASE_ID"])
        self.editor.search.returnPressed.emit()                       # Enter takes the first hit
        self.assertEqual(self.editor.result()[-1].value, "DISCOGS_RELEASE_ID")
        self.assertEqual(offered(), [])

    def test_default_brings_back_the_fields_of_the_installation(self):
        self.editor.reset()
        self.assertEqual([f.value for f in self.editor.result()], ["TITLE"])

    def test_done_hands_over_the_fields(self):
        got = []
        self.editor.finished.connect(got.append)
        self.editor.done.click()
        self.assertEqual([f.value for f in got[0]], ["TITLE", "COMPOSER", "MUSICBRAINZ_ALBUMID"])


class PanelTests(_App):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.makedirs(os.path.join(folder.name, "data"))
        patcher = mock.patch.object(config, "config_dir", lambda: folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        from psytags.ui.mainwindow import MainWindow
        self.window = MainWindow()
        self.window._autosave.stop()
        self.addCleanup(self.window.deleteLater)
        self.panel = self.window.panel

    def _label(self, text):
        return next(w for w in self.panel.inner.findChildren(QLabel) if w.text() == text)

    def _menu_of(self, text):
        class Menu(QMenu):                       # the real one would wait for a click
            def exec(self, *_a):
                return None
        with mock.patch("psytags.ui.tagpanel.QMenu", Menu):
            self._label(text).customContextMenuRequested.emit(QPoint(1, 1))
        return [a.text() for a in self.panel.last_menu.actions() if not a.isSeparator()], self.panel.last_menu

    def test_the_label_tells_what_the_field_holds(self):
        self.assertIn("Die genaue CD oder Platte auf MusicBrainz", self._label("MusicBrainz-Ausgabe").toolTip())

    def test_a_label_menu_hides_the_field(self):
        texts, menu = self._menu_of("Komponist")
        self.assertEqual(texts, ["„Komponist“ ausblenden", "Feld hinzufügen …", "Tag-Panel anpassen…"])
        menu.actions()[0].trigger()
        self.assertNotIn("COMPOSER", self.panel.combos)
        stored = {f.value: f.enabled for f in config.load_panel()}
        self.assertFalse(stored["COMPOSER"])
        self.assertTrue(stored["TITLE"])

    def test_genres_cannot_be_hidden(self):
        texts, _menu = self._menu_of("Genres")
        self.assertEqual(texts, ["Feld hinzufügen …", "Tag-Panel anpassen…"])

    def test_the_menu_opens_the_set_up_in_the_panel(self):
        _texts, menu = self._menu_of("Komponist")
        menu.actions()[1].trigger()
        self.assertTrue(self.panel.customizing)
        self.assertEqual(self.window.panel_title.text(), "Tag-Panel anpassen")

    def test_done_saves_and_shows_the_fields_again(self):
        self.window.customize_panel()
        editor = self.panel.editor
        editor.add("LYRICIST")
        editor.done.click()
        self.assertFalse(self.panel.customizing)
        self.assertIs(self.panel.scroll.widget(), self.panel.inner)
        self.assertIn("LYRICIST", self.panel.combos)
        self.assertEqual(self.window.panel_title.text(), "Tag-Panel")
        values = [f.value for f in config.load_panel() if f.value != "GENRE"]
        self.assertEqual(values[-1], "LYRICIST")
        self.assertEqual(sum(f.value == "GENRE" for f in config.load_panel()), 1)   # kept, once

    def test_typed_text_is_asked_for_before_the_set_up(self):
        self.panel.load([Song("/m/a/01.mp3", TITLE="One")])
        self.panel.combos["TITLE"].lineEdit().setText("Neu")
        self.panel.combos["TITLE"].dirty = True
        with mock.patch.object(self.window, "_save_or_drop", return_value=False) as ask:
            self.window.customize_panel()
        ask.assert_called_once()
        self.assertFalse(self.panel.customizing)

    def _link(self, field):
        return self.panel.links[field][0]

    def test_an_id_opens_its_page(self):
        self.panel.load([Song("/m/a/01.mp3", MUSICBRAINZ_ALBUMID=MBID)])
        button = self._link("MUSICBRAINZ_ALBUMID")
        self.assertIsInstance(button, QToolButton)
        self.assertTrue(button.isEnabled())
        self.assertFalse(self._link("DISCOGS_RELEASE_ID").isEnabled())
        with mock.patch("PySide6.QtGui.QDesktopServices.openUrl") as open_url:
            button.click()
        self.assertEqual(open_url.call_args[0][0].toString(), f"https://musicbrainz.org/release/{MBID}")

    def test_different_ids_open_nothing(self):
        self.panel.load([Song("/m/a/01.mp3", MUSICBRAINZ_ALBUMID=MBID),
                         Song("/m/b/01.mp3", MUSICBRAINZ_ALBUMID="other-id")])
        self.assertFalse(self._link("MUSICBRAINZ_ALBUMID").isEnabled())

    def test_a_typed_id_opens_its_page(self):
        self.panel.load([Song("/m/a/01.mp3")])
        self.panel.combos["DISCOGS_RELEASE_ID"].setEditText("16058744")
        self.assertTrue(self._link("DISCOGS_RELEASE_ID").isEnabled())


class OldPanelTests(_App):
    def test_a_stored_panel_with_the_old_label_shows_the_plain_name(self):
        from psytags.ui.tagpanel import TagPanel
        panel = TagPanel()
        self.addCleanup(panel.deleteLater)
        panel.build([PanelField("MusicBrainz Album-ID", "MUSICBRAINZ_ALBUMID")], {})
        labels = [w.text() for w in panel.inner.findChildren(QLabel) if w.objectName() == "FieldLabel"]
        self.assertIn("MusicBrainz-Ausgabe", labels)


if __name__ == "__main__":
    unittest.main()
