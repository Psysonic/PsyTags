"""The read-only looks of the MCP server: allowed folders, issues, and the probe of the automatic."""
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import anyio
from mcp import Client

from psytags import mcpserver, survey
from psytags.tags import AudioInfo, Cover
from psytags.websources import albumauto
from psytags.websources.albummatch import FileInfo, Match, Release
from psytags.websources.base import Album


class FakeTrack:
    def __init__(self, path, covers=True, **fields):
        self.path = path
        self.error = ""
        self.data = SimpleNamespace(fields={k.upper(): [v] for k, v in fields.items() if v},
                                    covers=[Cover(b"x")] if covers else [], tag_types=["ID3v2.3"],
                                    info=AudioInfo(length=200.0, bitrate=320, codec="MP3"))

    def get(self, name):
        return self.data.fields.get(name.upper(), [])

    @property
    def folder(self):
        return os.path.dirname(self.path)

    @property
    def filename(self):
        return os.path.basename(self.path)


def album(folder, n=3, **extra):
    base = dict(artist="Band", album="Album", year="2020", genre="Rock")
    base.update(extra)
    return [FakeTrack(os.path.join(folder, f"{i:02d}.mp3"), title=f"Song {i}", track=str(i), **base)
            for i in range(1, n + 1)]


class RootsTests(unittest.TestCase):
    def test_paths_inside_pass_and_outside_are_refused(self):
        root = tempfile.mkdtemp()
        inner = os.path.join(root, "A")
        os.makedirs(inner)
        roots = survey.Roots([root])
        self.assertEqual(roots.check(inner), os.path.realpath(inner))
        with self.assertRaises(ValueError):
            roots.check(os.path.dirname(root))
        with self.assertRaises(ValueError):
            roots.check(os.path.join(inner, "..", ".."))
        with self.assertRaises(ValueError):           # a sibling whose name starts the same
            roots.check(root + "x")


class FileTests(unittest.TestCase):
    def test_only_audio_files_are_found_in_subfolders(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "B", "CD1"))
        for name in ("B/CD1/01.flac", "B/cover.jpg", "a.mp3", "notes.txt"):
            open(os.path.join(root, name), "wb").close()
        found = [os.path.relpath(p, root).replace(os.sep, "/") for p in survey.audio_files(root)]
        self.assertEqual(found, ["a.mp3", "B/CD1/01.flac"])


class IssueTests(unittest.TestCase):
    def checks(self, tracks):
        return {i["check"]: i["detail"] for i in survey.album_issues(tracks)}

    def test_a_clean_album_has_none(self):
        self.assertEqual(self.checks(album("/m/A", musicbrainz_albumid="r1")), {})

    def test_date_instead_of_year_and_missing_values(self):
        tracks = album("/m/A", year="2020-05-01", musicbrainz_albumid="r1")
        tracks[0].data.covers = []
        tracks[1].data.fields.pop("GENRE")
        found = self.checks(tracks)
        self.assertIn("2020-05-01", found["year"])
        self.assertEqual(found["no_cover"], "01.mp3")
        self.assertEqual(found["no_genre"], "02.mp3")
        self.assertNotIn("no_release_id", found)

    def test_numbers_missing_twice_and_gaps(self):
        tracks = album("/m/A", n=4, musicbrainz_albumid="r1")
        tracks[1].data.fields["TRACK"] = ["1"]
        tracks[2].data.fields.pop("TRACK")
        found = [i["detail"] for i in survey.album_issues(tracks) if i["check"] == "numbering"]
        self.assertEqual(found, ["no track number: 03.mp3", "track number twice: 1",
                                 "track numbers missing: 2, 3"])

    def test_without_release_id_on_every_file(self):
        self.assertEqual(self.checks(album("/m/A"))["no_release_id"], "all files")


