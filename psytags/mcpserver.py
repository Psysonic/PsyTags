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

LIVE_INSTRUCTIONS = (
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
    "check_album and check_folder ask MusicBrainz (one request per second) and the second sources "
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

    def probe(albums):
        return survey.probe(albums, prefer_digital, sources)

    @mcp.tool(annotations=LOOKUP)
    def check_album(folder: str) -> dict[str, Any]:
        """What the automatic would do with the album(s) whose own folder this is (disc folders
        such as CD1 included): the release it would take, the new titles and numbers per file,
        files without a track, or why it would leave the album open. Writes nothing."""
        folder = allowed(folder)
        albums = survey.albums_in(folder, survey.load_albums(folder))
        if not albums:
            raise ToolError(f"No album in this folder: {folder}")
        return probe(albums)

    @mcp.tool(annotations=LOOKUP)
    def check_folder(folder: str) -> dict[str, Any]:
        """check_album for every album below a folder, with the counts the app's summary shows
        (done, to check, open). Takes a while for many albums: MusicBrainz answers once a second."""
        return probe(survey.load_albums(allowed(folder)))

    if live is not None:
        _live_tools(mcp, live, allowed)
    return mcp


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
        return call("load", paths=[allowed(folder)], add=add)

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
