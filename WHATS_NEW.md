# What's New

The highlights of each version for people who use PsyTags, ordered by how much they change daily work. The technical details are in [CHANGELOG.md](CHANGELOG.md). The section of a version is written when the release is prepared; PsyTags shows it after an update and attaches it to the release as `whats-new.md`.

## [Unreleased]

## [1.8.1] - 2026-12-31

PsyTags 1.8.1 starts again on Arch, EndeavourOS and other Linux systems with the newest font library.

### Fixes

- After a system update at the end of December, PsyTags no longer started on Arch and EndeavourOS. It works again, without any workaround. Reported by Engel on Discord.
- PsyTags for macOS needs macOS 14.4 or newer. The download page and the app now say so; before, they said macOS 13.

## [1.8.0] - 2026-12-30

PsyTags 1.8.0 keeps working while it saves, and tags albums that MusicBrainz and Discogs don't know.

### Keep working while PsyTags saves

Saving tags, renaming and undo no longer hold up the window. While one album is being written, you can pick the next one, edit it and save it. Only the songs being written wait. "Cancel" in the status bar stops a long run, and if a network drive stops answering, PsyTags names the file it is waiting for. Contributed by @psyabit.

### Tags from Apple Music

For albums that are neither on MusicBrainz nor on Discogs: right-click → Search manually → Apple Music. If the title finds nothing, PsyTags looks for the songs and compares their lengths. Apple provides text only, no covers, and the automatic run never asks it. Contributed by @psyabit.

### Paste a track list

Some albums only exist on a web page, on Bandcamp for instance. Copy the page or just its track list, paste it under Search manually → Paste track list, and PsyTags matches it to your files. You see the result before anything is written. Contributed by @psyabit.

### Improvements

- The mood analysis works on more songs at the same time. Contributed by @psyabit.
- The progress window of the mood analysis shows whether the graphics card or the processor is at work. Prompted by a report from moldavia on Discord.
- New wordmark, with the tag inside the "g".

### Fixes

- On newer Linux systems such as Ubuntu 24.04, PsyTags kept the graphics driver from loading and analyzed moods on the processor. That is fixed, but not yet tested on a real graphics card.
- Files without sound, such as leftovers of a copy that broke off, no longer get tags. They are red in the list. Contributed by @psyabit.
- Sorting the search results could crash PsyTags on macOS while a screen reader or a window manager was running. Contributed by @psyabit.
- Several separators in a row in the naming scheme all end up in the file name. Reported by wadada on Discord.
- "Play" (F4) starts Audacious and other Qt players again.
- On Windows, "Play" (F4) opens albums in the same player as single songs.
- PsyTags starts again after a computer crash has damaged its column settings.

## [1.7.0] - 2026-12-14

PsyTags 1.7.0 analyzes moods on the graphics card, works with your own MusicBrainz server and names single CDs their own way.

### Moods on the graphics card

The mood analysis can now run on the graphics card. On Windows it is about three times as fast. On Linux and on Macs with Apple silicon (macOS 14 or later) it is built in but not yet tested on a real graphics card. Without a suitable card, or if the card drops out during a run, the processor takes over and the run goes on. The switch is "Use graphics card" under Options → Automatic → Moods.

### Your own MusicBrainz server

If you run a MusicBrainz mirror, PsyTags can ask it instead of musicbrainz.org. The pause of one second between requests is gone, so long automatic runs move much faster. Enter the address under Options → Automatic → Tags → MusicBrainz server.

### A separate naming scheme for single CDs

Albums with one CD can be named differently from albums with several, for instance without the disc number. Tick "Name albums with one CD differently" in the Rename window, or set it under Options → Automatic → Rename.

### Album types from a list

The album type in the tag panel is picked from a list: one main type, such as Album or EP, and any number of additional ones, such as Live or Compilation. That helps most with releases from Discogs, which bring no type.

### Improvements

- Albums with a folder for each CD keep their songs on the right CD, even when the same songs are on several of them, for instance as a remix and a remaster.
- Folders named only 1, 2, 3 count as the CDs of one album, as "CD1" and "CD2" already did, also when renaming.
- "Check the assignment" sets files without a matching title apart, and they stay unchanged. Before, saving could give them the title of another song.
- When songs already have moods from PsyTags, the automatic run asks whether to keep them or analyze them again. "Existing moods" under Options → Automatic → Moods sets a fixed answer.
- The automatic run no longer fingerprints albums it cannot find by their tags, which could hold it up for minutes on one album. Afterwards, "Recognize open albums by fingerprint" in the summary tries the open albums by their sound.
- Folders on slow network drives load faster.
- When a source fails, the message says what happened in plain words. The technical text is behind "Show Details".
- PsyTags keeps a log of errors and crashes. The help page "Troubleshooting" says where to find it.

### Fixes

- Albums tagged as several CDs become one CD when they are assigned to a release with a single disc.
- Cleaning up old folders after renaming also works on network drives without a recycle bin.
- The hidden "._" files that macOS leaves on network drives no longer show up as songs.
- A file on a network drive that refuses to open for a moment is tried again.
- Windows and dialogs always open fully on the screen.
- Long album names in the progress window and the buttons of the Cover step are no longer cut off.
- In "Check the assignment", the title and length columns of the source can be resized, and long titles are no longer cut off.
- Files in one folder whose album names differ only in case, spaces or a note such as "(Bonus Tracks)" count as one album.
- The automatic run no longer stops at "several editions with different track lists" when an instrumental or live edition has the same lengths.

