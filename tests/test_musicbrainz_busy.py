"""Only an answer "503 busy" from the server means MusicBrainz is busy."""
import io
import unittest
import urllib.error
from unittest import mock

from psytags.websources import http, musicbrainz


class BusyTest(unittest.TestCase):
    def test_a_404_with_503_in_the_address_is_not_busy(self):
        calls = []

        def urlopen(req, **kw):
            calls.append(1)
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
        with mock.patch.object(http.urllib.request, "urlopen", urlopen), \
                mock.patch.object(musicbrainz, "_count_down") as wait, self.assertRaises(http.NotFound):
            musicbrainz._get(musicbrainz.API + "11111111-5030-4000-8000-000000000000?fmt=json")
        self.assertEqual(len(calls), 1)
        wait.assert_not_called()


if __name__ == "__main__":
    unittest.main()
