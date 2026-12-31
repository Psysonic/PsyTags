# Changelog

Every version has its own section. The section of the version in `psytags/__init__.py` becomes the text of the release draft; the download table is added automatically. Changes that are not released yet collect under `## [Unreleased]`; every pull request adds an entry there, the CI checks it. The main → next workflow raises the version number and turns `[Unreleased]` into the next version's section; after the release, main gets that section through a pull request.

## [Unreleased]

## [1.8.1] - 2026-12-31

### Fixed

- PsyTags starts again on Linux systems with fontconfig 2.19, such as Arch and EndeavourOS. The package brought an older Expat along, with which the fontconfig of the system does not load ("undefined symbol: XML_GetCurrentLineNumber64"). It now uses the one of the system. Reported by Engel on Discord.
- The macOS packages state the version they need: macOS 14.4 or newer, the minimum of Qt 6.12, instead of macOS 13. On an older macOS the system now says so when PsyTags is opened.

## [1.8.0] - 2026-12-30

### Added

- Two ways to tag albums that neither MusicBrainz nor Discogs knows, both under "Search manually" in the right-click menu. "Apple Music …" searches Apple's catalog, by the album title and, if that finds nothing, by the songs and their lengths; it gives text only, no covers, and the automatic never asks it. "Paste track list …" reads a track list you copied from a web page, shows what it understood and matches it to your files; from a whole album page, or the page of a single song without a list, it also takes title, artist and release date. Both show the result in the usual window before anything is written. Contributed by @psyabit in #128.

### Changed

- Writing tags, renaming, cleaning up old folders, undo and redo run beside the window, several files at once when tags are written. PsyTags stays usable meanwhile: other songs can be selected, edited in the tag panel or the list and saved, while only the songs being written wait, together with what concerns the whole list (loading folders, undo, runs over all albums). A button in the status bar stops the run after the files being worked on. When a network drive leaves a file without an answer for 15 seconds, the status bar names it. Before, the window stood still until the drive answered, on a hanging NFS share for good. Contributed by @psyabit in #125.
- With "Use the graphics card" on, the mood analysis works on up to eight songs at once instead of four: the model on the graphics card takes one song after the other and is quick, while reading, decoding and the spectrum of several songs go on beside it. The number follows the cores and the memory of the computer. Each run notes in the log how long it took. Contributed by @psyabit in #124.
- The mood analysis computes the spectrum of several songs without them waiting for each other. On an Apple M3 Max, 24 local songs take 2.8 instead of 4.5 seconds with the same moods and styles; from a network drive the reading limits the gain. Contributed by @psyabit in #127.
- New PsyTags wordmark in the top bar, the setup, the About dialog and the README: the tag now sits inside the "g".
- The progress window of the mood analysis shows whether the graphics card or the processor does the work, and when the graphics card cannot be used. The reason is in the log. Prompted by a report from moldavia on Discord.
- Building the packages no longer stops on slow Macs: a test of the mood analysis waits for the progress window instead of a fixed time.
- The package for Apple silicon is built on macOS 26, because computers with macOS 15 are often not available for hours. The package itself stays the same.
- Version 1.8.0 instead of 1.7.1, because this release adds features.
- What's New has the highlights of 1.8.0.

### Fixed

- PsyTags can no longer freeze for good while files are written, loaded or analyzed in the background. Python could clean up closed windows on one of those threads, which then waited for the window while the window waited for it. Seen on Macs with Apple silicon.
- An album tagged from Apple Music or from a pasted track list counts as tagged: its row in the list shows a yellow "Apple Music" or "Track list" instead of the red "Album", also after loading the folder again. The files keep a mark for it (APPLE_ALBUM_ID, TRACKLIST_SOURCE). Contributed by @psyabit in #128.
- The label of an album from Apple Music comes without the additions in Apple's line of rights, such as "(a division of …)", "marketed and distributed by …" or further years. For "An ABC release; ℗ 2020 …" it is "ABC".
- PsyTags no longer writes tags to files without sound, such as empty ones left behind by a copy that broke off: with tags they looked like real songs. They are red in the list with the reason as a tooltip, and after loading a folder the status bar says how many there are. Contributed by @psyabit in #126.
- PsyTags could crash on macOS when the search results were sorted by a click on a column heading while a program that reads the screen was running, such as a screen reader or a window manager. This was a crash inside Qt; the results are now sorted with its accessibility updates paused. Contributed by @psyabit in #123.
- The Linux packages no longer bring an old libstdc++ along. On newer systems, such as Ubuntu 24.04, it kept graphics drivers like Mesa's for AMD cards from loading, and the mood analysis stayed on the processor without saying so. Not tested on a real graphics card yet.
- Separators placed side by side in the naming scheme all end up in the name: "Track", ".", "Space", "Title" gives "01. Title". Before, only the longest of them was kept, so the space after the dot was missing. Reported by wadada on Discord.
- "Play" (F4) starts players that are built with Qt, such as Audacious. Before, they stopped with "no Qt platform plugin could be initialized", because PsyTags passed the path of its own Qt plugins on to them.
- On Windows, "Play" (F4) opens an album or several songs in the same player as a single song. Before, they opened in the program set for playlists, often another one.
- PsyTags starts again when a crash of the computer has damaged its file for columns or tag panel fields: it uses the defaults and keeps the damaged file beside it. Before, it stopped with "Unhandled exception in script". These files are now written completely before they replace the old ones.

