"""Compatibility wrapper for `blitzcoder.tools.write_code_to_file`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.filesystem import write_code_to_file  # noqa: E402

__all__ = ["write_code_to_file"]
