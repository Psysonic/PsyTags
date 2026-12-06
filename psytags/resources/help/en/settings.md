# Options

**Options** (Ctrl+O) has four pages, chosen with the cards at the top. The **setup assistant** in the ≡ menu leads through the most important things step by step and can be opened again at any time.

**Automatic** shows the steps of **All albums automatically** in their order. Every step except Tags has a switch; the run leaves out what is switched off. Numbers and cover also apply after a manual search.

| Step | What you set |
|---|---|
| 1 Moods | Whether the run analyzes the moods first, how many a song gets |
| 2 Tags | The order of the sources with a button to change it; whether comments are deleted on import (default: off), year only or the full release date, whether digital releases are preferred |
| 3 Numbers | Whether track and disc numbers are written, their format |
| 4 Cover | Whether covers are fetched, sources and their order, whether existing covers are replaced, minimum size |
| 5 Genres | Last.fm on or off |

| Page | What you set |
|---|---|
| Accounts and sources | Order of the tag sources, Discogs token, Last.fm API key, [cover plugins](help:plugins) |
| Files | ID3 version for MP3, additional ID3v1, read subfolders, save automatically when the selection changes, leave the modification date of files alone |
| Program | Language and theme, they apply at once; updates |

With **Replace existing covers** off, albums that already have a cover keep it. A cover you fetch by hand always replaces the old one.

Behind the Last.fm and Discogs fields, a green check mark shows that the server accepts the key. A red cross means: not accepted, or the server cannot be reached right now.

**Open settings folder** in the ≡ menu shows where PsyTags keeps its settings.

## Updates

At start PsyTags asks GitHub for a new version, at most once a day; drafts and prereleases do not count. If there is one, a window shows what is new. **Update now** downloads the file, compares it with the checksum GitHub names for the release and then restarts PsyTags; you are asked about unsaved tags first. On Windows the setup installs without a window, on macOS PsyTags replaces itself where it is, an AppImage replaces its file. Packages (deb, rpm) are updated by the package manager; the window shows the way to the release.

**Skip this version** no longer reports exactly this version, **Later** asks again the next day. Without internet PsyTags stays quiet. Under Options → Program the check at start can be switched off; **Check now** there and **Check for updates…** in the ≡ menu ask at once.

After an update, the hint **New in …** sits at the top right. A click opens **What's new** with two tabs: **Highlights** says in plain words what the version brings, **Changelog** lists the technical changes. × dismisses the hint for this version. **What's new…** in the ≡ menu opens the window at any time; under Options → Program the hint can be switched off.