## [1.7.0] - 2026-12-15

### Added

- The album type in the tag panel is picked from a list instead of typed: one main type and any number of additional ones, spelled as MusicBrainz does, each shown as a block with a cross. That helps most with releases from Discogs, which bring no type. Several types are stored with commas ("Album, Compilation"), as Navidrome reads them; a type that MusicBrainz does not know is marked and kept.
- Renaming can name albums with one CD differently from albums with several, for instance without the disc number: tick "Name albums with one CD differently" in the Rename window and switch between "Several CDs" and "One CD" to edit each set of building blocks. Without the tick one scheme applies to all albums, as before. Both schemes and the folder settings can also be set under Options → Automatic → Rename. Contributed by @psyabit in #104.
- PsyTags keeps a log: errors and crashes go to "psytags.log" and "psytags-crash.log" in its settings folder, for instance files it cannot write and albums the automatic run fails on. The help page "Troubleshooting" says where to find them. API keys in addresses and the address of an own MusicBrainz server are left out. If the system refuses the crash trace, as seen on a Mac with Apple silicon, PsyTags starts without it. Contributed by @psyabit in #102.
- An own MusicBrainz server, such as a mirror run with musicbrainz-docker, can be entered under Options → Automatic → Tags → MusicBrainz server. PsyTags then asks it instead of musicbrainz.org, without the pause of one second between requests that musicbrainz.org needs, and fetches several editions of an album at once. The progress window and the help mention the limit of one request per second only for musicbrainz.org. Contributed by @psyabit in #99.
- The mood analysis can use the graphics card ("Use graphics card" in Options › Automatic › Moods, on by default). On Windows, through DirectML, it is about three times as fast. On Linux (WebGPU over Vulkan) and on Macs with Apple silicon from macOS 14 (WebGPU over Metal) it is built in but has not been tested on a real graphics card yet. In the Linux packages of 1.7.0 an old system library can keep the graphics driver of a newer system from loading; the processor then does the work. Intel Macs stay on the processor, because ONNX Runtime no longer supports them. On Linux and macOS a short comparison when the models load keeps the processor if it is faster, as with a software Vulkan driver; without a suitable card, or if the card fails during a run, the processor takes over and the run goes on.

### Changed

- "Check the assignment" no longer puts files without a matching title beside a free track, where saving gave them the title of another song. They stand below the tracks and stay unchanged; dropped on a free track, a file fills it and the others stay in place. While a track has no file, such files are not offered for the recycle bin. The buttons are now called "Match by length" and "Match by title" and say how many files match, also when the order stays the same.
- When songs already have moods from PsyTags, the automatic run asks before it starts whether to keep them or analyze them again; before, it always analyzed them again after a restart. "Existing moods" under Options → Automatic → Moods sets a fixed answer. Missing moods and those from other programs are always analyzed. Contributed by @psyabit in #101.
- Folders on network drives load faster: when the first files answer slowly, PsyTags reads eight at a time. On a local disk it keeps reading one after the other, which is faster there. Contributed by @psyabit in #100.
- Building the packages waits for a Mac once per architecture instead of twice: the macOS job brings its own FFmpeg.
- Version 1.7.0 instead of 1.6.1, because this release adds features.
- What's New has the highlights of 1.7.0, among them the own MusicBrainz server, the naming scheme for albums with one CD, the list of album types and the disc folders.
- The automatic no longer fingerprints albums it cannot find by their tags. With a song missing on the disk, the fingerprint often found every song but no album, and the run spent minutes on one album. After a run, "Recognize open albums by fingerprint" in the summary tries the open albums by their sound; the right-click "Recognize by fingerprint" stays. The AcoustID switch in the options is gone, as the fingerprint only runs when asked for.

### Fixed

