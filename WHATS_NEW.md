# What's New

The highlights of each version for people who use PsyTags, ordered by how much they change daily work. The technical details are in [CHANGELOG.md](CHANGELOG.md). The section of a version is written when the release is prepared; PsyTags shows it after an update and attaches it to the release as `whats-new.md`.

## [Unreleased]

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

