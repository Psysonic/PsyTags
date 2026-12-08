"""Small real MP3 files with tags, for tests that read a library from disk."""
import os

from mutagen import id3

# One MPEG-1 Layer III frame, 128 kbit/s at 44.1 kHz, silence: 417 bytes
_FRAME = b"\xff\xfb\x90\x64" + bytes(413)
_FRAMES = {"ALBUM": id3.TALB, "ARTIST": id3.TPE1, "ALBUMARTIST": id3.TPE2, "TITLE": id3.TIT2,
           "TRACK": id3.TRCK, "DISCNUMBER": id3.TPOS, "YEAR": id3.TDRC, "GENRE": id3.TCON}


def write_mp3(path: str, frames: int = 40, **fields: str) -> str:
    """An MP3 of about one second of silence at ``path`` with the given tags."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(_FRAME * frames)
    tag = id3.ID3()
    for name, value in fields.items():
        tag.add(_FRAMES[name](encoding=3, text=[value]))
    tag.save(path)
    return path
