"""Compatibility wrapper for `blitzcoder.tools.create_or_delete_file`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.filesystem import create_or_delete_file  # noqa: E402

__all__ = ["create_or_delete_file"]
