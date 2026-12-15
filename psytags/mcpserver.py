"""PsyTags as an MCP server (stdio): look at albums, their tags and what the automatic would
choose, without writing anything. Started by ``psytags-cli mcp --read <folder>``. With
``--live`` it also works in the open PsyTags window, where the user sees every step.
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__, survey
from .liveclient import STEPS, LiveClient, LiveError

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)
# The look-ups ask MusicBrainz and the second sources: their answers can change.
LOOKUP = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=False, openWorldHint=True)

# The live tools act in the window: what the user would do by hand, every write undoable.
LIVE_LOOK = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)
LIVE_ACT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True)
Step = Literal[tuple(STEPS)]  # type: ignore[valid-type]
Source = Literal["all", "musicbrainz"]

LIVE_INSTRUCTIONS = (
    " To find out why an album was not found, search_musicbrainz with other spellings or the "
    "album's real title, compare with musicbrainz_release, correct tags with live_set_tags or "
    "tag it from a chosen release with live_apply_release."
    " The live_ tools work in the open PsyTags window, so the user watches every step: open a "
    "folder, select an album, start a step as if its button were clicked. A step answers at once; "
    "poll live_status until busy is empty, then read last_run for the result of an automatic run. "
    "Windows that open (rename preview, summary, hit list) are answered by the user; while one is "
    "open no new step starts. Every write can be taken back with the step undo. The user can end "
    "the connection with 'Trennen' in the window."
)

INSTRUCTIONS = (
    "PsyTags is a tag editor for music albums. These tools only read: they never change a file. "
    "Paths must lie inside the folders the server was started with (see allowed_folders). "
    "check_album and check_folder ask MusicBrainz (one request per second on musicbrainz.org, no limit on an "
    "own server set in the options) and the second sources "
    "the app has set up, exactly as the app's 'Alle Alben automatisch' would, and say per album "
    "whether it would be done, to check (files without a track left over) or open, and why."
)


def build(roots: survey.Roots, prefer_digital: bool = True, sources=None, live=None) -> MCPServer:
    """``live`` is a LiveClient (or a stand-in) when the window may be controlled."""
    mcp = MCPServer("PsyTags", version=__version__,
                    instructions=INSTRUCTIONS + (LIVE_INSTRUCTIONS if live is not None else ""))

    def allowed(path: str) -> str:
        try:
            return roots.check(path)
        except ValueError as e:
            raise ToolError(str(e)) from None

    @mcp.tool(annotations=READ_ONLY)
    def allowed_folders() -> list[str]:
        """The folders this server may read."""
        return list(roots.folders)

    @mcp.tool(annotations=READ_ONLY)
    def list_albums(folder: str) -> dict[str, Any]:
        """The albums in a folder and its subfolders: folder, title, number of files and whether
        every file has a MusicBrainz release id."""
        return survey.list_albums(allowed(folder))

    @mcp.tool(annotations=READ_ONLY)
    def read_tags(paths: list[str]) -> list[dict]:
        """All tag fields, length, bitrate, codec and covers (type, size) of audio files."""
        return survey.read_tags([allowed(p) for p in paths])

    @mcp.tool(annotations=READ_ONLY)
    def find_issues(folder: str) -> dict[str, Any]:
        """Checks without network for every album below a folder: YEAR or ORIGYEAR not a plain
        year, files without cover, genre or release id, missing or doubled track numbers,
        unreadable files. Only albums with an issue are listed."""
        return survey.find_issues(allowed(folder))

    def probe(albums, source: str):
        chosen = sources
        if source == "musicbrainz":                     # MusicBrainz alone, no second source
            from .websources import musicbrainz
            chosen = ((sources or (musicbrainz.Source(), []))[0], [])
        return survey.probe(albums, prefer_digital, chosen)

    @mcp.tool(annotations=LOOKUP)
    def check_album(folder: str, source: Source = "all") -> dict[str, Any]:
        """What the automatic would do with the album(s) whose own folder this is (disc folders
        such as CD1 included): the release it would take, the new titles and numbers per file,
        files without a track, or why it would leave the album open. source="musicbrainz" asks
        MusicBrainz alone, without the second sources. Writes nothing."""
        folder = allowed(folder)
        albums = survey.albums_in(folder, survey.load_albums(folder))
        if not albums:
            raise ToolError(f"No album in this folder: {folder}")
        return probe(albums, source)

    @mcp.tool(annotations=LOOKUP)
    def check_folder(folder: str, source: Source = "all") -> dict[str, Any]:
        """check_album for every album below a folder, with the counts the app's summary shows
        (done, to check, open). Takes a while for many albums: MusicBrainz answers once a second."""
        return probe(survey.load_albums(allowed(folder)), source)

    @mcp.tool(annotations=LOOKUP)
    def search_musicbrainz(album: str, artist: str) -> dict[str, Any]:
        """Search MusicBrainz with words of your choice, e.g. another spelling of the band or the
        album's real title: the releases with score, track count, date, country, format, label and
        release_id, as the app's hit list shows them. A search without any hit is asked once more
        with a letter or two of leeway per word."""
        return lookup(lambda: survey.search_musicbrainz(album, artist, sources[0] if sources else None))

    @mcp.tool(annotations=LOOKUP)
    def musicbrainz_release(release_id: str) -> dict[str, Any]:
        """One MusicBrainz release: its values for the whole album (ALBUM, ALBUMARTIST, YEAR,
        PUBLISHER and more) and every track with disc, number, title, artist and length, to
        compare with the files before live_apply_release."""
        return lookup(lambda: survey.musicbrainz_release(release_id, sources[0] if sources else None))

    if live is not None:
        _live_tools(mcp, live, allowed)
    return mcp


def lookup(fn):
    from .websources import http
    try:
        return fn()
    except http.FetchError as e:
        raise ToolError(str(e).splitlines()[0] or "MusicBrainz did not answer.") from None


def _live_tools(mcp: MCPServer, live, allowed) -> None:
    def call(cmd: str, **args):
        try:
            return live.call(cmd, **args)
        except LiveError as e:
            raise ToolError(str(e)) from None

    @mcp.tool(annotations=LIVE_LOOK)
    def live_status() -> dict[str, Any]:
        """The open window: folder, number of files and selected files, busy (empty when a new
        step can start, else why not), the status message, the next undo and redo step, and
        last_run with done, to check, open and every album of the last automatic run."""
        return call("status")

    @mcp.tool(annotations=LIVE_LOOK)
    def live_files(offset: int = 0, limit: int = 200) -> dict[str, Any]:
        """The files in the window's list (path, album folder, artist, album, title, track,
        selected), up to 1000 at a time."""
        return call("list_files", offset=offset, limit=limit)

    @mcp.tool(annotations=LIVE_ACT)
    def live_open(folder: str, add: bool = False) -> dict[str, Any]:
        """Open a folder in the window like "Ordner öffnen"; add=True adds it to the list like
        "Ordner hinzufügen". Loading runs on; live_status says when it is done."""
        allowed(folder)                          # checked; the window shows the path as given
        return call("load", paths=[os.path.abspath(folder)], add=add)

    @mcp.tool(annotations=LIVE_LOOK)
    def live_select(folder: str = "", paths: list[str] | None = None, everything: bool = False) -> dict[str, Any]:
        """Select files in the list: every file of the album whose own folder this is, the
        given files, or everything. Nothing matching clears the selection."""
        if folder:
            folder = allowed(folder)
        return call("select", folder=folder, paths=[allowed(p) for p in paths or []], everything=everything)

    @mcp.tool(annotations=LIVE_ACT)
    def live_run(step: Step) -> dict[str, Any]:
        """Start a step in the window, as a click on its button: auto_all ("Alle Alben
        automatisch"), musicbrainz, numbers, covers, genres, moods, rename (each on the
        selection, or with _all on the whole list), undo, redo, summary. Rename opens its
        preview for the user to confirm."""
        return call("run", step=step)

    @mcp.tool(annotations=LIVE_ACT)
    def live_set_tags(fields: dict[str, str | list[str]], folder: str = "", paths: list[str] | None = None) -> dict[str, Any]:
        """Write tag fields to the listed files of an album (its own folder) or to the given files,
        e.g. {"ALBUM": "Real Title"}; an empty value removes the field. One undo step. Use it to
        correct a wrong artist or album title before searching again."""
        if folder:
            folder = allowed(folder)
        return call("set_tags", fields=fields, folder=folder, paths=[allowed(p) for p in paths or []])

    @mcp.tool(annotations=LIVE_ACT)
    def live_apply_release(folder: str, release_id: str) -> dict[str, Any]:
        """Tag the album whose own folder this is from this MusicBrainz release, like the automatic
        would: files matched to the tracks by title and length, then numbers, cover and genres as
        the options say. Only a certain match is written; else last_result names the reason.
        Answers at once; poll live_status until busy is empty, then read last_result. One undo step."""
        return call("apply_release", folder=allowed(folder), release_id=release_id)

    @mcp.tool(annotations=LIVE_ACT)
    def live_cancel() -> dict[str, Any]:
        """Stop the running step that shows a progress window (an automatic run, moods, covers),
        as its Cancel button would. What is done so far stays and can be undone."""
        return call("cancel")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="psytags-cli")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("mcp", help="run the MCP server on stdin/stdout")
    serve.add_argument("--read", action="append", required=True, metavar="FOLDER",
                       help="a folder the server may read (repeat for several)")
    serve.add_argument("--live", action="store_true",
                       help="also work in the open PsyTags window, only in the --read folders")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    for folder in args.read:
        if not os.path.isdir(folder):
            parser.error(f"not a folder: {folder}")

    from . import config
    from .i18n import set_language
    opts = config.Options.load()
    set_language(config.ui_language(opts))
    build(survey.Roots(args.read), opts.prefer_digital, live=LiveClient() if args.live else None).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
