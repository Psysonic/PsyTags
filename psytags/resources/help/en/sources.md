# MusicBrainz and Discogs

This is where title, album, artist, year, label and catalog number come from.

## Automatically

**Tags automatically** (Ctrl+Shift+B) tags the selected album when it is recognized for certain. Otherwise the results of the first source open. **All albums automatically** (Ctrl+Alt+B) does this for the whole list without asking.

A release is only taken when:

- every track of the release finds its own file, by title and independent of the order,
- at most three files are left over, and at most a quarter of all files,
- the lengths do not differ a lot. Files may differ by some seconds and still be the same song.

Digital editions are preferred when there are any, as long as **Options → Automatic → Tags → Prefer digital releases** is on. Additions like "(Deluxe Edition)" in the album tag are left out in a second search.

If exactly the last track is missing, the release is taken when everything else fits exactly. The [summary](help:summary) then names the missing track. If a track is missing in the middle of an album, it stays open.

## Order of the sources

The automatic run asks the sources one after the other. If the first one does not find an album for certain, it asks the next. Out of the box MusicBrainz is on top and Discogs follows.

You set the order under **Options → Accounts and sources → Tag sources**: drag a source, move it with the arrow buttons or with Alt+↑/↓. The switch in the row takes a source out of the automatic run. The field in the **Tags** step at the top is quicker: it puts the chosen source first, the others keep their order behind it. The choice is kept after a restart. The assistant at the first start asks about it too.

Discogs needs a token. You get one for free at [discogs.com/settings/developers](https://www.discogs.com/settings/developers) and enter it under **Options → Accounts and sources → Tag sources**. A green check mark shows that it works. Without a token the automatic run does not ask Discogs.

The same rules apply to Discogs, and all track lengths must be known as well. Only texts come from there and never pictures, because covers there are mostly photos by users. The other sources fetch the cover.

## Recognize by sound (AcoustID)

If an album has no usable tags, such as "Track01.flac" in "New folder", or the automatic finds nothing certain, PsyTags can listen to the songs. Each file gets a fingerprint, made on your computer. Only the fingerprint goes to AcoustID, never the audio. AcoustID names the matching recordings at MusicBrainz and the releases they are on. The release with most of your songs is then checked like any other match: every file must find its track, and the lengths must agree.

Albums recognized this way get the same tags and MusicBrainz IDs as if they had been found by their tags. The [summary](help:summary) shows **fingerprint** in the result.

If no release fits, as with a mix tape, each recognized song gets its own title, artist and year. The album stays open; you set the album name and numbers yourself.

AcoustID runs only when you ask, never by itself in the automatic: a fingerprint takes time, and if a song is missing on the disk the album stays open anyway. After a run, **Recognize open albums by fingerprint** in the [summary](help:summary) recognizes all open albums by their sound. The right-click **Recognize by fingerprint** recognizes the selected albums, whatever their tags say.

AcoustID needs a free account. **Connect to AcoustID** in the options opens the browser; sign in there and confirm. Afterwards the options show **Connected to AcoustID**.

## By hand

**Search MusicBrainz** (Ctrl+I) or **Search manually → Discogs …** in the right-click menu open the search form. Then you choose from the results.

**Search manually → Apple Music …** helps with albums that neither MusicBrainz nor Discogs knows. If the album title finds nothing that fits, PsyTags searches for single songs and compares their lengths with your files. You can also paste the address of an album page on Apple Music. Apple provides text only, no covers, and the automatic never asks Apple. Apple allows about 20 requests a minute; beyond that PsyTags pauses.

**Search manually → Paste track list …** is for albums no source knows, such as some on Bandcamp. In the browser, select everything from the title of the album to the line “released …” and paste it; this also works for pages with a single song, which have no track list. On the right you see at once what PsyTags reads from it. It recognizes numbers, playing times and captions such as “buy track” by itself. It leaves out price and description. Title, artist and date come from the page; what it does not say is filled in from the tags. Everything can be changed. The track list alone or a line you type yourself, such as “1. Title 06:45”, works too. PsyTags does not load the page itself.

In the window **Check the assignment**, the tracks of the source are on the left and your files on the right. Move files into the right row by drag and drop or with Alt+↑/↓; several selected files move together and stay selected. Rows marked in yellow differ by more than 3 seconds. When every file finds a track of its length, the window places them by playing time from the start. If the file names do not fit the sound, **Match by length** matches the files by their playing time. A file whose title fits leaves its track only when another one fits its length clearly better. **Match by title** matches them by their titles again. The line below says how many files match. Files without a matching title stand below the tracks and stay unchanged when you save; if one belongs to a track after all, drag it into that row or press Alt+↑ to move it to the next free one. When the same songs are on several media, such as a CD and a DVD, the files stay together on the medium most of them fit. On the left you choose which fields are written.

**Search MusicBrainz (Quick)** (Ctrl+Shift+I) skips the search form.

Comments are deleted on import when **Options → Automatic → Tags → Delete comments by default** is on (default: off). A comment you write yourself in the Tag Panel stays. Year and original year get only the year (2026 instead of 2026-10-11). For the full date, set **Options → Automatic → Tags → Release date** to **Full date**; this applies to Discogs as well.

## Releases with a DVD

When a release has a DVD or Blu-ray beside its CDs, only the tracks of the CDs count, in the automatic and by hand: the files of a rip are the CDs. The disc numbers then count without the DVD. When there is a file for every track of the release, the whole release stays.

When files are left over after the CD tracks and their titles fit tracks of the DVD, those DVD tracks are matched too; their track and disc numbers are those of the whole release. The window **Check the assignment** then has **Show DVD tracks**: it shows every track of the DVD, so files left over can be placed by hand. The box appears only when there are more files than tracks on the CDs.

## Your own MusicBrainz server

If you run your own MusicBrainz server, for instance with [musicbrainz-docker](https://github.com/metabrainz/musicbrainz-docker), enter its address under **Options → Automatic → Tags → MusicBrainz server**, such as `http://musicbrainz.local:5000`. Left empty, PsyTags uses musicbrainz.org. PsyTags then asks this server instead of musicbrainz.org, also for the releases after a fingerprint.

The limit of one request per second only applies to musicbrainz.org. PsyTags asks your own server without a pause and fetches several editions of an album at once. For searching, the server needs its search index. Covers still come from the Cover Art Archive, fingerprints still from AcoustID.

## When MusicBrainz is overloaded

When MusicBrainz answers “HTTP 503”, PsyTags asks again. How often and how far apart is set under **Options → Automatic → Tags**: **Further tries when the server is busy** (default 6) and **Pause before the first further try** (default 5 s). The pause grows by its value with every try and never exceeds 60 s. The progress window shows the current try.
