"""A release candidate publishes its packages with the RC number; a release keeps the built names."""
import importlib.util
import os
import pathlib
import tempfile
import unittest

from psytags.update import release

ROOT = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("asset_names", ROOT / "packaging" / "asset_names.py")
asset_names = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(asset_names)


class NameTests(unittest.TestCase):
    def test_a_candidate_gets_its_number_after_the_version(self):
        names = [asset_names.published(n, "1.6.0", "v1.6.0-rc.2") for n in asset_names.built("1.6.0")]
        self.assertEqual(names, ["PsyTags-Setup-1.6.0-rc.2.exe", "PsyTags-1.6.0-rc.2-x86_64.AppImage",
                                 "psytags_1.6.0-rc.2_amd64.deb", "psytags-1.6.0-rc.2-1.x86_64.rpm",
                                 "PsyTags-1.6.0-rc.2-macOS-arm64.dmg", "PsyTags-1.6.0-rc.2-macOS-x86_64.dmg"])

    def test_a_release_keeps_the_names_the_updater_looks_for(self):
        for name in asset_names.built("1.6.0"):
            self.assertEqual(asset_names.published(name, "1.6.0", "v1.6.0"), name)
        for kind, machine in ((release.WINDOWS, None), (release.APPIMAGE, None),
                              (release.MACOS, "arm64"), (release.MACOS, "x86_64")):
            self.assertIn(release.asset_name(kind, "1.6.0", machine), asset_names.built("1.6.0"))


class RenameTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name

    def _all(self, version):
        for name in asset_names.built(version):
            open(os.path.join(self.root, name), "wb").close()

    def test_the_folder_holds_the_candidate_names_afterwards(self):
        self._all("1.6.0")
        paths = asset_names.rename(self.root, "1.6.0", "v1.6.0-rc.1")
        self.assertEqual(sorted(os.listdir(self.root)), sorted(os.path.basename(p) for p in paths))
        self.assertIn(os.path.join(self.root, "PsyTags-Setup-1.6.0-rc.1.exe"), paths)

    def test_a_missing_package_stops_the_draft(self):
        self._all("1.6.0")
        os.remove(os.path.join(self.root, "psytags_1.6.0_amd64.deb"))
        self.assertEqual(asset_names.main(["1.6.0", "v1.6.0-rc.1", self.root]), 1)
        self.assertIn("PsyTags-Setup-1.6.0.exe", os.listdir(self.root))      # nothing renamed


if __name__ == "__main__":
    unittest.main()
