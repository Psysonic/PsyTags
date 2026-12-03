"""Entry point of the frozen command line (PyInstaller): psytags-cli mcp --read <folder>."""
from psytags.mcpserver import main

raise SystemExit(main())
