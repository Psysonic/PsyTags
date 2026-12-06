"""Updater: which release counts, which file fits, the checksum, when to ask."""
import hashlib
import io
import os
import tempfile
import unittest
from unittest import mock

from psytags import config
from psytags.update import download, install, release, schedule

HEX = "ab" * 32


def asset(name, digest="sha256:" + HEX):
    return {"name": name, "browser_download_url": "https://example.invalid/" + name,
            "size": 10, "digest": digest}


def answer(tag="v1.3.0", draft=False, prerelease=False, names=()):
    return {"tag_name": tag, "draft": draft, "prerelease": prerelease, "body": "- new",
            "html_url": "https://github.com/Psysonic/PsyTags/releases/tag/" + tag,
            "assets": [asset(n) for n in names]}


ALL = ("PsyTags-Setup-1.3.0.exe", "PsyTags-1.3.0-macOS-arm64.dmg", "PsyTags-1.3.0-macOS-x86_64.dmg",
       "PsyTags-1.3.0-x86_64.AppImage", "psytags_1.3.0_amd64.deb", "psytags-1.3.0-1.x86_64.rpm")


class VersionTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(release.parse_version("v1.2.0"), (1, 2, 0))
        self.assertEqual(release.parse_version("1.10"), (1, 10))
        self.assertIsNone(release.parse_version("1.3.0-beta"))
        self.assertIsNone(release.parse_version("next"))

    def test_newer_compares_numbers_not_text(self):
        self.assertTrue(release.is_newer("1.10.0", "1.9.3"))
        self.assertTrue(release.is_newer("2.0", "1.99.99"))
        self.assertFalse(release.is_newer("1.2.0", "1.2.0"))
        self.assertFalse(release.is_newer("1.2", "1.2.0"))
        self.assertFalse(release.is_newer("1.1.9", "1.2.0"))
        self.assertFalse(release.is_newer("garbage", "1.2.0"))


class ReleaseTests(unittest.TestCase):
    def test_draft_and_prerelease_are_never_offered(self):
        self.assertIsNone(release.parse_release(answer(draft=True)))
        self.assertIsNone(release.parse_release(answer(prerelease=True)))
        self.assertIsNone(release.parse_release(answer(tag="v1.3.0-rc1")))

    def test_release_is_read(self):
        r = release.parse_release(answer(names=ALL))
        self.assertEqual(r.version, "1.3.0")
        self.assertEqual(r.notes, "- new")
        self.assertEqual(len(r.assets), 6)
        self.assertEqual(r.assets[0].sha256, HEX)

    def test_digest(self):
        self.assertEqual(release.digest_of({"digest": "sha256:" + HEX.upper()}), HEX)
        self.assertEqual(release.digest_of({"digest": "md5:" + HEX}), "")
        self.assertEqual(release.digest_of({"digest": "sha256:abc"}), "")
        self.assertEqual(release.digest_of({}), "")


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.r = release.parse_release(answer(names=ALL))

    def test_each_system_gets_its_file(self):
        self.assertEqual(release.pick_asset(self.r, release.WINDOWS, "AMD64").name, "PsyTags-Setup-1.3.0.exe")
        self.assertEqual(release.pick_asset(self.r, release.MACOS, "arm64").name, "PsyTags-1.3.0-macOS-arm64.dmg")
        self.assertEqual(release.pick_asset(self.r, release.MACOS, "x86_64").name, "PsyTags-1.3.0-macOS-x86_64.dmg")
        self.assertEqual(release.pick_asset(self.r, release.APPIMAGE, "x86_64").name, "PsyTags-1.3.0-x86_64.AppImage")

    def test_packages_get_no_file(self):
        self.assertIsNone(release.pick_asset(self.r, release.PACKAGE, "x86_64"))

    def test_no_checksum_no_file(self):
        r = release.parse_release({**answer(), "assets": [asset("PsyTags-Setup-1.3.0.exe", digest=None)]})
        self.assertIsNone(release.pick_asset(r, release.WINDOWS))


class KindTests(unittest.TestCase):
    def test_source_run_only_shows_the_release(self):
        self.assertEqual(release.install_kind("Windows", "C:/x/python.exe", frozen=False), release.PACKAGE)

    def test_windows_needs_the_setup_uninstaller(self):
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, "PsyTags.exe")
            self.assertEqual(release.install_kind("Windows", exe, True), release.PACKAGE)
            open(os.path.join(d, "unins000.exe"), "wb").close()
            self.assertEqual(release.install_kind("Windows", exe, True), release.WINDOWS)

    def test_macos_bundle(self):
        exe = "/Applications/PsyTags.app/Contents/MacOS/PsyTags"
        self.assertEqual(release.install_kind("Darwin", exe, True), release.MACOS)
        self.assertEqual(release.app_bundle(exe), os.path.abspath("/Applications/PsyTags.app"))

    def test_linux(self):
        self.assertEqual(release.install_kind("Linux", "/tmp/x/psytags", True, {"APPIMAGE": "/a/P.AppImage"}),
                         release.APPIMAGE)
        self.assertEqual(release.install_kind("Linux", "/usr/lib/psytags/psytags", True, {}), release.PACKAGE)


