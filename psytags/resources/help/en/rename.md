# Rename

In step 6, **Selection** takes the selected files and **All** the whole list.

**Rename** (Alt+1) names the selected files after a scheme you click together from chips. There is nothing to type and no format language.

## Building the scheme

- **+ Building block** opens the choice: under **Data** the values such as album or title, under **Separators** characters such as `–`, brackets or a space, and **New folder**.
- A click on a building block removes it, dragging changes the order. With the keyboard, Alt+arrow key moves the block and Delete removes it.
- **New folder** separates the folder name from the file name.
- **Default** brings back the scheme that comes with the program.
- **Name albums with one CD differently** gives albums with one CD building blocks of their own, without the disc number, say. The switch **Several CDs** / **One CD** beside it chooses which building blocks you are editing. An album has several CDs when its files have several disc numbers or one such as `1/2`. Without the tick one scheme applies to all albums.
- The same building blocks and folders can be set under **Options → Automatic → Rename**, with made-up examples in the preview.

**Saved as** shows the whole path of the first file, with the file name highlighted.

If a value is missing, such as the year, the brackets and separators around it disappear too.

The default is `Album artist - (Year) - Album / Track-Disc - Artist - Title`, for albums with one CD `Album artist - (Year) - Album / Track - Artist - Title`.

## Old folders

With **Move old folders and leftovers such as images to the recycle bin** on, PsyTags puts the new albums next to the old folders and moves the old ones to the recycle bin once no audio file is left in them. If an album sits in a folder of the same name that holds nothing else (many programs unpack archives this way), that outer folder counts as the old folder. Leave this off for your first attempts.

Many network drives have no recycle bin. There PsyTags puts the leftovers into the folder `_psytags_trash` at the top of the same drive, below their old path; you empty that folder yourself. Files the system writes by itself, such as `.DS_Store`, `._*` and `Thumbs.db`, are deleted right away.

**Update cue sheets to the new names and take them along with the logs** (on for new installations) writes the new file names into every cue sheet and puts it, with the rip's log files, next to the renamed files. Nothing else in the cue sheet changes, not even its character encoding. Logs stay as they are, since rippers such as EAC sign them with a checksum. If two CDs have files of the same name, the second gets a number, such as "album (2).cue". With the box off, both go to the recycle bin with the other leftovers, if that box is ticked.

**Create missing cue sheets from the tags** (off) writes one for every renamed album without a cue sheet, one per CD for several CDs. It names the album, artists and titles and serves for playing and burning the tracks. It does not know the gaps between the tracks of the original CD.

## A target folder of your own

With **Move finished albums to a folder of their own** the renamed albums do not land next to the old folders but in the folder you choose, such as your collection. **Saved as** then shows the target folder. PsyTags remembers the folder, also while the tick is off. **Move old folders and leftovers …** clears the old folders as usual.

## Cover as an image file

With **Save the cover as an image file in the album folder (cover.jpg)** PsyTags puts the front cover from the tags into every album folder after renaming, as `cover.jpg` (`cover.png` for PNG covers). Players and servers that read folder images find it there. If the folder already has an image such as `cover.jpg` or `folder.jpg`, it stays as it is. The cover in the tags stays as it is.

## Good to know

Characters that are not allowed in file names are replaced. If a path gets too long on Windows, the file name is shortened. On Linux and macOS the limit applies to each single name, 255 bytes.

**Undo** (Ctrl+Z) takes back a rename. Anything in the recycle bin can be restored from there.