- Renaming an album whose CDs lie in folders named only 1, 2, 3 puts the new folder next to the old one and cleans the old one up, as with "CD1" and "CD2". Before, the new folder was made inside the old one, and the empty folders 1, 2, 3 could stay behind.
- Sets with a folder for each CD keep their songs on the right disc when the same songs are on several CDs, for instance as a remix and a remaster: a folder goes to one disc as a whole. Before, its songs were spread over the discs wherever the length was closest. Folders named only 1, 2, 3 now count as the CDs of one album, as "CD1" and "CD2" already did.
- The progress window shows a long album name in one line, shortened with "…"; before, the name broke into two lines that were cut off at the top and bottom. The tooltip has the full name.
- When MusicBrainz, Discogs, Last.fm or a cover source fails, the message says what happened in plain words; before, it could show a technical text with a long address. That text is now behind "Show Details", without API keys. An own MusicBrainz server that turns a request down is no longer called unreachable.
- Closing PsyTags while it still looks for an update no longer leaves an error in the log.
- At some window widths, the buttons "Selection" and "All" of the Cover step were cut to "sw" and "Alle": the step bar laid the steps out in one row because they fitted, but then gave every step the same width, too little for the Cover step with a long source name such as "All in their order". Every step now keeps the width it needs, in one row and in two, also after choosing another source. Contributed by @psyabit in #103.
- Starting PsyTags no longer spends time looking for a stand-in for the font "JetBrains Mono" where it is not installed ("Populating font family aliases took … ms" in the terminal). Path fields use the first installed monospace font instead. Contributed by @psyabit in #98.
- Dialogs and the other windows of PsyTags always open fully on a screen. A dialog could open partly off the screen, with its buttons below the edge: its remembered place only needed its title bar to be visible, and a dialog that grew after opening was not checked at all. A dialog larger than the screen now shrinks to fit, down to its smallest size. Contributed by @psyabit in #97.
- On network shares, a file can refuse to open for a moment, as macOS over NFS does with "RPC struct is bad". Reading or writing its tags then failed at once. PsyTags now tries such a file twice more after a short pause. An error in the middle of writing is not repeated. Contributed by @psyabit in #96.
- Cleaning up old folders after renaming did nothing on network drives without a recycle bin, such as NFS shares on macOS: the leftovers could not go to the recycle bin, and a folder holding only ".DS_Store" never counted as empty. On such drives the leftovers now go to the folder "_psytags_trash" at the top of the drive, and files the system writes by itself (".DS_Store", "._*", "Thumbs.db") are deleted. This also applies to "Clean up library…" and to files moved to the recycle bin from the summary. Contributed by @psyabit in #94.
- On network shares, macOS keeps a hidden file such as "._01 Song.flac" beside every song. PsyTags took these for songs: they showed up in the list as files it cannot read, and an old album folder holding them was never cleaned up after renaming. They are now left out. Contributed by @psyabit in #93.
- An error from MusicBrainz, such as "not found", was taken for a busy server when the address held the digits 503, as in some MusicBrainz IDs: PsyTags then waited almost two minutes and asked seven times before giving up. Only a real "server busy" answer is tried again now. Contributed by @psyabit in #95.
- Files tagged as a set of several CDs become one CD when they are assigned to a release with a single disc, from MusicBrainz as well as Discogs. Before, the old disc numbers stayed and kept the album split.
- In "Check the assignment", the title and length columns of the source can be resized, and long titles fit at first instead of being cut off. Reported by moldavia on Discord.
- Files of one folder whose album names differ only in upper and lower case, spaces or an edition note ("Band and Album", "Band And Album", "Band and Album (Bonus Tracks)") count as one album in the list and in the automatic run.
- The automatic run no longer gives up with "several editions with different track lists" when an instrumental or live edition of the album exists with the same lengths; for an album name without such a note, the plain edition wins.

## [1.6.0] - 2026-12-12

### Added

