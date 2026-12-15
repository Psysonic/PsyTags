"""Albums with one CD can get a naming scheme of their own."""
import os
import tempfile
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

from psytags import config, namescheme
from psytags.track import Track

from fake_library import write_mp3

app = QApplication.instance() or QApplication([])
MULTI_SCHEME = ["album", namescheme.FOLDER, "disc", ".", "track", " - ", "title"]
SINGLE_SCHEME = ["album", namescheme.FOLDER, "track", " - ", "title"]


class _Library(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = self.dir.name
        self.settings = mock.patch.object(config, "config_dir", return_value=self.root)
        self.settings.start()

    def tearDown(self):
        self.settings.stop()
        self.dir.cleanup()

    def _album(self, folder, album, discs):
        """Files of one album: ``discs`` is a list of (disc number tag, tracks on it)."""
        out = []
        for disc, count in discs:
            for n in range(1, count + 1):
                path = write_mp3(os.path.join(self.root, "music", folder, f"{disc or 1}-{n}.mp3"),
                                 ALBUM=album, TITLE=f"Song {n}", TRACK=str(n),
                                 **({"DISCNUMBER": disc} if disc else {}))
                out.append(Track(path).load())
        return out


class KindTest(_Library):
    def test_several_disc_numbers_or_a_total_mean_several_cds(self):
        two = self._album("Two", "Two", [("1", 2), ("2", 2)])
        total = self._album("Total", "Total", [("1/2", 2)])
        one = self._album("One", "One", [("1", 2)])
        one_of_one = self._album("OneOfOne", "OneOfOne", [("1/1", 2)])
        none = self._album("None", "None", [("", 2)])
        self.assertTrue(namescheme.is_multi_disc(two))
        self.assertTrue(namescheme.is_multi_disc(total))
        for album in (one, one_of_one, none):
            self.assertFalse(namescheme.is_multi_disc(album))

    def test_a_total_that_is_no_number_is_no_error(self):
        self.assertFalse(namescheme.is_multi_disc(self._album("Odd", "Odd", [("1/\u00b2", 1)])))

    def test_each_album_gets_its_scheme(self):
        two = self._album("Two", "Two", [("1", 1), ("2", 1)])
        one = self._album("One", "One", [("1", 1)])
        names = {os.path.basename(os.path.dirname(t.path)) + "/" + os.path.basename(p)
                 for t, p in namescheme.plan(two + one, MULTI_SCHEME, SINGLE_SCHEME)}
        self.assertEqual(names, {"Two/1.01 - Song 1.mp3", "Two/2.01 - Song 1.mp3", "One/01 - Song 1.mp3"})

    def test_one_cd_picked_from_an_album_with_two_is_no_single_cd(self):
        two = self._album("Two", "Two", [("1", 1), ("2", 1)])
        self.assertEqual(namescheme.kinds(two[:1], two), {id(two[0]): namescheme.MULTI})
        [(track, path)] = namescheme.plan(two[:1], MULTI_SCHEME, SINGLE_SCHEME, among=two)
        self.assertIs(track, two[0])
        self.assertEqual(os.path.basename(path), "1.01 - Song 1.mp3")

    def test_the_window_decides_by_the_whole_list(self):
        from psytags.ui import mainwindow
        two = self._album("Two", "Two", [("1", 1), ("2", 1)])
        w = mainwindow.MainWindow()
        self.addCleanup(w.deleteLater)
        w.model.rows = two
        dialog = mock.MagicMock()
        dialog.return_value.schemes.return_value = (MULTI_SCHEME, SINGLE_SCHEME)
        dialog.return_value.target.return_value = ""
        dialog.return_value.cover_file.return_value = False
        with mock.patch("psytags.ui.dialogs.rename.RenameDialog", dialog), \
                mock.patch.object(w, "_rename") as rename:
            w._rename_with(lambda: two[:1])
        self.assertEqual([os.path.basename(p) for _t, p in rename.call_args.args[0]], ["1.01 - Song 1.mp3"])
        self.assertEqual(dialog.call_args.kwargs["among"], two)

    def test_without_a_single_scheme_everything_as_before(self):
        one = self._album("One", "One", [("1", 1)])
        self.assertEqual([p for _t, p in namescheme.plan(one, MULTI_SCHEME, None)],
                         [namescheme.target_path(one[0], MULTI_SCHEME)])

    def test_schemes_are_kept(self):
        self.assertEqual(namescheme.load(namescheme.SINGLE), namescheme.SINGLE_DEFAULT)
        self.assertNotIn("disc", namescheme.SINGLE_DEFAULT)
        namescheme.save(SINGLE_SCHEME, namescheme.SINGLE)
        namescheme.set_single(True)
        self.assertEqual(namescheme.load(namescheme.SINGLE), SINGLE_SCHEME)
        self.assertEqual(namescheme.load(namescheme.MULTI), namescheme.DEFAULT)
        self.assertTrue(namescheme.single_enabled())


class SampleTest(unittest.TestCase):
    def test_one_sample_of_each_kind(self):
        kinds = namescheme.kinds(namescheme.samples())
        self.assertEqual(sorted(kinds.values()), [namescheme.MULTI, namescheme.MULTI, namescheme.SINGLE])


class OptionsTest(_Library):
    def test_the_options_edit_both_schemes(self):
        from psytags.config import Options
        from psytags.ui.dialogs.options import OptionsDialog
        os.makedirs(os.path.join(self.root, "data"), exist_ok=True)
        d = OptionsDialog(Options())
        self.addCleanup(d.deleteLater)
        editor = d.rename_scheme
        editor.single_box.setChecked(True)
        editor.fill(MULTI_SCHEME)
        editor.kind.select(namescheme.SINGLE)
        editor.fill(SINGLE_SCHEME)
        app.processEvents()
        self.assertIn("01 - ", editor.preview.text())
        d.accept()
        self.assertEqual(namescheme.load(namescheme.MULTI), MULTI_SCHEME)
        self.assertEqual(namescheme.load(namescheme.SINGLE), SINGLE_SCHEME)
        self.assertTrue(namescheme.single_enabled())

    def test_the_card_can_be_opened_directly(self):
        from psytags.config import Options
        from psytags.ui.dialogs.options import OptionsDialog
        d = OptionsDialog(Options(), section="rename")
        self.addCleanup(d.deleteLater)
        self.assertEqual(d.current_page(), "automatic")
        self.assertEqual(d.current_section(), "rename")

    def test_an_empty_scheme_is_not_saved(self):
        from psytags.config import Options
        from psytags.ui.dialogs.options import OptionsDialog
        os.makedirs(os.path.join(self.root, "data"), exist_ok=True)
        d = OptionsDialog(Options())
        self.addCleanup(d.deleteLater)
        d.rename_scheme.fill([])
        app.processEvents()
        d.accept()
        self.assertEqual(namescheme.load(namescheme.MULTI), namescheme.DEFAULT)


class DialogTest(_Library):
    def _dialog(self, tracks):
        from psytags.ui.dialogs.rename import RenameDialog
        d = RenameDialog(tracks)
        self.addCleanup(d.deleteLater)
        app.processEvents()
        return d

    def test_the_preview_knows_the_rest_of_the_album(self):
        from psytags.ui.dialogs.rename import RenameDialog
        two = self._album("Two", "Two", [("1", 1), ("2", 1)])
        d = RenameDialog(two[:1], among=two)
        self.addCleanup(d.deleteLater)
        self.assertEqual(d.scheme._kind_of, {id(two[0]): namescheme.MULTI})

    def test_off_by_default_with_one_scheme(self):
        d = self._dialog(self._album("One", "One", [("1", 1)]))
        self.assertFalse(d.scheme.single_box.isChecked())
        self.assertFalse(d.scheme.kind.isVisibleTo(d))
        self.assertEqual(d.schemes(), (namescheme.DEFAULT, None))

    def test_switching_edits_each_scheme_and_saves_both(self):
        tracks = self._album("Two", "Two", [("1", 1), ("2", 1)]) + self._album("One", "One", [("1", 1)])
        d = self._dialog(tracks)
        d.scheme.single_box.setChecked(True)
        self.assertTrue(d.scheme.kind.isVisibleTo(d))
        d.scheme.fill(MULTI_SCHEME)
        d.scheme.kind.select(namescheme.SINGLE)
        self.assertEqual(d.scheme.tokens(), namescheme.SINGLE_DEFAULT)
        d.scheme.fill(SINGLE_SCHEME)
        app.processEvents()
        self.assertIn("01 - Song 1.mp3", d.scheme.preview.text())      # a file of the album with one CD
        self.assertEqual(d.schemes(), (MULTI_SCHEME, SINGLE_SCHEME))
        d.accept()
        self.assertEqual(namescheme.load(namescheme.MULTI), MULTI_SCHEME)
        self.assertEqual(namescheme.load(namescheme.SINGLE), SINGLE_SCHEME)
        self.assertTrue(namescheme.single_enabled())

    def test_default_resets_the_scheme_shown(self):
        d = self._dialog(self._album("One", "One", [("1", 1)]))
        d.scheme.single_box.setChecked(True)
        d.scheme.kind.select(namescheme.SINGLE)
        d.scheme.fill(SINGLE_SCHEME)
        d.scheme.reset()
        self.assertEqual(d.scheme.tokens(), namescheme.SINGLE_DEFAULT)

    def test_unticking_goes_back_to_one_scheme(self):
        d = self._dialog(self._album("One", "One", [("1", 1)]))
        d.scheme.single_box.setChecked(True)
        d.scheme.kind.select(namescheme.SINGLE)
        d.scheme.single_box.setChecked(False)
        self.assertEqual(d.scheme.kind.currentData(), namescheme.MULTI)
        self.assertEqual(d.schemes()[1], None)


if __name__ == "__main__":
    unittest.main()
