"""Cue sheets name the new file names after renaming; everything else stays as it was."""
import os
import tempfile
import unittest

from psytags import convert, cuesheet

SHEET = ('REM COMMENT "ripper"\r\nPERFORMER "Band"\r\nTITLE "Album"\r\n'
         'FILE "01 Opening.flac" WAVE\r\n  TRACK 01 AUDIO\r\n    INDEX 01 00:00:00\r\n'
         'FILE "02 Second.flac" WAVE\r\n  TRACK 02 AUDIO\r\n    INDEX 01 00:00:00\r\n')


class TextTests(unittest.TestCase):
    def test_file_lines_get_the_new_names_and_nothing_else_changes(self):
        old, new = os.path.join(os.sep, "m", "Old"), os.path.join(os.sep, "m", "New")
        renames = {os.path.normcase(os.path.join(old, "01 Opening.flac")): os.path.join(new, "0101 - Band - Opening.flac")}
        out = cuesheet.rewrite_text(SHEET, renames, old, new)
        self.assertIn('FILE "0101 - Band - Opening.flac" WAVE\r\n', out)
        self.assertIn('FILE "02 Second.flac" WAVE\r\n', out)             # not renamed: unchanged
        self.assertEqual(out.replace("0101 - Band - Opening", "01 Opening"), SHEET)

    def test_a_bare_file_name_is_found_too(self):
        text = "FILE 01.flac WAVE\n"
        renames = {os.path.normcase(os.path.join("A", "01.flac")): os.path.join("B", "x y.flac")}
        self.assertEqual(cuesheet.rewrite_text(text, renames, "A", "B"), 'FILE "x y.flac" WAVE\n')


class FileTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name

    def _write(self, name, data: bytes):
        path = os.path.join(self.root, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def _renames(self, new_name):
        return {os.path.normcase(os.path.join(self.root, "01 Opening.flac")): os.path.join(self.root, new_name)}

    def test_the_windows_code_page_stays(self):
        path = self._write("a.cue", 'TITLE "Café"\r\nFILE "01 Opening.flac" WAVE\r\n'.encode("cp1252"))
        self.assertTrue(cuesheet.rewrite(path, self._renames("01 Über.flac"), self.root))
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), 'TITLE "Café"\r\nFILE "01 Über.flac" WAVE\r\n'.encode("cp1252"))

    def test_utf8_with_bom_keeps_its_bom(self):
        path = self._write("a.cue", b"\xef\xbb\xbf" + 'FILE "01 Opening.flac" WAVE\n'.encode())
        self.assertTrue(cuesheet.rewrite(path, self._renames("01 夜.flac"), self.root))
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), b"\xef\xbb\xbf" + 'FILE "01 夜.flac" WAVE\n'.encode())

    def test_a_name_the_code_page_cannot_hold_leaves_the_sheet_alone(self):
        data = 'TITLE "Café"\r\nFILE "01 Opening.flac" WAVE\r\n'.encode("cp1252")
        path = self._write("a.cue", data)
        self.assertFalse(cuesheet.rewrite(path, self._renames("01 夜.flac"), self.root))
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), data)


class RenameTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name

    def _file(self, *parts, data=b""):
        p = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    def test_a_moved_cue_names_the_renamed_files_and_the_log_stays_unchanged(self):
        self._file("Old", "album.cue", data=b'FILE "01 Opening.flac" WAVE\n')
        log = b"Exact Audio Copy V1.6\r\n==== Log checksum ABC ====\r\n"
        self._file("Old", "album.log", data=log)
        new = self._file("New", "0101 - Band - Opening.flac")
        convert.carry_rip_files([(os.path.join(self.root, "Old", "01 Opening.flac"), new)])
        with open(os.path.join(self.root, "New", "album.cue"), "rb") as fh:
            self.assertEqual(fh.read(), b'FILE "0101 - Band - Opening.flac" WAVE\n')
        with open(os.path.join(self.root, "New", "album.log"), "rb") as fh:
            self.assertEqual(fh.read(), log)

    def test_an_album_renamed_in_its_folder_gets_its_cue_updated_in_place(self):
        cue = self._file("Album", "album.cue", data=b'FILE "01 Opening.flac" WAVE\n')
        new = self._file("Album", "01 - Band - Opening.flac")
        convert.carry_rip_files([(os.path.join(self.root, "Album", "01 Opening.flac"), new)])
        with open(cue, "rb") as fh:
            self.assertEqual(fh.read(), b'FILE "01 - Band - Opening.flac" WAVE\n')



def _track(path, **fields):
    from psytags.track import Track
    t = Track(path)
    for name, value in fields.items():
        t.set(name, value)
    return t


class NewSheetTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name

    def _album(self, folder, discs):
        tracks = []
        for disc, titles in discs.items():
            for n, title in enumerate(titles, 1):
                name = title.replace('"', "")              # a file name cannot hold the quotes
                path = os.path.join(self.root, folder, f"{disc:02d}{n:02d} - Band - {name}.flac")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "wb").close()
                tracks.append(_track(path, ALBUM="Live: Night", ALBUMARTIST="Band", ARTIST="Band", TITLE=title,
                                     TRACK=str(n), DISCNUMBER=f"{disc}/{len(discs)}", YEAR="1999", GENRE="Rock"))
        return tracks

    def test_the_sheet_lists_every_file_with_its_title(self):
        tracks = self._album("Album", {1: ["Opening", 'Say "Hi"']})
        text = cuesheet.build(tracks, os.path.join(self.root, "Album"))
        self.assertTrue(text.startswith('REM GENRE "Rock"\r\nREM DATE "1999"\r\nPERFORMER "Band"\r\nTITLE "Live: Night"\r\n'))
        self.assertIn('FILE "0101 - Band - Opening.flac" WAVE\r\n  TRACK 01 AUDIO\r\n    TITLE "Opening"\r\n', text)
        self.assertIn("TITLE \"Say 'Hi'\"", text)
        self.assertEqual(text.count("INDEX 01 00:00:00"), 2)

    def test_one_sheet_per_disc_with_a_file_name_from_the_album(self):
        tracks = self._album("Album", {1: ["A", "B"], 2: ["C"]})
        written = cuesheet.write_missing([tracks])
        self.assertEqual([os.path.basename(p) for p in written], ["Live- Night (CD 1).cue", "Live- Night (CD 2).cue"])
        with open(written[1], "rb") as fh:
            data = fh.read()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b'FILE "0201 - Band - C.flac" WAVE', data)
        self.assertNotIn(b"0101", data)

    def test_an_album_that_has_a_sheet_gets_no_second_one(self):
        tracks = self._album("Album", {1: ["A"]})
        open(os.path.join(self.root, "Album", "rip.cue"), "wb").close()
        self.assertEqual(cuesheet.write_missing([tracks]), [])


if __name__ == "__main__":
    unittest.main()
