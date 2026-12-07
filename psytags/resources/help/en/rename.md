# Rename

In step 6, **Selection** takes the selected files and **All** the whole list.

**Rename** (Alt+1) names the selected files after a scheme you click together from chips. There is nothing to type and no format language.

## Building the scheme

- **+ Building block** opens the choice: under **Data** the values such as album or title, under **Separators** characters such as `–`, brackets or a space, and **New folder**.
- A click on a building block removes it, dragging changes the order. With the keyboard, Alt+arrow key moves the block and Delete removes it.
- **New folder** separates the folder name from the file name.
- **Default** brings back the scheme that comes with the program.

**Saved as** shows the whole path of the first file, with the file name highlighted.

If a value is missing, such as the year, the brackets and separators around it disappear too.

The default is `Album artist - (Year) - Album / Track-Disc - Artist - Title`.

## Old folders

With **Move old folders and leftovers such as images to the recycle bin** on, PsyTags puts the new albums next to the old folders and moves the old ones to the recycle bin once no audio file is left in them. If an album sits in a folder of the same name that holds nothing else (many programs unpack archives this way), that outer folder counts as the old folder. Leave this off for your first attempts.

## A target folder of your own

With **Move finished albums to a folder of their own** the renamed albums do not land next to the old folders but in the folder you choose, such as your collection. **Saved as** then shows the target folder. PsyTags remembers the folder, also while the tick is off. **Move old folders and leftovers …** clears the old folders as usual.

## Cover as an image file

With **Save the cover as an image file in the album folder (cover.jpg)** PsyTags puts the front cover from the tags into every album folder after renaming, as `cover.jpg` (`cover.png` for PNG covers). Players and servers that read folder images find it there. If the folder already has an image such as `cover.jpg` or `folder.jpg`, it stays as it is. The cover in the tags stays as it is.

## Good to know

Characters that are not allowed in file names are replaced. If a path gets too long on Windows, the file name is shortened. On Linux and macOS the limit applies to each single name, 255 bytes.

**Undo** (Ctrl+Z) takes back a rename. Anything in the recycle bin can be restored from there.
