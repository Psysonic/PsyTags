<!-- psy-suite:start -->
<p align="center"><sub>Part of the <b>Psy Suite</b></sub></p>
<table align="center">
  <tr>
    <td align="center" valign="top" width="25%">
      <a href="https://github.com/Psysonic/psysonic"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Psysonic/psysonic/main/.github/psy-suite/psysonic-dark.svg"><img src="https://raw.githubusercontent.com/Psysonic/psysonic/main/.github/psy-suite/psysonic-light.svg" alt="Psysonic" height="28"></picture></a><br>
      <sub>Desktop music player for Navidrome and Subsonic</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://github.com/Psysonic/psysonic-mobile"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Psysonic/psysonic-mobile/main/.github/psy-suite/psysonic-mobile-dark.svg"><img src="https://raw.githubusercontent.com/Psysonic/psysonic-mobile/main/.github/psy-suite/psysonic-mobile-light.svg" alt="Psysonic Mobile" height="28"></picture></a><br>
      <sub>Psysonic on iPhone, iPad and Android (beta)</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://github.com/Psysonic/psysonic-hub"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Psysonic/psysonic-hub/main/.github/psy-suite/psysonic-hub-dark.svg"><img src="https://raw.githubusercontent.com/Psysonic/psysonic-hub/main/.github/psy-suite/psysonic-hub-light.svg" alt="Psysonic Hub" height="28"></picture></a><br>
      <sub>Hand playback between your devices and control them from any of them</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://github.com/Psysonic/PsyAudio"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Psysonic/PsyAudio/main/.github/psy-suite/psyaudio-dark.svg"><img src="https://raw.githubusercontent.com/Psysonic/PsyAudio/main/.github/psy-suite/psyaudio-light.svg" alt="PsyAudio" height="28"></picture></a><br>
      <sub>Bit-perfect CD ripper and audio converter</sub>
    </td>
  </tr>
</table>
<!-- psy-suite:end -->

<br><br>
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/psy-suite/psytags-dark.svg">
    <img src=".github/psy-suite/psytags-light.svg" alt="PsyTags" width="360">
  </picture>
</h1>

PsyTags is a tag editor for music collections. It runs on Windows, Linux and macOS, and its interface is available in English and German.

The main window has a file list and a tag panel. One command tags every loaded album, and each step can also be run on its own. Moods are determined locally from the audio.

