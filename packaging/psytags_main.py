"""Entry point for the frozen Windows build (PyInstaller)."""
from psytags import setupguard

if setupguard.setup_running():       # the setup is still copying files; it starts PsyTags itself
    raise SystemExit(0)

from psytags.app import main  # noqa: E402

raise SystemExit(main())