- Albums can be merged in the file list: drag one album by its heading onto another, or select both and choose "Merge into one album" (Ctrl+J). The CDs of an album that lie in folders of their own become one album with several CDs, are tagged as one release and end up in one folder when renamed. Single files can be dragged onto an album too; PsyTags asks whether they become a CD of their own or join the last one. "Split album" and Ctrl+Z take it back. Requested by Lincoln on Discord.
- "Clean up library…" in the app menu finds albums whose songs lie in several folders, such as "Band", "Band feat. Guest" and "Band with Guest", from the tags alone and without asking a tag source. Albums with matching tags are moved into the folder with the most songs in one step, the old folders go to the recycle bin, and the albums are then selected in the file list for a check; Ctrl+Z moves the songs back. Albums whose tags differ, and duplicate copies, are only listed, with each folder's album name and year side by side; "Load into the list" merges their parts there into one album for tagging. Requested by Lincoln on Discord.
- Albums with several CDs or folders show a line above each CD with its number and, for several folders, the folder it comes from.
- Renaming updates cue sheets to the new file names and takes them along with the rip logs into the new album folder ("Update cue sheets to the new names and take them along with the logs", on by default); the encoding of a cue sheet stays as it is, logs are never changed. A name already taken there gets a number. On request, "Create missing cue sheets from the tags" writes a cue sheet for albums that have none, one per CD.
- The options of the rename dialog are grouped into "Folders" and "Files in the album folder".
- The welcome page of the setup and the About dialog show the suite motto "Unleash Your Music" under the wordmark.
- Albums can be recognized by their sound through AcoustID. When an album has no usable tags or MusicBrainz finds nothing certain, the automatic fingerprints the songs on the computer, asks AcoustID which MusicBrainz recordings they are, and tags the release they fit like any other MusicBrainz match; only the fingerprints leave the computer. The right-click "Recognize by fingerprint" does this for the selected albums whatever their tags say. If no release fits, as with a mix tape, each recognized song gets its own title, artist and year and the album stays open. The summary marks such albums with "fingerprint". The AcoustID account is linked under Options → Accounts and sources → AcoustID with one click in the browser. The packages bring fpcalc of Chromaprint for the fingerprints.
- Up and Down jump from album to album in the file list and bring the chosen album to the top, so the covers can be checked one album after the other; Ctrl+Up and Ctrl+Down go track by track.
- The tag panel is set up inside the panel: the button at its top, or "Customize tag panel" on the right-click of a field name, lists its fields with a switch each to drag into order, and adds more from a list of about 40 fields in plain words with a line on what each holds, such as "MusicBrainz release: the exact CD or record on MusicBrainz", grouped and searchable. A right-click on a field name hides it right away. Names, widths and formulas of one's own stay under "Advanced …".
- The Discogs release ID can be shown in the tag panel beside the MusicBrainz one, and new installations show both. An ID field has a button that opens its page on MusicBrainz or Discogs. Requested by Lincoln on Discord.
- The Discogs search also takes the address of a release or master page, as in PsyAudio: a release page loads exactly that edition, a master page lists all its releases. Requested by Lincoln on Discord.

### Changed

- Version 1.6.0 instead of 1.5.1, because this release adds features.
- What's New has the highlights of 1.6.0.
- The README names the 16 languages of the interface and lists AcoustID among the services and in the automatic run.
- Release candidates carry their number in the file names of their downloads (`PsyTags-Setup-1.6.0-rc.2.exe`), so a downloaded candidate can be told apart from the release.

### Fixed

- "Recognize by fingerprint" on an album of the summary replaced the whole summary with that one album; the other albums of the run were gone. The album's row is now updated and the rest stays.
- An album tagged with digits and letters run together, such as "12x5", was not found on MusicBrainz, where it is listed as "12 X 5": the search compares whole words. It now asks once more with the digits apart, and the automatic accepts the result.
- A folder or file with a superscript digit in its name, such as "Album 7¹", did not load while the file list was sorted by a column: the list kept the files shown before. Superscript digits are now sorted as text, also in track numbers and lengths.
- A disc folder such as "CD2" lying beside the first disc's folder, among other albums, was taken for a part of the folder around them: after renaming it stayed behind, the new album could be split over two places, and once that folder held nothing else, the whole folder went to the recycle bin. Such a disc folder now counts for itself.
- The building blocks of the naming scheme could not be dragged into a new order, only removed and added again. Dragging works again. Reported by Fetta, Lincoln and moldavia on Discord.
- With "Move old folders and leftovers such as images to the recycle bin", the old album folder stayed behind empty on drives without a recycle bin, such as network shares, with an error, and the artist folder around it stayed too. Empty old folders are now deleted directly, and so are the folders above them that are left empty, up to the opened folder. Reported by Lincoln on Discord.

## [1.5.0] - 2026-12-07

### Added

- Rename can save the cover as an image file: tick "Save the cover as an image file in the album folder (cover.jpg)" and every renamed album folder gets its front cover as cover.jpg (cover.png for PNG covers). An image file the folder already has stays. Requested by Lincoln on Discord.
- Covers can be picked by hand on COV (covers.musichoarders.xyz), which searches many shops and streaming services at once: "Pick a cover on COV …" in the cover menus opens the search in the browser, and the cover you click goes straight into the album. Never part of the automatic run.

### Changed

