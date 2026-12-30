import os
import unittest
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from psytags import tracklist
from psytags.websources import albumauto


def read(text):
    return [(line.title, line.length) for line in tracklist.parse(text)]


class ParseTests(unittest.TestCase):
    WANTED = [("Morning Light", "06:36"), ("Evening Rain", "06:27")]

    def test_the_shapes_a_browser_copies(self):
        for text in ("1. Morning Light 06:36\n2. Evening Rain 06:27",
                     "1.\nMorning Light 06:36\n2.\nEvening Rain 06:27",
                     "1.\t\nMorning Light\n06:36\nbuy track\n\n2.\t\nEvening Rain\n06:27\nlyrics\nbuy track",
                     "1.\tMorning Light 06:36 lyrics buy track\n2.\tEvening Rain 06:27 info",
                     "01 - Morning Light (06:36)\n02 - Evening Rain [06:27]",
                     "Morning Light - 06:36\nEvening Rain - 06:27",
                     "Morning Light 06:36\r\nEvening Rain 06:27\r\n"):
            with self.subTest(text):
                self.assertEqual(read(text), self.WANTED)

    def test_lines_around_a_numbered_list_are_no_tracks(self):
        self.assertEqual(read("Test Album\n1. A 1:00\n2. B 2:00\n3. C 3:00\nreleased August 15, 2014"),
                         [("A", "1:00"), ("B", "2:00"), ("C", "3:00")])

    def test_a_number_that_belongs_to_the_title_stays(self):
        self.assertEqual(read("99 Balloons 3:00\nOther Song 2:00"), [("99 Balloons", "3:00"), ("Other Song", "2:00")])

    def test_a_title_that_is_only_a_number(self):
        self.assertEqual(read("1.\n303\n6:00\n2.\nInfo\n7:00"), [("303", "6:00"), ("Info", "7:00")])

    def test_numbers_from_one_again_start_a_disc(self):
        self.assertEqual([(line.disc, line.title) for line in tracklist.parse("1. A\n2. B\n1. C\n2. D")],
                         [(1, "A"), (1, "B"), (2, "C"), (2, "D")])

    def test_nothing_gives_nothing(self):
        self.assertEqual(tracklist.parse(" \n\n"), [])

    def test_artists_only_when_every_line_has_one(self):
        both = tracklist.parse("1. Ann - One 3:00\n2. Bob – Two - Remix 4:00")
        self.assertTrue(tracklist.names_artists(both))
        self.assertEqual([(line.artist, line.title) for line in tracklist.split_artists(both)],
                         [("Ann", "One"), ("Bob", "Two - Remix")])
        self.assertFalse(tracklist.names_artists(tracklist.parse("1. Ann - One\n2. Two")))


SONG = """Long Song
by BAND & OTHERS

00:00 / 06:45

Digital Track
Streaming + Download
Includes unlimited streaming via the free Bandcamp app, plus high-quality download in MP3, FLAC and more.
Download available in 16-bit/44.1kHz.
Buy Digital Track  €2 EUR  or more
Send as Gift

Some words about the song.
by the way, 3 years in the making

Artwork: Somebody
Master: Somebody Else

released August 28, 2023

all rights reserved
"""
ALBUM = """Test Album
by BAND

Morning Light
00:00 / 06:36

Digital Album
Streaming + Download
Buy Digital Album  €3 EUR  or more

1.\t
Morning Light 06:36
buy track
2.\t
Evening Rain 06:27
lyrics
buy track
""" + "3 tracks would have been too many\nA line about it\n" * 5 + """
released August 15, 2014
4. all rights reserved
"""


class PageTests(unittest.TestCase):
    def test_the_page_of_a_single_song(self):
        page = tracklist.read(SONG)
        self.assertEqual([(line.title, line.length) for line in page.lines], [("Long Song", "06:45")])
        self.assertEqual((page.artist, page.date, page.album, page.single),
                         ("BAND & OTHERS", "2023-08-28", "", "Long Song"))

    def test_the_selection_may_be_shorter_or_longer(self):
        for text in ("Menu\nLog in\n" + SONG, SONG.split("Digital Track")[0], SONG.replace("00:00 /", "01:23 /"),
                     SONG.split("released")[0], SONG.replace("\n", "\r\n")):
            with self.subTest(text):
                page = tracklist.read(text)
                self.assertEqual([(line.title, line.length) for line in page.lines], [("Long Song", "06:45")])
                self.assertEqual(page.artist, "BAND & OTHERS")

    def test_a_player_that_has_not_loaded_tells_no_length(self):
        self.assertEqual(tracklist.read(SONG.replace("06:45", "00:00")).lines[0].length, "")

    def test_a_song_of_an_album_names_the_album(self):
        page = tracklist.read(SONG.replace("by BAND", "from Stand by Me by BAND"))
        self.assertEqual((page.album, page.artist), ("Stand by Me", "BAND & OTHERS"))

    def test_a_whole_album_page(self):
        page = tracklist.read(ALBUM)
        self.assertEqual([(line.title, line.length) for line in page.lines], ParseTests.WANTED)
        self.assertEqual((page.album, page.artist, page.date, page.single), ("Test Album", "BAND", "2014-08-15", ""))

    def test_an_album_page_without_its_list_is_no_single(self):
        self.assertEqual(tracklist.read(ALBUM.split("1.")[0]).lines, [])

    def test_a_list_alone_reads_as_before(self):
        for text in ("1. Long Song 06:45", "Long Song 06:45"):
            self.assertEqual([(line.title, line.length) for line in tracklist.read(text).lines], [("Long Song", "06:45")])
        page = tracklist.read("Morning Light 06:36\nby the River 06:27\nreleased 15. August 2014")
        self.assertEqual([line.title for line in page.lines], ["Morning Light", "by the River"])
        self.assertEqual((page.artist, page.date), ("", "2014-08-15"))


