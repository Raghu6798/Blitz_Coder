"""Compatibility wrapper for `blitzcoder.tools.generate_project_structure`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.scaffolding import generate_project_structure  # noqa: E402

__all__ = ["generate_project_structure"]