- Version 1.5.0 instead of 1.4.2, because this release adds features.
- The README lists COV under the services.
- The rename dialog works like the naming in PsyAudio: "+ Building block" opens the values, separators and "New folder", the blocks look as in PsyAudio and can also be moved with Alt+arrow keys and removed with Delete, "Saved as" shows the whole path with the file name highlighted, the options sit in one card, and the main button says how many files it renames.
- Choosing a target folder starts next to the albums instead of in the program folder.

## [1.4.1] - 2026-12-07

### Changed

- PsyTags looks for a new version at every start instead of at most once a day, so an update shows up right away.

### Fixed

- Dropping files from a folder behind a junction (such as a moved Music folder) works again when PsyTags was started by the setup: the setup no longer passes on Inno Setup's RedirectionGuard.
- Starting PsyTags while the setup is still copying files no longer ends in a technical error: PsyTags quietly does not start, and after an update the setup starts it itself.

## [1.4.0] - 2026-12-06

### Added

- Rename can move the finished albums to a target folder of their own instead of next to the old folders: tick "Move finished albums to a folder of their own" and choose the folder; the preview shows the whole path and the folder is remembered. Requested by Lincoln on Discord.
- The summary after an automatic run leads to the album: a click on an album name selects that album in the main list, a click on a file left over selects exactly that file. A click on a check box still only ticks it. The cover and genre retries stay on their buttons.

### Changed

- Version 1.4.0 instead of 1.3.1, because this release adds features.
- What's new shows cards: one card per topic, short lists such as improvements and fixes side by side, the lead under the title and the release date at the bottom. The update dialog shows the highlights the same way. Before, the Markdown ran without spacing, with large headings and deeply indented lists.

## [1.3.0] - 2026-12-06

### Added

- The order of the tag sources can be chosen: under Options → Accounts and sources → Tag sources, by dragging, with arrow buttons or Alt+Up/Down, and in the assistant at the first start. The automatic run asks the sources from top to bottom, so Discogs can come first and MusicBrainz step in. The second step at the top is now called "Tags" and has a field for the source asked first, like the Cover step; the choice is kept. When the first source finds nothing certain and the next one takes over, the progress window says so; it names the MusicBrainz request limit only when MusicBrainz takes part.
- What's new, as in Psysonic: after an update a chip "New in …" at the top right opens a window with the tabs Highlights (in plain words) and Changelog. The highlights come from `whats-new.md` attached to the release, without internet from the built-in WHATS_NEW.md; "What's new…" in the ≡ menu opens it at any time, and the chip can be switched off under Options → Program. The update dialog shows the highlights of the new version instead of its changelog. A release now needs a WHATS_NEW.md section; a release candidate may go without.
- PsyTags updates itself. At start it asks GitHub for a new published version, at most once a day, and shows what is new. "Update now" downloads the file, checks it against the checksum GitHub names for it and restarts PsyTags: on Windows the setup installs without a window, on macOS PsyTags replaces itself where it is, an AppImage replaces its file. deb and rpm packages get a link to the release. "Skip this version" and "Later" are there too; the check can be switched off under Options → Program, and "Check for updates…" in the ≡ menu asks at once.
- The step bar wraps instead of hiding its labels: in a narrow window the main button gets a row of its own above two rows of three steps, each with its title, shortcut or source field.

### Changed

- Version 1.3.0 instead of 1.2.1, because this release adds features.
- The summary offers the first source again for an album that the second one tagged, whichever source comes first; before, it always offered MusicBrainz An album tagged by hand from the first source no longer says "From …".
- "Tags for all albums" leaves out only albums done in this session, not every album with a MusicBrainz ID, so Discogs can tag albums from MusicBrainz again. If albums already have tags from a database, it first asks whether to fetch them again or skip them.

### Fixed

- When no edition has as many tracks as there are files, the summary says so in a sentence ("14 files, but every edition has more tracks (15, 17 or 31). Is a file missing?") instead of "17 tracks / 14 files; …".
- Discogs found nothing for some artists, often names with a "!" in them: its artist filter misses them. When the search with the artist finds nothing, Discogs is asked once more by the album title alone; the ranking still checks the artist.
- With Discogs first, albums tagged from MusicBrainz ended in "HTTP 404": their MusicBrainz ID was sent to Discogs as a release. Each source now only gets its own ID.
- Errors of a server reach the summary in words ("Discogs found nothing for this") instead of a code and an address.
- Yes, No and Cancel of message boxes follow the language of the app.
- MusicBrainz found nothing for names with query characters inside, such as "P!nk": the search dropped them and asked for "Pnk". They are now kept and escaped.
- Check the assignment: with a CD beside a DVD of the same concert, the files were spread over both, and "By length" moved them to other songs of a similar length. The files now stay together on the medium most of them fit, and "By length" keeps a file on its title unless another track fits its length clearly better.
- The help page on covers named Apple Music as a built-in source; it comes from a plugin.
- Renaming a file that another program held could leave it twice: in the old folder and as a copy under the new name. The file now stays where it is. Errors when renaming say in plain words what went wrong (the file is open in another program, the name is taken, no access, the drive is full) instead of an error code and two paths.