## [1.6.0] - 2026-12-12

PsyTags 1.6.0 recognizes albums by their sound, merges albums split over several folders and lets you set up the tag panel right where you use it.

### Recognize albums by their sound

Albums without usable tags no longer stay open. When MusicBrainz finds nothing certain, the automatic run fingerprints the songs through AcoustID and tags the release they belong to. Only the fingerprints leave your computer.

- Link your AcoustID account once under Options → Accounts and sources → AcoustID.
- "Recognize by fingerprint" in the right-click menu does it for any album, whatever its tags say.
- A mix tape with no matching release gets title, artist and year for each recognized song.

### Merge albums

Drag one album by its heading onto another, or select both and press Ctrl+J. CDs that lie in folders of their own become one album with several CDs, are tagged as one release and end up in one folder when renamed. "Split album" and Ctrl+Z take it back.

### Clean up your library

"Clean up library…" in the app menu finds albums whose songs lie in several folders, such as "Band" and "Band feat. Guest". Albums with matching tags move into one folder in one step; the rest is listed side by side for a check.

### Set up the tag panel in place

The button at the top of the tag panel lists its fields with a switch each, to drag into order, and adds more from about 40 fields described in plain words. A right-click on a field name hides it. The Discogs release ID can sit beside the MusicBrainz one, with a button that opens its page.

### Cue sheets and logs move along

Renaming updates cue sheets to the new file names and takes them along with the rip logs into the new album folder. On request, PsyTags writes a cue sheet for albums that have none.

### Improvements

- Up and Down jump from album to album, so covers can be checked one after the other.
- Albums with several CDs show a line above each CD.
- The Discogs search also takes the address of a release or master page.

### Fixes

- Albums such as "12x5" are found on MusicBrainz, where they are listed as "12 X 5".
- Folders with a superscript digit in their name load again while the list is sorted.
- A CD2 folder beside the first CD's folder is no longer taken for part of the folder around it.
- The building blocks of the naming scheme can be dragged into a new order again.
- Empty old album folders on network shares are removed instead of staying behind.

## [1.5.0] - 2026-12-07

PsyTags now finds covers on many shops at once, and renaming can leave the cover next to the files.

### Pick covers on COV

COV searches many shops and streaming services at once and shows the size of every cover. Choose "Pick a cover on COV …" in the cover menu: the browser opens with the search already running, and the cover you click goes straight into the album. With several albums selected, one comes after the other, and a cover below your minimum size is refused so you can pick another.

### Cover as an image file

Rename can also save the front cover as cover.jpg in every album folder. Tick "Save the cover as an image file in the album folder (cover.jpg)". An image file the folder already has stays.

### Improvements

- The rename dialog is clearer: building blocks you add, drag and remove, and "Saved as" shows where every file ends up.
- Choosing a target folder starts next to your albums.

## [1.4.1] - 2026-12-07

A small update that makes updating smoother.

### Fixes

- PsyTags looks for a new version at every start, so an update shows up right away.
- Files from a moved Music folder can be dropped in again after the setup started PsyTags.
- Starting PsyTags while an update is still installing no longer shows an error.

## [1.4.0] - 2026-12-06

PsyTags now puts finished albums where you want them, and the summary takes you straight to an album.

### Your own folder for finished albums

Rename can move finished albums to a folder of their own, such as your collection, instead of leaving them next to the old folder. Tick "Move finished albums to a folder of their own" and choose the folder. The preview shows the whole path, and PsyTags remembers the folder.

### From the summary straight to the album

After an automatic run, a click on an album name in the summary selects that album in the list. A click on a file left over selects exactly that file.

### Improvements

- "What's new" and the update window show each topic as a card, so they are easier to read.

## [1.3.0] - 2026-12-06

PsyTags now keeps itself up to date, and you decide which tag source it asks first.

### PsyTags updates itself

When a new version is out, PsyTags tells you at start and shows what is new in it.

- "Update now" downloads the new version, checks it and restarts PsyTags.
- "Skip this version" and "Later" leave everything as it is.
- "Check for updates…" in the ≡ menu asks at once; the check can be switched off under Options → Program.

### Choose which tag source comes first

Under Options → Accounts and sources → Tag sources you set the order of MusicBrainz and Discogs. The automatic run asks them from top to bottom, so Discogs can come first and MusicBrainz step in when it finds nothing certain. The Tags step shows the source asked first and lets you change it there.

### What's new after an update

After an update a small "New in …" note at the top right opens this overview, with the highlights and the full changelog. "What's new…" in the ≡ menu opens it at any time.

### Improvements

- In a narrow window the step bar wraps into rows instead of hiding its labels.
- "Tags for all albums" asks whether albums that already have tags from a database should be fetched again or skipped.
- When the first source cannot tag an album and the second one does, the summary still offers the first source for it.

### Fixes

- Names with characters such as "!" are found again on MusicBrainz and Discogs.
- A CD and a DVD of the same concert in one folder: the files now stay together on the medium they fit, and "By length" no longer moves them to other songs of a similar length.
- Renaming a file that another program has open no longer leaves a copy behind; the message says what went wrong.
- Errors from MusicBrainz or Discogs appear in plain words instead of codes.
- When every edition has more tracks than there are files, the summary says so and asks whether a file is missing.
- Yes, No and Cancel in message boxes follow the language of the app.

