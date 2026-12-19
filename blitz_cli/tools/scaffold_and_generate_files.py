"""Compatibility wrapper for `blitzcoder.tools.scaffold_and_generate_files`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.scaffolding import scaffold_and_generate_files  # noqa: E402

__all__ = ["scaffold_and_generate_files"]