## [1.2.0] - 2026-12-04

### Added

- The Cover step has a field for its source: all sources in their order, or exactly one, such as only the Cover Art Archive or a source from a plugin. The choice is kept.
- A right click on an album heading selects the album and opens the context menu.
- A click into a field of the Tag Panel selects all of its text, so typing replaces it.

### Changed

- Version 1.2.0 instead of 1.1.1, because this release adds features.
- The README covers using PsyTags; running from source, tests, translations and releases moved to docs/development.md.

### Fixed

- A cover fetched from one source in the context menu for files of several albums went into all of them. Now each album gets its own cover, as in the Cover step.
- With "delete comments by default" switched on, a comment typed for several files was removed again: Enter saved twice, and the second save took the field's preset "< blank >". A comment you write yourself now stays, also through later saves and MusicBrainz imports.

## [1.1.0] - 2026-12-03

### Added

- `psytags-cli mcp --read <folder>`: a read-only MCP server that lists albums, reads tags, finds issues and shows what the automatic run would do, without changing a file.
- `psytags-cli mcp --live`: work in the open window, with a chip in the header and Disconnect; every step can be undone.
- MCP tools to find out why an album is not found: ask MusicBrainz alone, search it with other words, read one edition, change tags, tag an album from a chosen edition, stop a running step.

### Removed

- Beatport as a tag and cover source. A stored Beatport sign-in is deleted from the settings at the next start.

### Fixed

- MusicBrainz finds an album whose tags differ by a letter or two, such as "Revelation" for "Revelations" or a typo in the band name: a search without any hit asks once more with some leeway. Before, the automatic run left such albums to Discogs.
- "Alle Alben automatisch" also adds moods to albums that were tagged before, by hand or in an earlier run.

## [1.0.4] - 2026-12-03

### Changed

- The README links all four other Psy Suite apps and shows the wordmark as its heading, like the other apps.

### Added

- New app icon.
- New wordmark in the top bar and the README, in the accent gradient.
- A NOTICE.md asks forks and redistributions to keep the copyright and credit the original project (GPLv3 section 7(b)); the README points to it.

### Fixed

- An album with files left over after tagging, such as duplicates or bonus tracks, is no longer shown as done in the summary of the automatic run. It is listed on top as "Check · 2 left over", with its files right below it, already ticked, and "Tick all" for the whole album; once they are in the recycle bin the album counts as done. The small list at the bottom is gone.
- A live edition without track lengths in the database was always left open, with "Length differs by 0 s". It is now taken when every title fits and no file is left over; otherwise the summary says "No length in the source", or "File without a length" when the file has none.

## [1.0.3] - 2026-11-24

### Added

- The track check of a tag source has the buttons "By length" and "By title": files whose names do not fit their sound can be matched to the tracks by playing time, and back.

### Changed

- The track check places the files by their playing time when every file finds a track of its length, so names shifted by an old tagging no longer decide; "By length" now looks for the smallest total difference instead of pairing the closest lengths first.
- Files whose tags name a larger edition ("4/18") bring that edition to the top of the search results, and the track check says how many tracks the tags count when the chosen release has another number.
- README and SECURITY.md say which downloads are signed (Windows installer and macOS disk images) and how to check them.
- The Windows installer can be built signed: with `/DSign` and a sign tool named `certum`, Inno Setup signs PsyTags.exe, the setup and the uninstaller. Builds without it, as in CI, stay unsigned.
- A local package build takes the Last.fm key from `psytags/lastfm.key` of the checkout when `PSYTAGS_LASTFM_KEY` is not set; the file is ignored by git.

## [1.0.2] - 2026-11-19

### Added

- Beatport as a third tag source, with your own API access (Beatport grants it only on request): albums MusicBrainz and Discogs leave open are looked up there, and Search manually → Beatport searches by hand. Beatport adds BPM, key and the mix in the title, and joins the cover sources. Sign in under Options → Accounts and sources → Beatport; PsyTags keeps the sign-in, not the password.

### Changed

- Genres from Last.fm work without a key of your own: since December 2026 Last.fm only gives API keys to Pro accounts, so the release packages bring one. A key entered under Options → Accounts and sources still wins. If you skipped the key so far, switch Genres on under Options → Automatic.

### Fixed

- The AppImage carries the version in its name, like the other packages: `PsyTags-<version>-x86_64.AppImage`.

