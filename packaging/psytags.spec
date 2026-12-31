# PyInstaller spec: builds dist/PsyTags/PsyTags.exe (one folder, no console window) and beside it
# psytags-cli.exe (console, for the MCP server), on macOS also dist/PsyTags.app.
# Run from the repository root:  pyinstaller packaging/psytags.spec
# On Windows and macOS the package brings its own ffmpeg: the one in PSYTAGS_FFMPEG, otherwise the
# one in the PATH. On Linux it does so only if PSYTAGS_FFMPEG is set, as for the AppImage.
# Next to its bin folder the build expects the LICENSE of that ffmpeg.
# The macOS icon is psytags.png (1024 px); PyInstaller needs Pillow to turn it into .icns.
# The Last.fm key goes into the package as psytags/lastfm.key (see websources/lastfm.py): from
# PSYTAGS_LASTFM_KEY if set (CI), else from psytags/lastfm.key of the checkout (local builds).
import os
import shutil
import sys

import importlib.util

from PyInstaller.utils.hooks import collect_dynamic_libs, copy_metadata

sys.path.insert(0, os.path.abspath("."))
from psytags import __version__  # noqa: E402

MAC = sys.platform == "darwin"


def ffmpeg_files():
    """(binaries, datas) for the bundled ffmpeg."""
    if sys.platform.startswith("linux") and not os.environ.get("PSYTAGS_FFMPEG"):
        return [], []                   # Linux: from the package manager
    found = os.environ.get("PSYTAGS_FFMPEG") or shutil.which("ffmpeg")
    if not found:
        raise SystemExit("ffmpeg not found: set PSYTAGS_FFMPEG or put it in the PATH")
    exe = os.path.realpath(found)
    notice = os.path.join(os.path.dirname(os.path.dirname(exe)), "LICENSE")
    if not os.path.isfile(notice):
        raise SystemExit(f"The license of ffmpeg is missing: {notice}")
    if MAC:                             # a program in the bundle must be signed like a library
        return [(exe, "ffmpeg")], [(notice, "ffmpeg")]
    return [], [(exe, "ffmpeg"), (notice, "ffmpeg")]


def mac_icon():
    """The 1024 px PNG of the app icon; PyInstaller converts it."""
    return os.path.join(root, "packaging", "psytags.png")


def lastfm_key_files():
    """datas for the Last.fm key: PSYTAGS_LASTFM_KEY (a secret of the release build in CI),
    else psytags/lastfm.key of the checkout (kept once on the machine that builds locally,
    ignored by git). Without either the package brings no key."""
    key = os.environ.get("PSYTAGS_LASTFM_KEY", "").strip()
    local = os.path.join(root, "psytags", "lastfm.key")
    if not key and os.path.isfile(local):
        with open(local, encoding="utf-8") as fh:
            key = fh.read().strip()
    if not key:
        print("No Last.fm key (PSYTAGS_LASTFM_KEY or psytags/lastfm.key): the package brings none")
        return []
    path = os.path.join(workpath, "lastfm.key")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(key)
    return [(path, "psytags")]


def acoustid_key_files():
    """datas for the AcoustID application key, found like the Last.fm key: PSYTAGS_ACOUSTID_KEY
    (CI) or psytags/acoustid.key of the checkout. Without either the package brings none."""
    key = os.environ.get("PSYTAGS_ACOUSTID_KEY", "").strip()
    local = os.path.join(root, "psytags", "acoustid.key")
    if not key and os.path.isfile(local):
        with open(local, encoding="utf-8") as fh:
            key = fh.read().strip()
    if not key:
        print("No AcoustID key (PSYTAGS_ACOUSTID_KEY or psytags/acoustid.key): the package brings none")
        return []
    path = os.path.join(workpath, "acoustid.key")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(key)
    return [(path, "psytags")]


def fpcalc_files():
    """(binaries, datas) for fpcalc of Chromaprint, which makes the fingerprints: the one in
    PSYTAGS_FPCALC, else one in the PATH. Its license goes with it. Without fpcalc the package
    is built anyway; recognizing by the sound then says what is missing."""
    found = os.environ.get("PSYTAGS_FPCALC") or shutil.which("fpcalc")
    if not found:
        print("No fpcalc (PSYTAGS_FPCALC or the PATH): the package cannot recognize by the sound")
        return [], []
    exe = os.path.realpath(found)
    notices = [(os.path.join(os.path.dirname(exe), n), "fpcalc") for n in os.listdir(os.path.dirname(exe))
               if n.upper().startswith(("LICENSE", "COPYING", "NOTICE"))]
    if MAC:                             # a program in the bundle must be signed like a library
        return [(exe, "fpcalc")], notices
    return [], [(exe, "fpcalc")] + notices


