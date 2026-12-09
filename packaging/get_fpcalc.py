"""Download fpcalc of Chromaprint for the package and check it against the pinned checksum.

    python packaging/get_fpcalc.py OUT_DIR [PLATFORM]

Prints the path of fpcalc. PLATFORM is windows-x86_64, linux-x86_64, macos-x86_64 or
macos-arm64; without it, the one this machine is.
"""
from __future__ import annotations

import hashlib
import io
import os
import platform
import sys
import tarfile
import urllib.request
import zipfile

VERSION = "1.6.2"
BASE = f"https://github.com/acoustid/chromaprint/releases/download/v{VERSION}/"
LICENSE_URL = f"https://raw.githubusercontent.com/acoustid/chromaprint/v{VERSION}/LICENSE.md"
# SHA-256 as the Chromaprint release lists them
ARCHIVES = {
    "windows-x86_64": ("zip", "b74369726676670af3ab0eadff45f960cf969fdf4a87a971ba37eaf8d530e874"),
    "linux-x86_64": ("tar.gz", "c968ad4a0821592a79b158fb2e1f46cbe0a22a0a1dbc0743c67d68e75d15d2bb"),
    "macos-x86_64": ("tar.gz", "5f7b21964163e9e1719ca76d89e71873e2bdba87e9c01d1bcb06da67132da2bb"),
    "macos-arm64": ("tar.gz", "f3bc56cb42d89a01237bb3f3629329e4ec75f7c1b0217acf6e9bf952ac47979b"),
}


def this_platform() -> str:
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    machine = platform.machine().lower()
    return f"{system}-{'arm64' if machine in ('arm64', 'aarch64') else 'x86_64'}"


def archive_name(target: str) -> str:
    kind, _sha = ARCHIVES[target]
    return f"chromaprint-fpcalc-{VERSION}-{target}.{kind}"


def verified(data: bytes, target: str) -> bytes:
    got = hashlib.sha256(data).hexdigest()
    if got != ARCHIVES[target][1]:
        raise SystemExit(f"{archive_name(target)}: checksum {got} does not match the pinned one")
    return data


def extract(data: bytes, target: str, out: str) -> str:
    """fpcalc from the archive into ``out``; the folder inside the archive does not matter."""
    name = "fpcalc.exe" if target.startswith("windows") else "fpcalc"
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, name)
    if ARCHIVES[target][0] == "zip":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            member = next(m for m in z.namelist() if os.path.basename(m) == name)
            payload = z.read(member)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            member = next(m for m in t.getmembers() if m.isfile() and os.path.basename(m.name) == name)
            payload = t.extractfile(member).read()
    with open(path, "wb") as fh:
        fh.write(payload)
    os.chmod(path, 0o755)
    return path


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def main(argv: list[str]) -> int:
    out = argv[1]
    target = argv[2] if len(argv) > 2 else this_platform()
    path = extract(verified(_get(BASE + archive_name(target)), target), target, out)
    with open(os.path.join(out, "LICENSE.md"), "wb") as fh:     # Chromaprint: LGPL 2.1 or later
        fh.write(_get(LICENSE_URL))
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