### Changed

- The README opens with links to the other apps of the Psy Suite: Psysonic, Psysonic Mobile and PsyAudio.
- CONTRIBUTING.md explains how to report bugs, translate and send pull requests, and that only maintainers merge; the pull request template asks for a changelog entry in every pull request, as CI does.
- A release started right after a merge waits until the checks of main are green instead of failing.
- Pull requests and main are checked on Linux only; the tests on Windows and macOS run when the release packages are built.
- The macOS packages try the signature again when Apple's timestamp service does not answer, instead of failing the release.
- PsyTags lives in the Psysonic organization on GitHub; links, the About window and the user agent for MusicBrainz point there. Old links still lead to the right page.

## [1.0.1] - 2026-11-17

### Added

- PsyTags speaks Spanish, French, Norwegian Bokmål, Dutch, Romanian, Russian, Chinese, Japanese, Hungarian, Polish, Bulgarian, Italian, Ukrainian and Greek besides German and English. It follows the system language until another one is chosen under Options → Program. Every language is one file, so translations can be improved through pull requests; the README explains how.

### Fixed

- PsyTags no longer pulls itself to the front while you work in another program: progress windows and the summary of an automatic run open without taking the focus, and a finished step gives the focus back only if PsyTags had it.
- In the window "Check the assignment", a long list stays where it is after a file is dragged to another row instead of scrolling up to the first one.
- Up to three files in the folder of an album the automatic run tagged that found no match themselves, such as a bonus track with another album tag, are listed with that album under "Files without a track" in the summary instead of staying unnoticed.
- A release with a DVD beside its CDs: files left over after the CD tracks are matched with the tracks of the DVD whose titles they have, in the automatic and by hand. In the window "Check the assignment", "Show DVD tracks" shows every track of the DVD, but only when there are more files than CD tracks.
- An album of the automatic run that is saved by hand is shown as done in the summary, also when files without a track were moved to the recycle bin or kept. Kept files are listed under "Files without a track".

### Changed

- The version number moves to 1.0.1.

## [0.1.9] - 2026-11-16

### Added

- In the window "Check the assignment", several selected files move together, with the buttons, Alt+↑/↓ and drag and drop, and stay selected.

- How often and how far apart PsyTags asks again when MusicBrainz is busy (HTTP 503) can be set under Options → Automatic → MusicBrainz. The pause grows with every try; the default is six tries starting at 5 seconds.

### Fixed

- Dialogs open centred on the main window, also when it stands on another screen. A dialog that was moved keeps its place relative to the main window.
- A release with a DVD or Blu-ray beside its CDs: only the tracks of the CDs are matched against the files, in the automatic and in the search by hand, unless there is a file for every track.
- After a search by hand, an album with missing files keeps the track numbers of the source in the format set in the options instead of staying unformatted.

### Changed

- Release candidates raise the version number on their own, and every change to PsyTags now comes with an entry in this changelog.
- A release can be built straight from main, without a release candidate before it.

## [0.1.8] - 2026-11-14

### Fixed

- Renaming into new folders left the new album inside the old one when the album sat in a folder of the same name with nothing else in it, as unpacked archives often do. The new album now goes next to that outer folder, and the outer folder goes to the recycle bin with the old album.
- MusicBrainz → Selection with several albums selected searched for one album with all their tracks together and found nothing. Each selected album is now looked up on its own, one after the other, with the summary at the end.

## [0.1.7] - 2026-11-13

### Fixed

- Downloading the mood models could fail on Windows with `CERTIFICATE_VERIFY_FAILED`. The model server switched to a certificate whose root Windows only adds to its store when a site first needs it. PsyTags now also trusts Mozilla's root list (certifi) on every system.

## [0.1.6] - 2026-11-12

PsyTags now runs on macOS, signed and notarized for Apple Silicon and Intel.

### Added

- **PsyTags for macOS 13 and newer**, as a disk image for Apple Silicon and one for Intel. The app is signed and notarized, so it opens without a Gatekeeper warning. It brings its own ffmpeg like the other packages.
- **Every step of the bar has Selection and All**, like Moods and Rename before: MusicBrainz, numbers, cover and genres also run on every album of the list, for instance to catch up on missing covers. All under MusicBrainz skips albums that already have a MusicBrainz album ID and analyzes no moods.

### Changed

- **Dialog buttons keep one order on every system:** < Back, Next >, Cancel, as on Windows. Linux desktops and macOS had their own order.
- **On a Mac the step bar shows the shortcuts with the Mac's symbols** (⇧⌘M), since the Command key takes the place of Ctrl there. Showing the Tag Panel, adding a folder and switching between panel, search and list use ⌃Q, ⌃H and ⌃⇥ on a Mac, because ⌘Q quits, ⌘H hides and ⌘⇥ switches programs. ⌫ also removes files from the list, as a MacBook has no forward delete. The help shows every shortcut in Mac symbols.

