"""Entry point of the standalone Windows program (vancouver-check.exe), built with PyInstaller."""
import sys

from vancouver_check.cli import main

if __name__ == "__main__":
    sys.exit(main())
