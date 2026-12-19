"""Standalone compatibility exports backed by `blitzcoder.tools`."""

from __future__ import annotations

import os
import sys

_SRC_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"
)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from blitzcoder.tools import *  # noqa: F401, F403, E402