## [0.1.5] - 2026-11-12

A long automatic run no longer fills the memory: PsyTags stays at about 180 MB where 0.1.4 ended at several GB.

### Added

- **Files added to a tagged album**, such as bonus tracks, take the album's values from the other files during the automatic run: album ID, release group, album artist, year, original year and sort names. MusicBrainz is not asked, only empty fields are filled, and players such as Navidrome see one album again.

### Changed

- **The summary lists every album that still needs work first**, whatever is missing: open albums, then albums from Discogs, then albums without a cover or genres. Finished albums follow below.

### Fixed

- **Memory grew with every saved album** and stayed high after a run: each save kept another copy of the album's covers for undo. Every picture is now held once, shared by the files of an album and the undo history.
- **The mood analysis analyzed four songs at once on every computer**, about 600 MB each. Computers with few cores now analyze two at a time; large ones stay at four.
- **Files with a path longer than 260 characters** could not be saved, renamed or analyzed on Windows ("The system cannot find the path specified"). They now work like every other file.
- **The Tag Panel kept the values of removed files** when every file was taken out of the list. It is now empty.
- **The description of the last hovered button stayed in the status bar**, for example after a run. It now goes away after a few seconds.
- **Adding a cover from a file** opens in the folder of the selected album instead of the last opened folder.

## [0.1.4] - 2026-11-11

### Added

- **Options in four pages:** Automatic, Accounts and sources, Files, Program. Under Automatic, every step of “All albums automatically” has its own switch: moods, numbers, cover and genres can be left out.
- **New choices:** prefer digital releases, replace existing covers, minimum cover size. All of them start as before.
- **Ctrl+click on the row above an album** adds the whole album to the selection, or takes it out.
- **Fetch cover** in the right-click menu of the file list: all cover sources in order, or a single one.
- **Activity box at the foot of the Tag Panel:** what is running, with progress and the last three messages. It can be switched off under Customize Tag Panel.
- **Statistics after “All albums automatically”:** how many albums and files in how much time, how many done and open.
- **Albums tagged from Discogs are marked:** a yellow Discogs in the album row, a highlighted row in the summary with “Try MusicBrainz again”. PsyTags writes the Discogs release ID for this; a later MusicBrainz tagging removes it.

### Changed

- **“Tag Sources” is now “Search manually”**, with “MusicBrainz …” and “Discogs …”. In the ≡ menu it sits under Tagging.
- **Comments are kept by default** for new users. A stored choice stays as it is.
- **A manual search takes its cover from the cover sources** in their order, as the automatic run does.

### Fixed

- **The summary did not notice albums tagged by hand** from the main window, or genres fetched later. Their rows now show the result.

## [0.1.3] - 2026-11-11

### Changed

- **Album type is a default Tag Panel field again**, right after the MusicBrainz album ID. Existing custom panel layouts stay as they are.
- **Progress windows only show the close button.** Minimize and maximize are gone.

### Fixed

- **Customize columns and Customize Tag Panel showed the default names in German** even with English selected. They now follow the language setting.

## [0.1.2] - 2026-11-10

### Changed

- **Language and theme apply at once.** No restart needed, in the options and in the setup assistant. Loaded files, selection, search and undo history stay.
- **The setup assistant asks for the language on its first page** and switches right away.
- **First start follows the system language:** German on a German system, English everywhere else.

### Fixed

- **Linux AppImage:** no more Fontconfig errors at startup on newer distributions. The AppImage now uses the system's Fontconfig and FreeType.

## [0.1.1] - 2026-11-10

### Fixed

- **Linux AppImage:** Last.fm, Discogs, MusicBrainz, covers and the mood models could not connect on distributions such as Arch or CachyOS ("not accepted, or the server cannot be reached right now"). PsyTags now also loads the system's certificate bundle.

## [0.1.0] - 2026-11-10

The first public version of PsyTags, a tag editor for large music collections on Windows and Linux.

### Highlights

- **One command for the whole list:** moods, MusicBrainz tags, track and disc numbers, cover and genres, album by album. An album is only tagged when the match is certain; everything else stays open and is listed in the summary.
- **Moods from the audio:** analyzed locally, no audio leaves your computer.
- **Discogs as second source** for albums MusicBrainz leaves open (free token, text only).
- **Rename by chips:** click a naming scheme together, no format language.
- **Setup assistant** on first start, help for every function (F1), English and German.
