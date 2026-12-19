"""Compatibility wrapper for `blitzcoder.tools.generate_architecture_plan`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.scaffolding import generate_architecture_plan  # noqa: E402

__all__ = ["generate_architecture_plan"]
