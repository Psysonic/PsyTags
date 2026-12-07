# Cover

## Where covers come from

The **Cover Art Archive**, the picture archive of MusicBrainz, comes with the program. It only finds covers for albums with a MusicBrainz ID. Add more sources with [cover plugins](help:plugins).

Under **Options → Automatic → Cover** you switch sources on and off and drag them into the order you want. From top to bottom, the first source that delivers a cover wins.

## How to get covers

- In the automatic run this is a step of its own.
- **Cover** in the bar at the top fetches the covers of the selected albums. In the field below it you choose the source: **All in order** or exactly one, such as only the Cover Art Archive or a source from a plugin. The choice is kept.
- A right click on the cover in the Tag Panel offers **Load cover from …** for each source. If no match is certain, you pick from the list.
- The same entries are in the right-click menu of the file list under **Fetch cover**, plus **All sources in order**. With several albums selected, each one gets its own cover.

In the same menu you can add (Ctrl+Alt+A), replace, remove and view covers.

## Picking a cover on COV

COV ([covers.musichoarders.xyz](https://covers.musichoarders.xyz)) searches many shops and streaming services at once, among them Apple Music, Amazon Music, Qobuz, Deezer and Bandcamp, and shows the size of every cover.

1. Select the album and choose **Pick a cover on COV …** in the cover's right-click menu or under **Fetch cover**.
2. The browser opens COV with the search already running. PsyTags waits in a small window.
3. Click the cover you want. PsyTags takes it, and the tab closes by itself.

With several albums selected, COV opens for one after the other. A cover below the minimum size is refused with a note on the site, so you can pick another one. **Cancel** or closing the tab changes nothing.

COV is never part of the automatic run: its rules only allow a cover that you click yourself.

## Minimum size

Under **Options → Automatic → Cover → Minimum size** you set how large a cover must at least be. Smaller ones are not taken. 0 takes everything.

The automatic run only takes a certain match, so a wrong cover does not end up in your files. Whatever failed can be retried in the [summary](help:summary).