def _match(tracks, leftover=()):
    keep = [t for t in tracks if t not in leftover]
    found = Album({"TITLE": [f"New {i}" for i in range(len(keep))], "TRACK": [str(i + 1) for i in range(len(keep))],
                   "ALBUM": ["Album"], "YEAR": ["2020"], "MUSICBRAINZ_ALBUMID": ["rel-1"]},
                  {"TITLE", "TRACK"}, len(keep))
    files = [FileInfo(t, set(), 0.0) for t in tracks]
    mapping = {i: j for j, i in enumerate(i for i, t in enumerate(tracks) if t not in leftover)}
    left = [i for i, t in enumerate(tracks) if t in leftover]
    return Match(Release(found, [], [], "2020", False, False), files, mapping, left, 0.0)


class ProbeTests(unittest.TestCase):
    def run_probe(self, albums, results):
        src = SimpleNamespace(name="MusicBrainz")
        with mock.patch.object(albumauto, "find_with_fallback", side_effect=results):
            return survey.probe(albums, sources=(src, []))

    def test_done_check_and_open_like_the_summary(self):
        a, b, c = album("/m/A"), album("/m/B"), album("/m/C")
        src = SimpleNamespace(name="MusicBrainz")
        out = self.run_probe([a, b, c], [(src, albumauto.AutoResult(_match(a))),
                                         (src, albumauto.AutoResult(_match(b, leftover=[b[2]]))),
                                         (src, albumauto.AutoResult(None, "No release fits"))])
        self.assertEqual((out["done"], out["to_check"], out["open"]), (1, 1, 1))
        first, second, third = out["albums"]
        self.assertEqual((first["result"], first["release_id"], first["source"]), ("done", "rel-1", "MusicBrainz"))
        self.assertEqual(first["tracks"][0], {"file": "01.mp3", "title": "New 0", "track": "1"})
        self.assertEqual((second["result"], second["files_without_track"]), ("check", ["03.mp3"]))
        self.assertEqual((third["result"], third["reason"]), ("open", "No release fits"))

    def test_a_lookup_failure_leaves_only_that_album_open(self):
        from psytags.websources import http
        out = self.run_probe([album("/m/A")], http.FetchError("timeout"))
        self.assertEqual((out["open"], out["albums"][0]["reason"]), (1, "timeout"))

    def test_files_added_to_a_tagged_album_take_its_values(self):
        tracks = album("/m/A", musicbrainz_albumid="r1")
        tracks[2].data.fields.pop("MUSICBRAINZ_ALBUMID")
        out = self.run_probe([tracks], AssertionError("no lookup"))
        self.assertEqual((out["done"], out["albums"][0]["source"]), (1, "album"))


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "A"))
        self.server = mcpserver.build(survey.Roots([self.root]),
                                      sources=(SimpleNamespace(name="MusicBrainz"), []))

    def call(self, name, args):
        async def go():
            async with Client(self.server) as c:
                return await c.call_tool(name, args)
        return anyio.run(go)

    def test_every_tool_only_reads(self):
        async def go():
            async with Client(self.server) as c:
                return (await c.list_tools()).tools
        tools = anyio.run(go)
        self.assertEqual({t.name for t in tools}, {"allowed_folders", "list_albums", "read_tags", "find_issues",
                                                   "check_album", "check_folder", "search_musicbrainz",
                                                   "musicbrainz_release"})
        self.assertTrue(all(t.annotations.read_only_hint for t in tools))

    def test_a_folder_outside_is_refused(self):
        result = self.call("list_albums", {"folder": os.path.dirname(self.root)})
        self.assertTrue(result.is_error)
        self.assertIn("Outside the allowed folders", result.content[0].text)

    def test_albums_of_a_folder(self):
        tracks = album(os.path.join(self.root, "A"))
        with mock.patch.object(survey, "load_albums", return_value=[tracks]):
            result = self.call("list_albums", {"folder": self.root})
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content["albums"][0]["title"], "Band - Album")

    def test_check_album_takes_only_that_folder(self):
        here, other = album(os.path.join(self.root, "A")), album(os.path.join(self.root, "B"))
        src = SimpleNamespace(name="MusicBrainz")
        with mock.patch.object(survey, "load_albums", return_value=[here, other]), \
             mock.patch.object(albumauto, "find_with_fallback", return_value=(src, albumauto.AutoResult(_match(here)))):
            result = self.call("check_album", {"folder": os.path.join(self.root, "A")})
        self.assertEqual(len(result.structured_content["albums"]), 1)


    def test_musicbrainz_alone_leaves_out_the_second_sources(self):
        here = album(os.path.join(self.root, "A"))
        seen = []

        def find(src, fallbacks, tracks, prefer):
            seen.append(fallbacks)
            return src, albumauto.AutoResult(None, "No release fits")
        server = mcpserver.build(survey.Roots([self.root]),
                                 sources=(SimpleNamespace(name="MusicBrainz"), [SimpleNamespace(name="Discogs")]))
        with mock.patch.object(survey, "load_albums", return_value=[here]), \
             mock.patch.object(albumauto, "find_with_fallback", side_effect=find):
            async def go(source):
                async with Client(server) as c:
                    return await c.call_tool("check_album", {"folder": os.path.join(self.root, "A"), "source": source})
            anyio.run(go, "musicbrainz")
            anyio.run(go, "all")
        self.assertEqual([len(f) for f in seen], [0, 1])

    def test_free_search_and_one_release(self):
        found = Album({"ALBUM": ["Revelations"], "ALBUMARTIST": ["Band"], "TITLE": ["One", "Two"],
                       "TRACK": ["1", "2"]}, {"TITLE", "TRACK"}, 2, ["224000", "3:50"])
        src = SimpleNamespace(name="MusicBrainz", search=lambda values: [{"_url": "rel-1", "Album": values[0],
                                                                          "Score": "100", "Tracks": "2"}],
                              album=lambda row: found)
        server = mcpserver.build(survey.Roots([self.root]), sources=(src, []))

        async def go():
            async with Client(server) as c:
                return (await c.call_tool("search_musicbrainz", {"album": "Revelation", "artist": "Band"}),
                        await c.call_tool("musicbrainz_release", {"release_id": "rel-1"}))
        hits, release = anyio.run(go)
        self.assertEqual(hits.structured_content["releases"][0]["release_id"], "rel-1")
        self.assertEqual(release.structured_content["fields"]["ALBUM"], "Revelations")
        self.assertEqual(release.structured_content["tracks"][1], {"disc": "", "track": "2", "title": "Two",
                                                                   "artist": "", "length": "3:50"})
        self.assertEqual(release.structured_content["tracks"][0]["length"], "3:44")      # milliseconds from MusicBrainz


