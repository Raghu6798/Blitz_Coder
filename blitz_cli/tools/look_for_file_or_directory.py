"""Compatibility wrapper for `blitzcoder.tools.look_for_file_or_directory`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.filesystem import look_for_file_or_directory  # noqa: E402

__all__ = ["look_for_file_or_directory"]
