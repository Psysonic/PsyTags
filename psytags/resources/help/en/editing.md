# Changing tags by hand

## The file list

- **Open folder** (Ctrl+D) replaces the list, **Add folder** (Ctrl+H) adds to it, **Refresh** (F5) reads it again.
- The search field (Ctrl+F) filters across all columns.
- A click on the row above an album selects the whole album. With Ctrl held down it is added to the selection; a second Ctrl+click takes it out again. A right click there selects the album and opens the menu right away; albums already selected stay selected.
- A right click on the column headers shows and hides columns. **Customize columns…** in the same menu sets them up in detail.
- **Play** (F4) starts the selected files.
- **Del** only takes files off the list. They stay on your disk.

## Moving through the list with the keyboard

- **Down** and **Up** jump from album to album and select the whole album each time. On the right you see its cover and fields right away, for example to check every cover before renaming. With a single track selected, they go to the next album or back to the heading of its own.
- **Ctrl+Down** and **Ctrl+Up** go track by track, also across into the next album. From a selected album, Ctrl+Down goes to its first track and Ctrl+Up to the last track of the album before.
- **Shift** with the arrows extends the selection as usual.

## Merging albums

When the CDs of an album lie in folders of their own, the list shows them as separate albums. To merge them:

1. Drag the second album by its heading onto the first. Or select both and choose **Merge into one album** (Ctrl+J) in the right-click menu.
2. The dragged album becomes the next CD and takes over the album name, album artist and year. Above every CD a line shows its number and its folder.
3. Then tag the album as usual, for example from MusicBrainz. Renaming puts all CDs into one folder.

Single files can be dragged onto an album the same way. PsyTags then asks whether they become a CD of their own or join the last CD. **Split album** in the right-click menu undoes the merge, and so does Ctrl+Z.

## Cleaning up the library

Some taggers name the folders after the artist of every single song. An album then lies spread over "Band", "Band feat. Guest" and "Band with Guest", although its tags are right. **Clean up library…** in the app menu finds such albums and brings them together without asking a tag source:

1. Choose the library folder, then **Find**. PsyTags only reads the tags.
2. **Same tags, only spread out** lists the albums that can safely be brought together. Expanded, each shows its folders and the target: the folder with the most songs.
3. **Bring together** moves the songs there. The old folders go to the recycle bin with whatever is left in them, and empty artist folders above them are removed.
4. The albums brought together are then selected in the file list. Check them there; Ctrl+Z moves the songs back.

**Similar, tags differ** lists albums whose parts differ, for example in the year or in an addition such as "(Deluxe)", and duplicate copies. They are never moved on their own. **Load into the list** merges the parts into one album in the file list; then tag and rename it as usual.

## The Tag Panel

On the right are the fields of the selected files. If several files are selected and their values differ, the field says so, and a change applies to all selected files. A click into a field selects all of its text, so you can type over it right away. **Save tag** (Ctrl+S) writes it. Ctrl+Q hides and shows the panel.

The fields are set up in the panel itself: the button at its top right, **Customize Tag Panel…** in the ≡ menu, or a right click on a field name. There you drag the fields into a new order, show or hide them with the switch, and add more under **Add a field** from a list in plain words, such as **MusicBrainz release** or **Discogs release**. **Done** takes it all. A right click on a field name also hides the field at once. For the IDs of MusicBrainz and Discogs, the button beside the field opens the page in the browser. Own names, widths and formulas, as in Mp3tag, are under **Advanced …**.

The **Album type** is picked from a list: one main type such as Album or EP, and any number of additional ones such as Compilation or Live. Each type is a block in the field; the × removes it. The list has the types of MusicBrainz; in the file they are separated by commas, as in "Album, Compilation". A yellow block is not a MusicBrainz type, most often a typing mistake. On the keyboard, ↓ opens the list, ←/→ move between the blocks, and Del removes one.

At the foot of the panel, the **Activity** box shows what is running, with progress and the last three messages. It can be switched off under **Advanced …**; the messages then appear in the status bar as before.

**All fields** (Alt+T) shows all fields of a file, even rare ones.

## Copy and undo

Ctrl+C and Ctrl+V copy the tag of a file or selected text. **Remove tag** (Ctrl+R) deletes the tag of the selected files.

**Undo** (Ctrl+Z) and **Redo** (Ctrl+Y) work for tags and renames while the program is running.
