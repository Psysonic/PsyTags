"""The fpcalc download for the packages: names, checksum, extracting."""
import hashlib
import io
import os
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "packaging"))
import get_fpcalc  # noqa: E402


def _zip(name, payload):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"chromaprint-fpcalc/{name}", payload)
    return buf.getvalue()


def _tar(name, payload):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        info = tarfile.TarInfo(f"chromaprint-fpcalc/{name}")
        info.size = len(payload)
        t.addfile(info, io.BytesIO(payload))
    return buf.getvalue()


class GetFpcalcTests(unittest.TestCase):
    def test_every_package_platform_has_an_archive(self):
        for target in ("windows-x86_64", "linux-x86_64", "macos-x86_64", "macos-arm64"):
            self.assertTrue(get_fpcalc.archive_name(target).startswith("chromaprint-fpcalc-1.6.2-" + target))

    def test_a_wrong_checksum_stops_the_build(self):
        with self.assertRaises(SystemExit):
            get_fpcalc.verified(b"not the archive", "linux-x86_64")

    def test_the_pinned_checksum_passes(self):
        data = b"archive"
        pinned = {"linux-x86_64": ("tar.gz", hashlib.sha256(data).hexdigest())}
        with mock.patch.dict(get_fpcalc.ARCHIVES, pinned):
            self.assertEqual(get_fpcalc.verified(data, "linux-x86_64"), data)

    def test_fpcalc_comes_out_of_zip_and_tar(self):
        out = tempfile.mkdtemp()
        path = get_fpcalc.extract(_zip("fpcalc.exe", b"exe"), "windows-x86_64", out)
        self.assertEqual(open(path, "rb").read(), b"exe")
        path = get_fpcalc.extract(_tar("fpcalc", b"bin"), "macos-arm64", os.path.join(out, "mac"))
        self.assertEqual(os.path.basename(path), "fpcalc")
        self.assertEqual(open(path, "rb").read(), b"bin")


if __name__ == "__main__":
    unittest.main()