class _Response(io.BytesIO):
    headers = {"Content-Length": "0"}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.target = os.path.join(self.dir.name, "setup.exe")
        self.data = os.urandom(600_000)

    def test_download_reports_progress_and_checksum_matches(self):
        seen = []
        download.download("https://x", self.target, len(self.data), lambda d, t: seen.append((d, t)),
                          opener=lambda req: _Response(self.data))
        self.assertEqual(seen[-1], (len(self.data), len(self.data)))
        download.verify(self.target, hashlib.sha256(self.data).hexdigest())
        self.assertTrue(os.path.isfile(self.target))

    def test_wrong_checksum_deletes_the_file(self):
        download.download("https://x", self.target, opener=lambda req: _Response(self.data))
        with self.assertRaises(download.ChecksumMismatch):
            download.verify(self.target, HEX)
        self.assertFalse(os.path.exists(self.target))

    def test_missing_checksum_is_refused(self):
        download.download("https://x", self.target, opener=lambda req: _Response(self.data))
        with self.assertRaises(download.ChecksumMismatch):
            download.verify(self.target, "")

    def test_old_downloads_are_forgotten(self):
        folder = os.path.join(self.dir.name, "psytags-update")
        os.makedirs(folder)
        open(os.path.join(folder, "PsyTags-Setup-1.0.0.exe"), "wb").close()
        download.forget_downloads(folder)
        self.assertFalse(os.path.exists(folder))
        download.forget_downloads(folder)                # nothing there: no error

    def test_cancel_leaves_nothing(self):
        with self.assertRaises(download.Cancelled):
            download.download("https://x", self.target, cancelled=lambda: True,
                              opener=lambda req: _Response(self.data))
        self.assertEqual(os.listdir(self.dir.name), [])


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(config, "config_dir", lambda: folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_at_most_once_a_day(self):
        self.assertTrue(schedule.due(0, 1000))
        self.assertFalse(schedule.due(1000, 1000 + schedule.DAY - 1))
        self.assertTrue(schedule.due(1000, 1000 + schedule.DAY))
        self.assertTrue(schedule.due(5000, 1000))          # clock set back

    def test_last_check_is_kept(self):
        self.assertEqual(schedule.last_check(), 0)
        schedule.mark_checked(1234.5)
        self.assertEqual(schedule.last_check(), 1234.5)

    def test_skipped_version_only_when_asked_by_hand(self):
        r = release.parse_release(answer())
        self.assertTrue(schedule.worth_offering(r, False, "1.2.0"))
        schedule.skip("1.3.0")
        self.assertFalse(schedule.worth_offering(r, False, "1.2.0"))
        self.assertTrue(schedule.worth_offering(r, True, "1.2.0"))
        self.assertFalse(schedule.worth_offering(r, True, "1.3.0"))
        self.assertFalse(schedule.worth_offering(None, True, "1.2.0"))

    def test_option_on_by_default(self):
        self.assertTrue(config.Options.load().update_check)


class InstallTests(unittest.TestCase):
    def test_windows_installs_silently_and_relaunches(self):
        cmd = install.windows_command("C:/t/PsyTags-Setup-1.3.0.exe")
        self.assertEqual(cmd[1:], ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH"])

    def test_package_cannot_install(self):
        with self.assertRaises(install.CannotInstall):
            install.install(release.PACKAGE, "x")

    def test_macos_refuses_bad_signature_and_detaches(self):
        calls = []

        def run(args, **kw):
            calls.append(args[0])
            return mock.Mock(returncode=1 if args[0] == "codesign" else 0)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(install, "_detached") as started:
            with self.assertRaises(install.CannotInstall):
                install.install_macos("x.dmg", os.path.join(d, "PsyTags.app"), run=run)
        self.assertEqual(calls, ["hdiutil", "codesign", "hdiutil"])
        started.assert_not_called()

    def test_macos_swaps_after_quit(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(install, "_detached") as started:
            install.install_macos("x.dmg", os.path.join(d, "PsyTags.app"),
                                  run=lambda *a, **k: mock.Mock(returncode=0))
        args = started.call_args[0][0]
        self.assertEqual(args[0], "/bin/sh")
        self.assertEqual(args[2], str(os.getpid()))
        self.assertTrue(args[4].endswith("PsyTags.app"))

    def test_appimage_is_replaced_in_place(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(install, "_detached") as started:
            old, new = os.path.join(d, "PsyTags.AppImage"), os.path.join(d, "dl")
            with open(old, "wb") as f:
                f.write(b"old")
            with open(new, "wb") as f:
                f.write(b"new")
            install.install_appimage(new, old)
            with open(old, "rb") as f:
                self.assertEqual(f.read(), b"new")
            self.assertFalse(os.path.exists(old + ".update"))
            self.assertEqual(started.call_args[0][0][3], old)


if __name__ == "__main__":
    unittest.main()