class AlbumTests(unittest.TestCase):
    def test_empty_fields_leave_the_files_alone(self):
        album = tracklist.to_album(tracklist.parse("1. A 1:00\n2. B 2:00"), "Test Album")
        self.assertEqual(album.fields["ALBUM"], ["Test Album"])
        self.assertEqual(album.fields["TRACK"], ["1/2", "2/2"])
        self.assertTrue(album.value("TRACKLIST_SOURCE", 0))         # the list shows the album as tagged
        self.assertEqual(album.fields["MUSICBRAINZ_ALBUMTYPE"], [""])     # the type of another release goes with its IDs
        for name in ("YEAR", "ALBUMARTIST", "ARTIST", "PUBLISHER"):
            self.assertNotIn(name, album.fields)

    def test_the_lengths_place_the_files(self):
        album = tracklist.to_album(tracklist.parse("1. A 1:00\n2. B 2:00"))
        files = [NS(filename=n, folder="/m", field=lambda _n: [], get=lambda _n: [], data=NS(info=NS(length=s)))
                 for n, s in (("x.flac", 120.4), ("y.flac", 60.2))]
        self.assertEqual([t.filename for t in albumauto.initial_align(files, album)], ["y.flac", "x.flac"])


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    @staticmethod
    def _track():
        fields = {"ALBUM": ["Test Album"], "ALBUMARTIST": ["BAND"], "YEAR": ["2014"]}
        return NS(field=lambda n: fields.get(n, []))

    def test_the_window_shows_what_it_reads(self):
        from psytags.ui.dialogs.pastelist import PasteListDialog
        d = PasteListDialog([self._track()] * 2)
        self.addCleanup(d.deleteLater)
        self.assertFalse(d.ok.isEnabled())
        d.text.setPlainText("1. Ann - One 3:00\n2. Bob - Two 4:00")
        self.assertTrue(d.ok.isEnabled() and d.split_box.isChecked())
        self.assertEqual(d.tree.topLevelItem(1).text(2), "Two")
        album = d.album()
        self.assertEqual((album.value("ALBUM", 0), album.value("ARTIST", 1), album.value("YEAR", 0)), ("Test Album", "Bob", "2014"))
        d.split_box.setChecked(False)
        self.assertEqual(d.album().value("TITLE", 0), "Ann - One")

    def test_one_wrong_tag_does_not_fill_the_form(self):
        from psytags.ui.dialogs.pastelist import PasteListDialog
        wrong = NS(field=lambda n: {"ALBUM": ["Other"], "YEAR": ["2020"]}.get(n, []))
        d = PasteListDialog([wrong, self._track(), self._track()])
        self.addCleanup(d.deleteLater)
        self.assertEqual((d.album_edit.text(), d.date_edit.text()), ("Test Album", "2014"))

    def test_a_page_fills_the_form_but_not_over_typed_words(self):
        from psytags.ui.dialogs.pastelist import PasteListDialog
        d = PasteListDialog([NS(field=lambda _n: [])])
        self.addCleanup(d.deleteLater)
        d.text.setPlainText(SONG)
        album = d.album()
        self.assertEqual([album.value(n, 0) for n in ("TITLE", "ARTIST", "ALBUM", "ALBUMARTIST", "YEAR")],
                         ["Long Song", "BAND & OTHERS", "Long Song", "BAND & OTHERS", "2023-08-28"])
        d.artist_edit.selectAll()
        d.artist_edit.insert("Typed Band")
        d.text.setPlainText(ALBUM)
        self.assertEqual((d.album_edit.text(), d.artist_edit.text(), d.date_edit.text()), ("Test Album", "Typed Band", "2014-08-15"))
        d.text.clear()
        self.assertEqual((d.album_edit.text(), d.date_edit.text()), ("", ""))

    def test_a_single_keeps_the_album_of_the_file(self):
        from psytags.ui.dialogs.pastelist import PasteListDialog
        d = PasteListDialog([self._track()])
        self.addCleanup(d.deleteLater)
        d.text.setPlainText(SONG)
        self.assertEqual((d.album_edit.text(), d.artist_edit.text()), ("Test Album", "BAND & OTHERS"))

    def _paste(self, *answers):
        from psytags.ui import mainwindow as mw
        from psytags.ui.dialogs import pastelist, tagsources
        win = mock.MagicMock()
        win.view.selected_tracks.return_value = [self._track()]
        with mock.patch.object(pastelist, "PasteListDialog") as paste, mock.patch.object(tagsources, "AdjustDialog") as adjust, \
                mock.patch.object(albumauto, "for_files", side_effect=lambda a, _n: a), \
                mock.patch.object(mw, "_import_adjusted") as write:
            paste.return_value.exec.return_value = 1
            adjust.return_value.exec.side_effect = answers
            mw.MainWindow.paste_track_list(win)
        return write, paste

    def test_nothing_is_written_without_the_adjust_window(self):
        write, _paste = self._paste(0)
        write.assert_not_called()

    def test_back_leads_to_the_text_again(self):
        write, paste = self._paste(2, 1)
        self.assertEqual(paste.return_value.exec.call_count, 2)
        paste.assert_called_once()
        write.assert_called_once()


if __name__ == "__main__":
    unittest.main()
