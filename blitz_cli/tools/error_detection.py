"""Compatibility wrapper for `blitzcoder.tools.error_detection`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.execution import error_detection  # noqa: E402

__all__ = ["error_detection"]