PsyTags is young. Downloads for Windows, Linux and macOS are on the [Releases](https://github.com/Psysonic/PsyTags/releases) page.

![Main window of PsyTags with the file list on the left and the tag panel on the right](docs/screenshot.png)

## Why PsyTags

For about 25 years Mp3tag by Florian Heidenreich has been one of the programs I use most. What I came to miss was automation for a large collection. PsyTags is built for my own workflow first: it does as much as possible on its own, and the final check stays as simple and clear as in Mp3tag, which inspired it. I am grateful for those years and for that inspiration.

PsyTags is an independent project and is not affiliated with or endorsed by Mp3tag or its author.

## Before you start

PsyTags writes to your music files and renames them. Try it on copies of a few albums first.

Undo (Ctrl+Z, on a Mac ⌘Z) reverts tag changes and renames while the program is running. Deleted files always go to the recycle bin.

## Usage

1. Open a folder (Ctrl+D).
2. Run **All albums automatically** (Ctrl+Alt+B).
3. Check the summary and finish whatever stayed open.
4. Rename the files with **All** in the Rename step. **Selection** (Alt+1) renames only the selected files.

F1 opens the help, which covers every feature.

On a Mac, Ctrl is the Command key (⌘) and Alt the Option key (⌥); the step bar and the help show the Mac symbols. Showing the Tag Panel, adding a folder and switching between panel, search and list use the Control key there (⌃Q, ⌃H, ⌃⇥), since macOS keeps ⌘Q, ⌘H and ⌘⇥ for itself.

## The automatic run

For each album in the list, in this order:

| Step | Result |
|---|---|
| Moods | Each song is analyzed and the MOOD field is written. |
| MusicBrainz | The matching release is looked up and the tags are written. If it stays open, Discogs and then Beatport are asked, as far as they are set up. |
| Numbers | Track and disc numbers are written. |
| Cover | The enabled cover sources are asked in order. |
| Genres | Genres are fetched from Last.fm. |

An album is only tagged when the match is certain. A release must have a file for every track, matched by title. Otherwise the album stays unchanged apart from its moods, and the summary lists it as open.

## MCP server

PsyTags can be used by another program on your computer that speaks the [Model Context Protocol](https://modelcontextprotocol.io) (MCP). That program can look at your albums, find mistakes in the tags and try out what the automatic run would do. With live control it also works in the open PsyTags window, and you watch every step.

> Try live control on copies of a few albums first. It writes to your files just like a click on the button would.

### Setting it up

The MCP program starts `psytags-cli`, which lies next to the app:

| System | Path |
|---|---|
| Windows | `%LOCALAPPDATA%\Programs\PsyTags\psytags-cli.exe` (installed for all users: `C:\Program Files\PsyTags\psytags-cli.exe`) |
| macOS | `/Applications/PsyTags.app/Contents/MacOS/psytags-cli` |
| Linux (.deb, .rpm) | `/usr/bin/psytags-cli` |

```
psytags-cli mcp --read <folder> [--read <another folder>] [--live]
```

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

Give `--read` for every folder the program may see; everything outside is refused. Without `--live` the server only reads and PsyTags does not need to be running.

### Reading

| Tool | What it does |
|---|---|
| `allowed_folders` | The allowed folders. |
| `list_albums` | The albums of a folder with title, number of files and whether every file has a MusicBrainz album ID. |
| `read_tags` | All fields, length, bitrate, format and covers of single files. |
| `find_issues` | Mistakes found without the internet: a date instead of a year, no cover, no genres, no album ID, missing or doubled track numbers, unreadable files. |
| `check_album` | What the automatic run would do with an album: the edition it would take, the new titles and numbers per file, what would be left over, or why the album would stay open. |
| `check_folder` | The same for every album of a folder, with the counts of the summary: done, to check, open. |
| `search_musicbrainz` | MusicBrainz searched with words of your choice for album and band, listed like the app's matches. |
| `musicbrainz_release` | One edition with all its values and every track with its length. |

The read-only tools change no file, not even its modification date. `check_album` and `check_folder` ask MusicBrainz, which answers once a second, and the other sources you have set up; with `source: "musicbrainz"` they ask MusicBrainz alone.

### Live control

With `--live` and PsyTags running, these tools are added:

| Tool | What it does |
|---|---|
| `live_status` | Open folder, number of files and selected files, whether PsyTags is busy, the status message, the next undo step and the result of the last automatic run. |
| `live_files` | The files of the list with album, title, track number and selection. |
| `live_open` | Opens a folder like **Open folder**, or adds it like **Add folder**. |
| `live_select` | Selects an album, single files or everything. |
| `live_run` | Starts a step like a click on its button: All albums automatically, MusicBrainz, Numbers, Cover, Genres, Moods and Rename, for the selection or for all, plus Undo, Redo and the summary. |
| `live_set_tags` | Writes fields to the files of an album, such as the right album title; an empty value removes a field. |
| `live_apply_release` | Tags an album from a chosen MusicBrainz edition like the automatic run, and only when the match is certain. |
| `live_cancel` | Stops a running step that shows a progress window. |

- While a program is connected, a **Remote control** chip shows next to **Undo**. **Disconnect** ends the connection until PsyTags starts again.
- The button of a started step lights up for a moment, and the status line names the step.
- You answer the windows that open, such as the rename preview or the summary. While one is open, no new step starts.
- **Undo** takes back every change.
- Only programs on this computer and under your user account get in, with a key PsyTags creates at every start. One program at a time, nothing over the network.

### When an album is not found

These tools let an agent find out why, the way you would by hand. What it should do is up to your request, for example: "Tag everything from MusicBrainz. Look into whatever is not found: are band and album title right?" It can ask MusicBrainz alone with `check_album`, search other spellings or the real album title with `search_musicbrainz`, compare tracks and lengths with `musicbrainz_release`, correct tags with `live_set_tags` and tag the album with `live_apply_release`. Each of these is a step of its own for Undo.

## Moods

The analysis uses two models of about 20 MB, downloaded on first use. No audio leaves your computer. The result is written to MOOD and no later step overwrites it. Options lets you choose between few, normal and many moods per song.

## Services

| Service | Used for | Setup |
|---|---|---|
| MusicBrainz | Tags | None |
| Cover Art Archive | Covers | None |
| Discogs | Second source for albums MusicBrainz leaves open, text only | Free personal token |
| Beatport | Third source for open albums, with BPM and key; covers | Own API access, granted by Beatport only on request |
| Last.fm | Genres | None, the release packages bring a key. Builds from source need their own (Last.fm Pro) |

More cover sources can be added as plugins. The help describes the format.

## Supported formats

AAC, AIFF, APE, DSF, FLAC, M4A, M4B, MP2, MP3, MP4, MPC, OGG, Opus, Speex, TAK, TTA, WAV, WMA, WavPack

## Installation

Download from the [Releases](https://github.com/Psysonic/PsyTags/releases) page:

- **Windows 10 and 11:** `PsyTags-Setup-<version>.exe`. It installs for your user without admin rights; the first page also offers an installation for all users. Your settings stay when you uninstall. The installer and the app are signed.
- **Debian, Ubuntu, Mint:** `psytags_<version>_amd64.deb`, installed with `sudo apt install ./psytags_<version>_amd64.deb`.
- **Fedora, openSUSE:** `psytags-<version>-1.x86_64.rpm`, installed with `sudo dnf install ./psytags-<version>-1.x86_64.rpm` or `sudo zypper install`.
- **Other Linux:** `PsyTags-<version>-x86_64.AppImage`. Make it executable (`chmod +x`) and start it.
- **macOS 13 or newer:** `PsyTags-<version>-macOS-arm64.dmg` for Apple Silicon (M1 and later), `PsyTags-<version>-macOS-x86_64.dmg` for Intel. Open it and drag PsyTags into Applications. The app is signed and notarized by Apple.

All of them come with ffmpeg for the mood analysis.

## Running from source

Requires Python 3.11 or newer and, for the mood analysis, ffmpeg.

```
git clone https://github.com/Psysonic/PsyTags.git
cd PsyTags
python -m venv .venv
.venv/bin/pip install .
.venv/bin/psytags [folder ...]
```

On Windows the scripts are in `.venv\Scripts`.

## Tests

```
pip install -e .
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests
ruff check .
```

Changes go to `main` through pull requests only; [CONTRIBUTING.md](CONTRIBUTING.md) has the house rules. Every pull request runs the tests, Ruff, ShellCheck and actionlint on Linux. Building a release runs the tests on Windows and macOS (Intel and Apple Silicon) as well and builds all packages; the Linux packages are test-installed on Ubuntu and Fedora, the Mac apps are signed, notarized and checked by Gatekeeper.

## Translating PsyTags

PsyTags speaks English, German, Spanish, French, Norwegian Bokmål, Dutch, Romanian, Russian, Chinese, Japanese, Hungarian, Polish, Bulgarian, Italian, Ukrainian and Greek. It follows the system language until another one is chosen under Options → Program.

Every language other than German and English is one file in [`psytags/resources/locales/`](psytags/resources/locales): the English text on the left, the translation on the right.

```json
{
  "Save tag": "Guardar etiqueta",
  "Step {1} of {2}": "Paso {1} de {2}",
  "{1} files": { "one": "{1} archivo", "other": "{1} archivos" }
}
```

- **Improve a language:** change the text on the right and open a pull request. Keep everything in `{…}` as it is; PsyTags puts numbers and names there. A `&` marks the key of a menu entry; keep exactly one.
- **Counts** can be objects with one form per plural category of the language ([CLDR plural rules](https://www.unicode.org/cldr/charts/latest/supplemental/language_plural_rules.html)): `one` and `other` for most languages, `one`, `few`, `many` and `other` for Russian, Ukrainian and Polish, `one`, `few` and `other` for Romanian, only `other` for Chinese and Japanese.
- **What is missing:** `python packaging/i18n_report.py` shows how complete every language is; `python packaging/i18n_report.py fr` lists the missing texts of one language. A missing or empty text shows in English.
- **A new language:** `python packaging/i18n_report.py --new <code>` writes a file with every English text, ready to translate. Add the code and the language's own name to `LANGUAGES` in `psytags/i18n.py`; if its plural rules differ from English, add them to `plural_form` there.
- `python -m unittest tests.test_locales` checks the files: unknown texts, placeholders, menu keys and plural forms.

The help pages are in German and English (`psytags/resources/help/<code>/`); other languages show the English help until a folder for them exists.

## Releases

A release starts with a new version number in `psytags/__init__.py` and `pyproject.toml` and its section in `CHANGELOG.md`. Once that is on `main`, the workflow creates a release draft with the section as text and the installer, AppImage, deb, rpm and both Mac disk images attached. Publishing the draft creates the tag.

## Acknowledgements

The color themes Mocha and Latte come from Catppuccin and are licensed under MIT.

## License

Copyright (C) 2026 Psychotoxical. PsyTags is licensed under GPL-3.0-or-later; the full text is in [LICENSE](LICENSE). Forks must keep [NOTICE.md](NOTICE.md) and credit the original project.

The mood models are not part of this repository. They come from the Music Technology Group at Universitat Pompeu Fabra and are licensed under CC BY-NC-SA 4.0. The Last.fm terms allow non-commercial use only. The in-app About window lists all libraries and services with their licenses.
