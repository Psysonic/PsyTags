# Moods

PsyTags listens to each song itself and writes moods into the MOOD field. This happens locally on your computer, no audio is sent anywhere.

It needs two models (20 MB, loaded the first time or in the setup assistant) and the program **ffmpeg**. The Windows and macOS packages and the AppImage bring it along. If you run PsyTags on Linux any other way, install it with your package manager.

## How to start it

| Command | Key |
|---|---|
| Analyze moods of selection | Ctrl+Shift+M |
| Analyze moods of all files | Ctrl+Alt+M |

In the automatic run, the analysis is the first step. When songs already have moods from PsyTags, it asks first whether to keep them or analyze again. Missing moods and those from other programs are always analyzed. To skip the question, set **Existing moods** under **Options → Automatic → Moods** to **Keep** or **Analyze again**.

## How many moods

Under **Options → Automatic → Moods** choose **Few**, **Normal** or **Many**. This applies to new analyses. Existing moods only change when the songs are analyzed again.

An analysis replaces the MOOD field. No later step overwrites the result, not even the tag sources.

The model is not infallible. It hears moods in the sound and knows nothing about the lyrics. You can change moods at any time in the Tag Panel.

## Graphics card

The analysis uses the graphics card, which makes it about three times as fast on Windows. On Linux it needs Vulkan, on macOS a Mac with Apple silicon and macOS 14 or later; Intel Macs always use the processor. Without a suitable card, the processor does the work; on Linux and macOS PsyTags checks briefly which is faster when it loads the models. The progress window shows which one is working. To turn it off, use **Use graphics card** under **Options → Automatic → Moods**.
