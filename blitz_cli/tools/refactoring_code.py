"""Compatibility wrapper for `blitzcoder.tools.refactoring_code`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.filesystem import refactoring_code  # noqa: E402

__all__ = ["refactoring_code"]
