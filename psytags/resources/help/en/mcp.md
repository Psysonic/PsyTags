# Remote control (MCP)

PsyTags can be used by another program on your computer that speaks the Model Context Protocol (MCP), such as an assistant you chat with. That program can look at your albums, find mistakes in the tags and try out what the automatic run would do with an album. With live control it also works right in the open PsyTags window, and you see every step.

| Try live control on copies of a few albums first. It writes to your files just like a click on the button would. |
|---|

## Two ways

**Read only** (`--read`): the program looks at the files on disk. It changes no file, not even its modification date. PsyTags does not need to be running.

**Live** (`--live`): the program also works in the open PsyTags window. It opens folders, selects albums and starts steps such as **All albums automatically**. PsyTags must be running.

## Setting it up

The MCP program starts PsyTags' command line `psytags-cli` itself. Add an MCP server there with this command:

```
psytags-cli mcp --read <folder> [--read <another folder>] [--live]
```

`psytags-cli` lies next to the app:

| System | Path |
|---|---|
| Windows | `%LOCALAPPDATA%\Programs\PsyTags\psytags-cli.exe` (installed for all users: `C:\Program Files\PsyTags\psytags-cli.exe`) |
| macOS | `/Applications/PsyTags.app/Contents/MacOS/psytags-cli` |
| Linux (.deb, .rpm) | `/usr/bin/psytags-cli` |

Many MCP programs take the setting as JSON. An example for Windows, with the folder `C:\Users\Name\Music`:

```json
{
  "mcpServers": {
    "psytags": {
      "command": "C:\\Users\\Name\\AppData\\Local\\Programs\\PsyTags\\psytags-cli.exe",
      "args": ["mcp", "--read", "C:\\Users\\Name\\Music", "--live"]
    }
  }
}
```

Without `--live` it only reads. Give `--read` for every folder the program may see. PsyTags refuses everything outside these folders, in live control too.

## What the program can read

| Tool | What it does |
|---|---|
| `allowed_folders` | Names the allowed folders. |
| `list_albums` | Lists the albums of a folder with title, number of files and whether every file has a MusicBrainz album ID. |
| `read_tags` | Shows all fields, length, bitrate, format and covers of single files. |
| `find_issues` | Looks for mistakes without the internet: a date instead of a year, no cover, no genres, no album ID, missing or doubled track numbers, unreadable files. |
| `check_album` | Asks MusicBrainz and, when a token is entered, Discogs like the automatic run and says which edition it would take, which titles and numbers each file would get and what would be left over. Writes nothing. |
| `check_folder` | The same for every album of a folder, with the numbers of the [summary](help:summary): done, to check, open. |
| `search_musicbrainz` | Searches MusicBrainz with words of your choice for album and band and lists the editions like the app's list of matches. |
| `musicbrainz_release` | Shows one edition with all its values and every track with its length, to compare with the files. |

With `source: "musicbrainz"`, `check_album` and `check_folder` ask MusicBrainz alone, without Discogs.

musicbrainz.org answers only one request per second, so `check_folder` takes longer for many albums, except with an [own server](help:sources).

## Live control

With `--live` these tools are added:

| Tool | What it does |
|---|---|
| `live_status` | The state of the window: open folder, number of files and of selected files, whether PsyTags is busy, the status message, the next undo step and the result of the last automatic run. |
| `live_files` | The files of the list with album, title, track number and whether they are selected. |
| `live_open` | Opens a folder like **Open folder**, or adds it like **Add folder**. |
| `live_select` | Selects an album, single files or everything. |
| `live_run` | Starts a step like a click on its button: All albums automatically, MusicBrainz, Numbers, Cover, Genres, Moods and Rename, each for the selection or for all, plus Undo, Redo and the summary. |
| `live_set_tags` | Writes fields to the files of an album, such as the right album title. An empty value removes the field. |
| `live_apply_release` | Tags an album from a chosen MusicBrainz edition like the automatic run: files matched by title and length, then numbers, cover and genres as the options say. It writes only when the match is certain. |
| `live_cancel` | Stops a running step that shows a progress window, like its **Cancel** button. |

## When an album is not found

With these tools an agent can find out why, the way you would by hand. You tell it what to do in your request, for example: "Tag everything from MusicBrainz. Look into whatever is not found: are band and album title right?"

1. `check_album` with `source: "musicbrainz"` shows whether MusicBrainz alone finds the album, and why not.
2. `search_musicbrainz` searches with other spellings, or with the real album title the agent looked up itself. Often the album tag says something else, such as a song title.
3. `musicbrainz_release` compares the tracks and lengths of an edition with the files.
4. `live_set_tags` corrects wrong tags, `live_apply_release` tags the album from the edition that fits.

Each of these is a step of its own for **Undo**.

This is how you see what happens:

- While a program is connected, **Remote control** shows at the top next to **Undo**.
- The button of a step that was started lights up for a moment, and the status line names the step.
- You answer the windows that open: the rename preview, the list of matches, the summary at the end of a run. While one is open, the program starts no new step.
- **Undo** (Ctrl+Z) takes back every change, just as after your own click.

**Disconnect** in the notice ends the connection. After that PsyTags takes no remote control until it starts again.

## Safety

- Only programs on this computer and under your user account get in. Nothing works over the network.
- PsyTags puts a new key into its settings folder at every start. Without this key it refuses every connection.
- Only one program can be connected at a time.
- Remote control can only do what you can do in the window: start steps, change tags, take an edition. It cannot delete files, change options or open folders outside `--read`.
- While the tag panel holds unsaved input, remote control writes nothing until you save or discard it.

## When it gets stuck

**"PsyTags is not running":** start PsyTags and try again. Live control needs the open window.

**"PsyTags is busy":** a step is still running, the files are still loading, or a window is waiting for you. Close the window, then it goes on.

**"The user ended the remote control":** you pressed **Disconnect**. It works again after PsyTags restarts.

**"Outside the allowed folders":** the folder is missing from the `--read` folders. Add it in the MCP program.
