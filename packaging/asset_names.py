"""File names of the release packages.

The packages are built under the version (``PsyTags-Setup-1.6.0.exe``). A release candidate
publishes them with its number (``PsyTags-Setup-1.6.0-rc.1.exe``), so a downloaded RC can be
told apart from the release. A release keeps the built names; the updater looks for those.

Usage: asset_names.py VERSION TAG FOLDER
Renames the packages in FOLDER for TAG and prints their paths, one per line.
"""
from __future__ import annotations

import os
import sys


def built(version: str) -> list[str]:
    """The names the package jobs give their files."""
    return [f"PsyTags-Setup-{version}.exe", f"PsyTags-{version}-x86_64.AppImage",
            f"psytags_{version}_amd64.deb", f"psytags-{version}-1.x86_64.rpm",
            f"PsyTags-{version}-macOS-arm64.dmg", f"PsyTags-{version}-macOS-x86_64.dmg"]


def published(name: str, version: str, tag: str) -> str:
    """``name`` as the release ``tag`` publishes it: a candidate's suffix after the version."""
    label = tag[1:] if tag.startswith("v") else tag
    if label == version or not label.startswith(version):
        return name
    return name.replace(version, label, 1)


def rename(folder: str, version: str, tag: str) -> list[str]:
    for name in built(version):                         # all there before anything is renamed
        if not os.path.isfile(os.path.join(folder, name)):
            raise FileNotFoundError(os.path.join(folder, name))
    paths = []
    for name in built(version):
        source = os.path.join(folder, name)
        target = os.path.join(folder, published(name, version, tag))
        if target != source:
            os.replace(source, target)
        paths.append(target)
    return paths


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        paths = rename(argv[2], argv[0], argv[1])
    except FileNotFoundError as err:
        print(f"missing package: {err}", file=sys.stderr)
        return 1
    print("\n".join(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
