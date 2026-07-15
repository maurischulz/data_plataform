#!/usr/bin/env python3
"""Entrypoint: python3 platform/install.py [--profile NAME] [--output-dir PATH] [--yes] [--list]"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from installer.wizard import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
