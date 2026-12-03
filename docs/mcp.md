# PsyTags and MCP

PsyTags can be used by another program on your computer that speaks the [Model Context Protocol](https://modelcontextprotocol.io) (MCP), such as an assistant or agent you chat with. That program can look at your albums, find mistakes in the tags and try out what the automatic run would do. With live control it also works in the open PsyTags window, and you watch every step.

The same guide is part of the help in the program: **Menu → Help → Remote control (MCP)**.

> Try live control on copies of a few albums first. It writes to your files just like a click on the button would.

- [Setting it up](#setting-it-up)
- [Reading](#reading)
- [Live control](#live-control)
- [Example workflows](#example-workflows)
- [Safety](#safety)
- [When it gets stuck](#when-it-gets-stuck)

## Setting it up

The MCP program starts `psytags-cli`, which lies next to the app:

| System | Path |
|---|---|
| Windows | `%LOCALAPPDATA%\Programs\PsyTags\psytags-cli.exe` (installed for all users: `C:\Program Files\PsyTags\psytags-cli.exe`) |
| macOS | `/Applications/PsyTags.app/Contents/MacOS/psytags-cli` |
| Linux (.deb, .rpm) | `/usr/bin/psytags-cli` |

```
psytags-cli mcp --read <folder> [--read <another folder>] [--live]
```

| Option | Meaning |
|---|---|
| `--read <folder>` | A folder the program may see, with everything below it. Give it once per folder. Everything outside is refused, in live control too. |
| `--live` | Also work in the open PsyTags window. Without it the server only reads, and PsyTags does not need to be running. |

Many MCP programs take the setting as JSON:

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

The server talks over stdin and stdout.

## Reading

These tools change no file, not even its modification date.

| Tool | What it does |
|---|---|
| `allowed_folders` | The allowed folders. |
| `list_albums` | The albums of a folder with title, number of files and whether every file has a MusicBrainz album ID. |
| `read_tags` | All fields, length, bitrate, format and covers of single files. |
| `find_issues` | Mistakes found without the internet: a date instead of a year, no cover, no genres, no album ID, missing or doubled track numbers, unreadable files. |
| `check_album` | What the automatic run would do with an album: the edition it would take, the new titles and numbers per file, what would be left over, or why the album would stay open. |
| `check_folder` | The same for every album of a folder, with the counts of the summary: done, to check, open. |
| `search_musicbrainz` | MusicBrainz searched with words of your choice for album and band, listed like the app's matches, each with its `release_id`. |
| `musicbrainz_release` | One edition with all its values for the album and every track with disc, number, title, artist and length. |

`check_album` and `check_folder` ask MusicBrainz and Discogs when a token is set up in PsyTags, as the automatic run does. With `source: "musicbrainz"` they ask MusicBrainz alone. MusicBrainz answers once a second, so a folder with many albums takes a while. A search without any hit is asked once more with a letter or two of leeway per word, so "Revelation" still finds "Revelations".

## Live control

With `--live` and PsyTags running, these tools are added:

| Tool | What it does |
|---|---|
| `live_status` | Open folder, number of files and selected files, `busy` (empty when a new step can start, else why not), the status message, the next undo and redo step, `last_run` with every album of the last automatic run, and `last_result` of the last `live_apply_release`. |
| `live_files` | The files of the list with album folder, artist, album, title, track number and selection, up to 1000 at a time. |
| `live_open` | Opens a folder like **Open folder**, or adds it like **Add folder**. |
| `live_select` | Selects an album (by its own folder), single files or everything. |
| `live_run` | Starts a step like a click on its button: `auto_all` (All albums automatically), `musicbrainz`, `numbers`, `covers`, `genres`, `moods`, `rename`, each for the selection or with `_all` for the whole list, plus `undo`, `redo` and `summary`. |
| `live_set_tags` | Writes fields to the files of an album or to single files, such as `{"ALBUM": "Real Title"}`; an empty value removes a field. |
| `live_apply_release` | Tags an album from a chosen MusicBrainz edition like the automatic run: files matched by title and length, then numbers, cover and genres as the options say. It writes only when the match is certain; otherwise `last_result` names the reason. |
| `live_cancel` | Stops a running step that shows a progress window, like its **Cancel** button. What is done so far stays. |

How it behaves:

- `live_run`, `live_open` and `live_apply_release` answer at once. Poll `live_status` until `busy` is empty, then read the result.
- While a program is connected, a **Remote control** chip shows next to **Undo**. **Disconnect** ends the connection until PsyTags starts again.
- The button of a started step lights up for a moment, and the status line names the step.
- The user answers the windows that open, such as the rename preview, the list of matches or the summary at the end of a run. While one is open, no new step starts.
- Every write is a step of its own for **Undo**.

## Example workflows

You tell the agent in your own words how you want to work; PsyTags only offers the tools. These are starting points, change them to your liking.

### 1. Tag a folder from MusicBrainz and find out what went wrong

> Open `C:\Users\Name\Music\New` in PsyTags and run "All albums automatically". Then go through the summary: every album that stayed open, or was tagged from Discogs, try again with MusicBrainz alone. If MusicBrainz does not find it, find out why: look up the band and the album on the web, check whether the album tag is really the album's title and not a song title, whether the band is spelled right, whether the number of tracks fits. Search MusicBrainz with what you found, compare the tracks and lengths, and if an edition fits, correct the tags and tag the album from it. Take Discogs only when MusicBrainz really has nothing, and tell me which albums those are.

Tools: `live_open`, `live_run` (`auto_all`), `live_status`, `check_album` with `source: "musicbrainz"`, `search_musicbrainz`, `musicbrainz_release`, `live_set_tags`, `live_apply_release`.

### 2. Look at a collection without changing anything

> Go through `C:\Users\Name\Music` and give me a list of what is wrong: albums without a MusicBrainz ID, dates instead of years, missing covers or genres, gaps in the track numbers. For the albums without an ID, tell me what the automatic run would choose and which ones it would leave open. Do not change anything.

Tools: `list_albums`, `find_issues`, `check_folder`. No `--live` needed.

### 3. A careful run, one album at a time

> Open the folder in PsyTags. Take the albums one by one: show me what the automatic run would choose, and tag the album only after I say yes. When everything is tagged, rename all files and wait for me to confirm the preview.

Tools: `live_open`, `check_album`, `live_select`, `live_run` (`musicbrainz`, then `rename_all`), `live_status`.

## Safety

- Only programs on this computer and under your user account get in. Nothing works over the network.
- PsyTags puts a new key into its settings folder at every start. Without this key it refuses every connection.
- Only one program can be connected at a time.
- Remote control can only do what you can do in the window: start steps, change tags, take an edition. It cannot delete files, change options or open folders outside `--read`.
- While the tag panel holds unsaved input, remote control writes nothing until you save or discard it.

## When it gets stuck

| Message | What to do |
|---|---|
| "PsyTags is not running" | Start PsyTags and try again. Live control needs the open window. |
| "PsyTags is busy" | A step is still running, the files are still loading, or a window is waiting for the user. Close the window, then it goes on. |
| "The user ended the remote control" | **Disconnect** was pressed. It works again after PsyTags restarts. |
| "Outside the allowed folders" | The folder is missing from the `--read` folders. Add it in the MCP program. |
| "The tag panel holds input that is not saved yet" | Save or discard the input in the tag panel. |
