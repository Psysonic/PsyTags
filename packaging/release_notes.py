"""Prints the release text of a version: its CHANGELOG.md section plus the download table.

    python packaging/release_notes.py [VERSION [TAG]]
    python packaging/release_notes.py --whats-new VERSION

Without VERSION it takes the version of the package. With the TAG of a release candidate
(v1.6.0-rc.1) the download table names the files as the candidate publishes them. Exits with 1 if the section is missing or empty.
--whats-new prints the section of WHATS_NEW.md instead: the highlights shown in the app and
attached to the release as whats-new.md.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\]", re.MULTILINE)

DOWNLOADS = """## Download

| System | File |
|---|---|
| Windows 10 and 11 | `PsyTags-Setup-{version}.exe` |
| Debian, Ubuntu, Mint | `psytags_{version}_amd64.deb` |
| Fedora, openSUSE | `psytags-{version}-1.x86_64.rpm` |
| Other Linux | `PsyTags-{version}-x86_64.AppImage`: `chmod +x`, then start it |
| macOS 14.4+, Apple Silicon | `PsyTags-{version}-macOS-arm64.dmg` |
| macOS 14.4+, Intel | `PsyTags-{version}-macOS-x86_64.dmg` |
"""


def section(text: str, version: str) -> str:
    """The body of the section for version, without its heading; empty if there is none."""
    matches = list(HEADING.finditer(text))
    for i, m in enumerate(matches):
        if m.group("version") == version:
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            return text[m.end():end].partition("\n")[2].strip()   # drops the rest of the heading line
    return ""


def file_label(version: str, tag: str | None) -> str:
    """The version as the file names carry it: a release candidate adds its number."""
    label = (tag or "").removeprefix("v")
    return label if label.startswith(version) else version


def notes(text: str, version: str, tag: str | None = None) -> str:
    body = section(text, version)
    if not body:
        raise ValueError(f"CHANGELOG.md has no section for {version}")
    body = re.sub(r"^### ", "## ", body, flags=re.MULTILINE)
    return f"{body}\n\n{DOWNLOADS.format(version=file_label(version, tag))}"


def package_version() -> str:
    init = (ROOT / "psytags" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', init).group(1)


def whats_new(text: str, version: str) -> str:
    body = section(text, version)
    if not body:
        raise ValueError(f"WHATS_NEW.md has no section for {version}")
    return body


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "--whats-new":
        try:
            print(whats_new((ROOT / "WHATS_NEW.md").read_text(encoding="utf-8"), argv[2]))
        except (ValueError, OSError) as e:
            print(e, file=sys.stderr)
            return 1
        return 0
    version = argv[1] if len(argv) > 1 else package_version()
    tag = argv[2] if len(argv) > 2 else None
    try:
        print(notes((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version, tag))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