class StdioTests(unittest.TestCase):
    """The real program over stdin/stdout, with a real file that must stay as it was."""

    def test_list_and_read_over_stdio_without_changing_the_file(self):
        import hashlib
        import shutil
        import subprocess
        import sys
        from mcp import StdioServerParameters
        from mcp.client.session import ClientSession
        from mcp.client.stdio import stdio_client
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg not available")
        root = tempfile.mkdtemp()
        folder = os.path.join(root, "Band - (2020) - Album")
        os.makedirs(folder)
        path = os.path.join(folder, "01 - Song.mp3")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                        "-c:a", "libmp3lame", "-metadata", "title=Song", "-metadata", "album=Album",
                        "-metadata", "artist=Band", "-metadata", "date=2020-05-01", path], check=True)

        def state():
            with open(path, "rb") as fh:
                return os.path.getmtime(path), hashlib.sha256(fh.read()).hexdigest()
        before = state()
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen",
               "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}
        params = StdioServerParameters(command=sys.executable, env=env,
                                       args=["-m", "psytags.mcpserver", "mcp", "--read", root])

        async def go():
            with anyio.fail_after(60):
                async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
                    await s.initialize()
                    albums = await s.call_tool("list_albums", {"folder": root})
                    read = await s.call_tool("read_tags", {"paths": [path]})
                    issues = await s.call_tool("find_issues", {"folder": root})
                    return albums.structured_content, read.structured_content, issues.structured_content
        albums, read, issues = anyio.run(go)
        self.assertEqual(albums["albums"][0]["title"], "Band - Album")
        self.assertEqual(read["result"][0]["fields"]["TITLE"], ["Song"])
        self.assertIn("year", {i["check"] for i in issues["albums"][0]["issues"]})
        self.assertEqual(state(), before)


if __name__ == "__main__":
    unittest.main()
