"""PsyTags as an MCP server (stdio): look at albums, their tags and what the automatic would
choose, without writing anything. Started by ``psytags-cli mcp --read <folder>``.
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__, survey

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)
# The look-ups ask MusicBrainz and the second sources: their answers can change.
LOOKUP = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=False, openWorldHint=True)

INSTRUCTIONS = (
    "PsyTags is a tag editor for music albums. These tools only read: they never change a file. "
    "Paths must lie inside the folders the server was started with (see allowed_folders). "
    "check_album and check_folder ask MusicBrainz (one request per second) and the second sources "
    "the app has set up, exactly as the app's 'Alle Alben automatisch' would, and say per album "
    "whether it would be done, to check (files without a track left over) or open, and why."
)


def build(roots: survey.Roots, prefer_digital: bool = True, sources=None) -> MCPServer:
    mcp = MCPServer("PsyTags", version=__version__, instructions=INSTRUCTIONS)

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

    return mcp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="psytags-cli")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("mcp", help="run the read-only MCP server on stdin/stdout")
    serve.add_argument("--read", action="append", required=True, metavar="FOLDER",
                       help="a folder the server may read (repeat for several)")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    for folder in args.read:
        if not os.path.isdir(folder):
            parser.error(f"not a folder: {folder}")

    from . import config
    from .i18n import set_language
    opts = config.Options.load()
    set_language(config.ui_language(opts))
    build(survey.Roots(args.read), opts.prefer_digital).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
