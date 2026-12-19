"""Compatibility wrapper for `blitzcoder.tools.execute_python_code`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.execution import execute_python_code  # noqa: E402

__all__ = ["execute_python_code"]