EXCLUDES = ["tkinter", "PySide6.QtQml", "PySide6.QtQuick",
            "PySide6.QtWebEngineCore", "PySide6.QtMultimedia", "PySide6.Qt3DCore"]
root = os.path.abspath(".")
ffmpeg_binaries, ffmpeg_datas = ffmpeg_files()
fpcalc_binaries, fpcalc_datas = fpcalc_files()
# Linux and macOS: the WebGPU plugin for the mood models on the graphics card, with its license
# and third-party notices (Windows uses DirectML inside onnxruntime instead)
WEBGPU = importlib.util.find_spec("onnxruntime_ep_webgpu") is not None
webgpu_binaries = collect_dynamic_libs("onnxruntime_ep_webgpu") if WEBGPU else []
webgpu_datas = copy_metadata("onnxruntime-ep-webgpu") if WEBGPU else []
a = Analysis(
    [os.path.join(root, "packaging", "psytags_main.py")],
    pathex=[root],
    datas=[(os.path.join(root, "psytags", "resources"), os.path.join("psytags", "resources")),
           (os.path.join(root, "WHATS_NEW.md"), "."), (os.path.join(root, "CHANGELOG.md"), ".")]
    + ffmpeg_datas + fpcalc_datas + webgpu_datas + lastfm_key_files() + acoustid_key_files(),
    binaries=collect_dynamic_libs("onnxruntime") + webgpu_binaries + ffmpeg_binaries + fpcalc_binaries,
    hiddenimports=["mutagen._constants", "psytags.moodanalysis", "onnxruntime"]
    + (["onnxruntime_ep_webgpu"] if WEBGPU else []),
    excludes=EXCLUDES,
)
# Fontconfig reads the configuration of the running system; one from the build machine
# rejects newer files ("invalid attribute 'xsi:nil'"). FreeType goes with it, and Expat,
# which fontconfig reads its files with: a newer fontconfig does not load with an older Expat.
# Every desktop Linux has them, so the package uses the system's, as AppImages usually do.
# The same goes for libstdc++ and libgcc: the Vulkan drivers of a newer system need its newer
# version, and with the older one of the build machine the graphics card cannot be used.
if sys.platform.startswith("linux"):
    SYSTEM_LIBS = ("libfontconfig.so", "libfreetype.so", "libexpat.so", "libstdc++.so", "libgcc_s.so")
    a.binaries = [b for b in a.binaries if not os.path.basename(b[0]).startswith(SYSTEM_LIBS)]

icon = mac_icon() if MAC else os.path.join(root, "packaging", "psytags.ico")
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PsyTags", console=False, icon=icon)
# The command line (psytags-cli mcp): a console program, since the app has no stdin/stdout.
cli = Analysis(
    [os.path.join(root, "packaging", "psytags_cli_main.py")],
    pathex=[root],
    datas=[(os.path.join(root, "psytags", "resources"), os.path.join("psytags", "resources")),
           (os.path.join(root, "WHATS_NEW.md"), "."), (os.path.join(root, "CHANGELOG.md"), ".")]
    + lastfm_key_files() + acoustid_key_files(),
    hiddenimports=["mutagen._constants"],
    excludes=EXCLUDES,
)
if sys.platform.startswith("linux"):
    cli.binaries = [b for b in cli.binaries if not os.path.basename(b[0]).startswith(SYSTEM_LIBS)]
cli_exe = EXE(PYZ(cli.pure), cli.scripts, [], exclude_binaries=True, name="psytags-cli", console=True, icon=icon)
coll = COLLECT(exe, cli_exe, a.binaries, a.datas, cli.binaries, cli.datas, name="PsyTags")
if MAC:
    app = BUNDLE(
        coll,
        name="PsyTags.app",
        icon=icon,
        bundle_identifier="io.github.psychotoxical.psytags",
        version=__version__,
        info_plist={
            "CFBundleDisplayName": "PsyTags",
            "CFBundleShortVersionString": __version__,
            "LSMinimumSystemVersion": "14.4",
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "GPL-3.0-or-later",
        },
    )
