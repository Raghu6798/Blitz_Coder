"""Compatibility wrapper for `blitzcoder.tools.navigate_entire_codebase_given_path`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.filesystem import (
    navigate_entire_codebase_given_path,  # noqa: E402
)

__all__ = ["navigate_entire_codebase_given_path"]
