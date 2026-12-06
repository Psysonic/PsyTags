"""The Markdown of a version as cards: a lead, then one card per ``###`` section.

Short lists sit two to a row, so improvements and fixes stand side by side. Only the small
part of Markdown that WHATS_NEW.md and CHANGELOG.md use is understood: paragraphs, ``-``
lists, ``**bold**``, ``code`` and web links."""
from __future__ import annotations

import html as _html
import re
from dataclasses import dataclass

SECTION = re.compile(r"^#{2,4}[ \t]+(.+?)\s*$", re.MULTILINE)
BULLET = re.compile(r"^\s*[-*][ \t]+")
SHORT_LIST = 8            # at most this many points …
SHORT_POINT = 140         # … of at most this many characters on average share a row


@dataclass
class Section:
    title: str
    body: str

    @property
    def points(self) -> list[str]:
        return [line for line in self.body.splitlines() if BULLET.match(line)]

    @property
    def list_only(self) -> bool:
        lines = [line for line in self.body.splitlines() if line.strip()]
        return bool(lines) and all(BULLET.match(line) or line.startswith((" ", "\t")) for line in lines)

    @property
    def short(self) -> bool:
        points = self.points
        return self.list_only and 0 < len(points) <= SHORT_LIST and \
            sum(len(p) for p in points) / len(points) <= SHORT_POINT


def split(text: str) -> tuple[str, list[Section]]:
    """(lead, sections): the text before the first heading, then every titled part."""
    text = (text or "").strip()
    if not text:
        return "", []
    heads = list(SECTION.finditer(text))
    if not heads:
        section = Section("", text)
        return ("", [section]) if section.list_only else (text, [])
    lead = text[:heads[0].start()].strip()
    sections = [Section(m.group(1).strip(), text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)].strip())
                for i, m in enumerate(heads)]
    return lead, [s for s in sections if s.body or s.title]


def rows(sections: list[Section]) -> list[list[Section]]:
    """One section per row; two short lists in a row share it."""
    out: list[list[Section]] = []
    for s in sections:
        if out and len(out[-1]) == 1 and out[-1][0].short and s.short:
            out[-1].append(s)
        else:
            out.append([s])
    return out


_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_CODE = re.compile(r"`([^`]+)`")


def _inline(text: str) -> str:
    links: list[str] = []

    def keep(m: re.Match) -> str:
        label, url = m.group(1), m.group(2)
        if url.startswith(("https://", "http://")):
            links.append(f'<a href="{_html.escape(url, quote=True)}">{_html.escape(label)}</a>')
        else:
            links.append(_html.escape(label))
        return f"\x00{len(links) - 1}\x00"

    text = _html.escape(_LINK.sub(keep, text), quote=False)
    text = _CODE.sub(r"<code>\1</code>", text)
    text = _BOLD.sub(r"<b>\1</b>", text)
    return re.sub("\x00(\\d+)\x00", lambda m: links[int(m.group(1))], text)


def html(body: str) -> str:
    """Rich text for a QLabel: paragraphs with a small gap, lists indented once."""
    parts: list[str] = []
    paragraph: list[str] = []
    items: list[str] = []

    def flush() -> None:
        if paragraph:
            parts.append(f'<p style="margin:0 0 6px 0">{_inline(" ".join(paragraph))}</p>')
            paragraph.clear()
        if items:
            # a hanging bullet instead of <ul>: Qt indents lists by 40 px, far too much in a card
            for n, item in enumerate(items):
                gap = 6 if n == len(items) - 1 else 3
                parts.append(f'<p style="margin:0 0 {gap}px 14px; text-indent:-12px">'
                             f'•&nbsp;&nbsp;{_inline(item)}</p>')
            items.clear()

    for line in (body or "").splitlines():
        if not line.strip():
            flush()
        elif BULLET.match(line):
            if paragraph:
                flush()
            items.append(BULLET.sub("", line).strip())
        elif items and line.startswith((" ", "\t")):
            items[-1] += " " + line.strip()          # a point that goes on in the next line
        else:
            if items:
                flush()
            paragraph.append(line.strip())
    flush()
    return "".join(parts)
