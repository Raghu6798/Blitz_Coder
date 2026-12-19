"""Compatibility wrapper for `blitzcoder.tools.create_project_structure_at_path`."""

import os
import sys

_s = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _s not in sys.path:
    sys.path.insert(0, _s)
from blitzcoder.tools.scaffolding import create_project_structure_at_path  # noqa: E402

__all__ = ["create_project_structure_at_path"]
