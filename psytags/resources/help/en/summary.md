# The summary

| This is where all corrections happen after an automatic run. |
|---|

The summary opens by itself at the end of a run. The **Summary** button at the top brings it back at any time while the program is running. It always shows the last run.

Everything that still needs work comes first: open albums, then albums with files left over, then albums from Discogs, then albums with a missing cover or missing genres. Finished albums follow below.

A click on an album name leads to that album in the list of the main window, a click on a file left over to exactly that file. The summary closes; the **Summary** button brings it back.

## What the columns mean

| Column | Meaning |
|---|---|
| Album | Artist and album |
| Result | **Done** or **Open**; **Check · 2 left over** on yellow while files without a track are still in the album; **Done · Discogs** on yellow when Discogs stepped in; **· fingerprint** when the album was recognized by its sound ([AcoustID](help:sources)) |
| Cover, Genres | ☒ worked, ☐ failed, – did not run. The tooltip gives the reason. |
| Details | The chosen release and notes such as "From Discogs" or "Last track missing"; for open albums, the reason |

## What you correct here

**Open albums:** the **Edit** button opens the MusicBrainz results, with the reason the album stayed open above them. You choose and adjust the assignment yourself. Afterwards it says "Tagged manually".

If MusicBrainz finds nothing, it pays to play with the album title in the search form: leave out the last word or an addition such as "Remastered", and check that title and artist are spelled correctly. A single typo in the album tag is enough for the database to find nothing.

If that does not help, select the album in the list and search by hand with **Search manually → Discogs …** in the right-click menu.

If the second source tagged an album because the first found nothing certain, its row offers **Try … again** with the name of the first source, such as **Try MusicBrainz again**. It opens the search of the first source; after saving, the row shows the new result. This holds for every manual search: an album from the last run that you tag by hand is listed as done afterwards, wherever you started the search.

**Missing cover or genres:** the **Retry** button asks again. For a cover, you can pick from the results when no match is certain. The summary notices a cover you set some other way the next time it opens.

**Recognize open albums by their sound:** with AcoustID connected, **Recognize open albums by fingerprint** tries all open albums by their sound ([AcoustID](help:sources)). The number on the button says how many there are; albums already tried by their sound do not count.

**Files without a track:** when the release has no track for a file, such as a bonus track or a duplicate, the album is not done yet: it is listed as **Check** on top, with the files below it, already ticked. **Tick all** ticks or unticks every file of the album. Untick what should stay and press **Move to recycle bin**; then the album is done. Up to three files in the folder of a finished album that found no match join them, such as a bonus track with another album tag: they belong to that album and do not stay unnoticed beside the renamed folder.

## Why an album stays open

| Message | Meaning | What helps |
|---|---|---|
| Title does not match: "A" instead of "B" | A title in your files finds no track in the release. | Check that it really is the same album, then choose by hand. |
| 12 tracks / 10 files | The release has a different number of tracks than the folder. | Songs are often missing. Assign by hand or leave the album open. |
| Length differs by 45 s: title | A song is clearly longer or shorter. | May be another version. Check by hand. |
| No length in the source: title | A live edition whose album tag does not say "Live" has no length in the database, and the folder has more files than tracks. Without lengths, PsyTags takes such an edition only when every title fits and no file is left over. | Check by hand and take it with "Edit". |
| Title is ambiguous: title | A title occurs twice and the lengths do not help. | Assign by hand. |
| Several editions with different track lists | Several editions fit equally well. | Choose the edition you want by hand. |
| No matching edition found | The database does not know the album. | Check the album tag, try Discogs, otherwise tag by hand. |
| No album tag | The files have no album name. | Enter the album in the Tag Panel and start again. |

Open albums are not an error. Self-tagged downloads, promos and rare pressings are often in no database at all.

## Afterwards

Once the open albums are settled, go on with [Rename](help:rename).
